# Study helper, stage 3: a tutor agent with tools

**What you can do:** chat with a tutor that searches your notes, writes quizzes from them and checks your answers. Open "tool calls" above a reply to see what it did.

**What changed from stage 2:** in stage 2, the code decided every step. Now **the model decides which tool to use**, and the code runs it.

**Framework:** LangChain, for the agent, the tools and the note search. Stages 1 and 2 call the OpenAI API directly.

**Files:** `backend/app/agent.py` (the agent), `study_agent.py` (tools and prompt), `quiz.py` (search, quiz, grading), `llm.py` (the LangChain model)

## The flow

```mermaid
flowchart TD
    U[Your message] --> A[LangChain agent]
    A --> Q{Does the model<br/>want a tool?}
    Q -->|search_notes| S[Closest note chunks]
    Q -->|make_quiz| M[New quiz, saved]
    Q -->|check_answer| C[Graded by code]
    Q -->|list_notes| L[Files and summaries]
    S --> A
    M --> A
    C --> A
    L --> A
    Q -->|no| R[Answer + list of tool calls]
```

## How it was built, step by step

### 1. Function calling

```mermaid
sequenceDiagram
    participant C as Your code
    participant M as Model
    C->>M: Question + tool descriptions
    M-->>C: Call search_notes(query)
    Note over C: Checks the arguments, runs the function
    C->>M: Result
    M-->>C: Answer in plain text
```

The model can't run code. You describe your functions, and it answers with a request such as "call `search_notes` with this query". Your code runs the function and sends back the result.

### 2. The agent loop

```mermaid
flowchart TD
    S[Messages + tools] --> M[Call the model]
    M --> Q{Tool calls in the reply?}
    Q -->|no| E[Return the answer]
    Q -->|yes| T[Run the tools side by side]
    T --> A[Add the results to the messages]
    A --> M
```

LangChain's `create_agent` runs this loop for us. An example with one question:

```text
You:       What makes simple and compound interest equal at first?
Model:     call search_notes("simple and compound interest equal")
LangChain: runs our function, adds the chunks of your notes
Model:     "According to sample_notes.txt, they are equal in the first period because..."
```

### 3. The agent in LangChain (`agent.py`)

```mermaid
flowchart TD
    M[Before a model call] --> L{8 rounds used?}
    L -->|yes| N[tool_choice = none:<br/>it must answer now]
    L -->|no| O[The model may use tools]
    O --> T[Tool runs]
    T --> Q{Result?}
    Q -->|ToolError| E[Error text for the model]
    Q -->|empty list| B[Nothing found]
    Q -->|data| D[Data]
    E --> M
    B --> M
    D --> M
```

```python
agent = create_agent(llm.chat_model(), tools, system_prompt=..., middleware=[Guard(max_steps)])
result = agent.invoke({"messages": messages})
```

What LangChain does under the hood, compared with calling the OpenAI API directly as in stages 1 and 2:

| With the plain OpenAI API you would write | LangChain gives you |
|---|---|
| dictionaries such as `{"role": "user", ...}` | message classes: `HumanMessage`, `AIMessage`, `ToolMessage` |
| `client.responses.create(...)` | `ChatOpenAI`, with the same methods for other providers |
| a JSON schema and argument checks for each tool | `@tool` creates both from the type hints and docstring |
| the `for` loop, and matching results by `call_id` | `create_agent` |
| running several tools at once | `create_agent` does it |
| `embeddings.create` and your own search function | `OpenAIEmbeddings` and a `BaseRetriever` |

What it does **not** do for you: the prompt, the tools themselves, the SQL, the limits and the tests.

**Middleware** is our own code around each model call and tool call. `Guard` does three things:

- **Step limit.** After 8 rounds it sets `tool_choice="none"`, so the model must answer with what it has. Endless loops are impossible.
- **No blank results.** LangChain sends an empty list as an empty text, and the model thinks the tool is broken. `Guard` sends "Nothing found" instead.
- **Useful errors.** Told "There is no question Q99", the model can correct itself. A crash would end the chat.

`ChatOpenAI` uses OpenAI's **Responses API** here (`use_responses_api=True`). With your model, the older Chat Completions API refuses tools unless reasoning is switched off.

### 4. A tool is a function with a good description

```mermaid
flowchart TD
    F[Python function] --> T["@tool"]
    T -->|docstring| W[When to use it]
    T -->|type hints| S[JSON schema]
    W --> M[Model]
    S --> M
    M -->|arguments| V{Valid?}
    V -->|yes| R[Function runs]
    V -->|no| X[Error goes to the model] --> M
```

```python
@tool
def make_quiz(topic: Annotated[str, Field(description="...")], count: Annotated[int, Field(ge=1, le=5)]):
    """Create and save a multiple-choice quiz from the notes."""
```

The model reads the docstring to decide **when** to use the tool, so it is really part of the prompt. `ge=1, le=5` is checked before the function runs. A wrong value goes back to the model as an error.

