# Study helper, stage 3: a tutor agent with tools

**What you can do:** chat with a tutor that searches your notes, writes quizzes from them and checks your answers. Open "tool calls" above a reply to see what it did.

**What changed from stage 2:** in stage 2, the code decided every step. Now **the model decides which tool to use**, and the code runs it.

**Files:** `backend/app/agent.py` (the loop), `study_agent.py` (tools and prompt), `quiz.py` (search, quiz, grading)

## How it was built, step by step

### 1. Function calling

The model can't run code. You describe your functions, and it answers with a request such as "call `search_notes` with this query". Your code runs the function and sends back the result.

### 2. The agent loop (`agent.py`)

This is the most important code in the project. Simplified:

```python
for turn in range(max_steps + 1):
    response = client.responses.create(input=items, tools=specs, ...)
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
Code:  runs it, adds 3 chunks of your notes
Model: "According to sample_notes.txt, they are equal in the first period because..."
```

Details that matter:

- **`call_id`** connects each result to its request, because the model may ask for several tools at once. They run in parallel.
- **Errors go to the model as text.** Told "there is no question Q99", it can correct itself. A crash would end the chat.
- **The step limit** stops endless loops. On the last turn, `tool_choice="none"` forces an answer.

### 3. Why the Responses API?

Stages 1 and 2 use Chat Completions. With your model, Chat Completions refuses function tools unless reasoning is switched off. The Responses API supports both together. It is still plain function calling, with no framework.

`store=False` means OpenAI doesn't store the conversation for later use, so our code sends back all the items, including the model's encrypted reasoning.

### 4. Tool descriptions from Pydantic

Each tool has a Pydantic class for its arguments. It is used twice: to create the strict JSON schema the model sees, and to check the arguments that come back.

### 5. Search by meaning (RAG)

An **embedding** turns text into a list of 1,536 numbers. Texts with similar meaning get similar numbers.

1. When a note is saved, it is cut into chunks of about 900 characters. Each chunk gets an embedding.
2. A question gets an embedding too.
3. Postgres returns the closest chunks: `ORDER BY embedding <=> query`. In pgvector, `<=>` is cosine distance.
4. The model answers from those chunks.

This is **RAG**, retrieval-augmented generation. Chunks below a similarity of 0.25 are dropped, because the database always returns *something*, even when nothing fits.

Chunks overlap by 150 characters, so a sentence at a border isn't lost.

### 6. Don't let the model do what code does better

- `check_answer` compares with the saved answer. No AI grading, so no wrong marks.
- `make_quiz` doesn't tell the agent the right answers, so it can't reveal them early.
- Options are shuffled in code, because models tend to put the right answer in the same place.

## Interview questions

**1. What is an AI agent?**
A model that works in a loop with tools: it chooses an action, sees the result and decides what to do next, until the goal is reached. The difference from a workflow is that the model, not the code, chooses the steps.

**2. Explain function calling from start to end.**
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

**9. Why write the loop by hand instead of using LangChain?**
The loop is about 40 lines. By hand, I can see and control errors, limits and cost. A framework helps when you need its many integrations.
