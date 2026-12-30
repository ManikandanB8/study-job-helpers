# Study helper, stage 3: a tutor agent with tools

**What you can do:** chat with a tutor that searches your notes, writes quizzes from them and checks your answers. Open "tool calls" above a reply to see what it did.

**What changed from stage 2:** in stage 2, the code decided every step. Now **the model decides which tool to use**, and the code runs it.

**Framework:** LangChain, for the agent, the tools and the note search. Stages 1 and 2 call the OpenAI API directly.

**Files:** `backend/app/agent.py` (the agent), `study_agent.py` (tools and prompt), `quiz.py` (search, quiz, grading), `llm.py` (the LangChain model)

## How it was built, step by step

### 1. Function calling

The model can't run code. You describe your functions, and it answers with a request such as "call `search_notes` with this query". Your code runs the function and sends back the result.

### 2. The agent loop: what happens under the hood

Every agent, with or without a framework, runs this loop. With the plain OpenAI API it looks like this (simplified):

```python
for turn in range(max_steps):
    response = client.responses.create(input=items, tools=schemas, ...)
    calls = [item for item in response.output if item.type == "function_call"]
    if not calls:
        return response.output_text       # no tool needed: this is the answer
    items += response.output              # remember what it asked for
    for call in calls:
        items.append(result_of(call))     # give it the result, then go round again
```

An example with one question:

```text
You:   What makes simple and compound interest equal at first?
Model: call search_notes("simple and compound interest equal")
Code:  runs it, adds chunks of your notes
Model: "According to sample_notes.txt, they are equal in the first period because..."
```

The first version of this project had that loop written by hand. You can still read it, about 40 lines:

```powershell
git show 6c26f91:backend/app/agent.py
```

**Read it once.** It is the best preparation for the question "what does LangChain do for you?".

### 3. The same loop with LangChain (`agent.py`)

```python
agent = create_agent(llm.chat_model(), tools, system_prompt=..., middleware=[Guard(max_steps)])
result = agent.invoke({"messages": messages})
```

What LangChain replaced:

| Plain OpenAI API | LangChain |
|---|---|
| dictionaries such as `{"role": "user", ...}` | message classes: `HumanMessage`, `AIMessage`, `ToolMessage` |
| `client.responses.create(...)` | `ChatOpenAI`, with the same methods for other providers |
| a JSON schema and argument checks for each tool | `@tool` creates both from the type hints and docstring |
| the `for` loop, and matching results by `call_id` | `create_agent` |
| running several tools at once | `create_agent` does it |
| `embeddings.create` and your own search function | `OpenAIEmbeddings` and a `BaseRetriever` |

What it did **not** replace: the prompt, the tools themselves, the SQL, the limits and the tests.

**Middleware** is our own code around each model call and tool call. `Guard` does three things:

- **Step limit.** After 8 rounds it sets `tool_choice="none"`, so the model must answer with what it has. Endless loops are impossible.
- **No blank results.** LangChain turned an empty list into an empty text. The model thought the tool was broken and called it 8 times. Now it is told that the list is empty. Testing with an empty database found this.
- **Useful errors.** Told "There is no question Q99", the model can correct itself. A crash would end the chat.

`ChatOpenAI` uses OpenAI's **Responses API** here (`use_responses_api=True`). With your model, the older Chat Completions API refuses tools unless reasoning is switched off.

### 4. A tool is a function with a good description

```python
@tool
def make_quiz(topic: Annotated[str, Field(description="...")], count: Annotated[int, Field(ge=1, le=5)]):
    """Create and save a multiple-choice quiz from the notes."""
```

The model reads the docstring to decide **when** to use the tool, so it is really part of the prompt. `ge=1, le=5` is checked before the function runs. A wrong value goes back to the model as an error.

### 5. Search by meaning (RAG)

An **embedding** turns text into a list of 1,536 numbers. Texts with similar meaning get similar numbers.

1. When a note is saved, it is cut into chunks of about 900 characters. Each chunk gets an embedding.
2. A question gets an embedding too.
3. Postgres returns the closest chunks: `ORDER BY embedding <=> query`. In pgvector, `<=>` is cosine distance.
4. The model answers from those chunks.

`NoteRetriever` in `quiz.py` puts this query inside a LangChain **retriever**: text in, a list of `Document` objects out. LangChain also has a ready-made pgvector store, but we already have our own tables, where notes, chunks and quizzes are saved together in one transaction.

This is **RAG**, retrieval-augmented generation. Chunks below a similarity of 0.25 are dropped, because the database always returns *something*, even when nothing fits.

Chunks overlap by 150 characters, so a sentence at a border isn't lost.

### 6. Don't let the model do what code does better

- `check_answer` compares with the saved answer. No AI grading, so no wrong marks.
- `make_quiz` doesn't tell the agent the right answers, so it can't reveal them early.
- Options are shuffled in code, because models tend to put the right answer in the same place.

## Interview questions

**1. What is an AI agent?**
A model that works in a loop with tools: it chooses an action, sees the result and decides what to do next, until the goal is reached. The difference from a workflow is that the model, not the code, chooses the steps.

**2. Explain function calling from start to end, without a framework.**
I send the messages and tool schemas. The model returns a function call with a name, JSON arguments and an id. I validate the arguments, run the function, and send the output back with the same id. The model then answers or asks for another tool.

**3. How do you stop an agent from running forever?**
A maximum number of steps, timeouts on each call, and limits inside expensive tools. At the limit I force a final answer, so the user still gets something.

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

**10. When would you use LangChain, and when not?**
I use it when an app has agents, tools and retrieval, or may change provider. For one or two simple calls I use the plain SDK, because there is less to learn, update and debug. In this project, chat and JSON extraction use the plain API, and the agents use LangChain.

**11. What are the disadvantages of LangChain?**
Another layer between you and the API, so errors can be harder to trace. Its interfaces have changed often between versions, so I pin exact versions. New provider features may arrive later. That is why it helps to know the plain API first.

**12. What is middleware in a LangChain agent?**
Code that runs around each model or tool call without changing the loop. I use it for a step limit and for turning tool errors into messages. Other uses are logging, retries, and asking a person before a risky tool runs.