### 5. Search by meaning (RAG)

```mermaid
flowchart TD
    Q[Question] --> E[Embedding]
    E --> P[(pgvector: closest chunks)]
    P --> F{Similarity 0.25<br/>or more?}
    F -->|yes| D[Documents for the model] --> A[Answer that names the file]
    F -->|none| N[Nothing in the notes matches]
```

An **embedding** turns text into a list of 1,536 numbers. Texts with similar meaning get similar numbers.

1. When a note is saved, it is cut into chunks of about 900 characters. Each chunk gets an embedding.
2. A question gets an embedding too.
3. Postgres returns the closest chunks: `ORDER BY embedding <=> query`. In pgvector, `<=>` is cosine distance.
4. The model answers from those chunks.

`NoteRetriever` in `quiz.py` puts this query inside a LangChain **retriever**: text in, a list of `Document` objects out. LangChain also has a ready-made pgvector store, but we already have our own tables, where notes, chunks and quizzes are saved together in one transaction.

This is **RAG**, retrieval-augmented generation. Chunks below a similarity of 0.25 are dropped, because the database always returns *something*, even when nothing fits.

Chunks overlap by 150 characters, so a sentence at a border isn't lost.

### 6. Don't let the model do what code does better

```mermaid
sequenceDiagram
    participant Y as You
    participant A as Agent
    participant C as Code + Postgres
    A->>C: make_quiz(topic, 3)
    C-->>A: Questions, without the answers
    A->>Y: Q12 with options A to D
    Y->>A: B
    A->>C: check_answer(12, B)
    C-->>A: Right or wrong, and the right answer
    A->>Y: Result and a short explanation
```

- `check_answer` compares with the saved answer. No AI grading, so no wrong marks.
- `make_quiz` doesn't tell the agent the right answers, so it can't reveal them early.
- Options are shuffled in code, because models tend to put the right answer in the same place.

## Interview questions

**1. What is an AI agent?**
A model that works in a loop with tools: it chooses an action, sees the result and decides what to do next, until the goal is reached. The difference from a workflow is that the model, not the code, chooses the steps.

**2. Explain function calling from start to end in your app.**
LangChain sends the messages and the tool schemas, which it builds from my `@tool` functions. The model returns a tool call with a name, arguments and an id. LangChain checks the arguments, runs my function and adds the result as a `ToolMessage` with the same id. The model then answers or asks for another tool.

**3. How do you stop an agent from running forever?**
My `Guard` middleware counts the model calls. After 8 rounds it sets `tool_choice` to `none`, so the model must answer with what it has. Each model call also has a time limit.

**4. What is RAG, and why not put all the notes in the prompt?**
RAG finds the relevant pieces first and gives only those to the model. It costs less, works when the data doesn't fit in the context, and lets the answer name its source. For very small data, putting everything in the prompt can be simpler and just as good.

**5. How do you choose a chunk size?**
Small chunks are precise but lose context. Large chunks keep context but mix topics, so the match is weaker. I start with a few hundred tokens and some overlap, then test with real questions.

**6. What is an HNSW index?**
A graph that finds *approximately* nearest vectors very quickly, without comparing with every row. You give up a little accuracy for speed. With only a few hundred rows, Postgres may ignore it, because a full scan is already fast.

**7. How do you reduce hallucinations?**
Give the model the source text, tell it to say when the answer isn't there, drop weak search results, have it name the source, and use code for anything that can be checked, such as grading.

**8. What is prompt injection, and how do you defend against it?**
Text from a document or website that tries to give the model orders, such as "ignore previous instructions". I label tool results as data in the prompt, but a prompt alone isn't a full defence. The real protection is limiting what tools can do: here no tool can delete anything or send anything out.

**9. What is LangChain, and what does it do for you here?**
A library of building blocks for LLM apps: models, tools, retrievers and agents with a common interface. Here it runs the agent loop, turns Python functions into tool schemas and checks the arguments. Under the hood it makes the same API calls I would make myself.

**10. How would this look without LangChain?**
I would write a loop: call the model, check for function calls, run them, add each result with its `call_id`, and call the model again until it answers. I would also write the JSON schemas and argument checks. It is not much code, but LangChain has it ready and tested.

**11. When would you use LangChain, and when not?**
I use it when an app has agents, tools and retrieval, or may change provider. For one or two simple calls I use the plain SDK, because there is less to learn, update and debug. In this project, chat and JSON extraction use the plain API, and the agents use LangChain.

**12. What are the disadvantages of LangChain?**
Another layer between you and the API, so errors can be harder to trace. Its interfaces have changed often between versions, so I pin exact versions. New provider features may arrive later. That is why it helps to know the plain API first.

**13. What is middleware in a LangChain agent?**
Code that runs around each model or tool call without changing the loop. I use it for a step limit and for turning tool errors into messages. Other uses are logging, retries, and asking a person before a risky tool runs.
