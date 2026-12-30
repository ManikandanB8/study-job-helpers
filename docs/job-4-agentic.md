# Job search helper, stage 4: the application agent

**What you can do:** give a goal such as "Prepare applications for my best 2 Python jobs". The agent searches your saved jobs, ranks them, writes a resume and a cover letter for the best ones, reviews its own work and revises it. You read each one and approve it.

**It never sends anything, and it never looks at job sites.** It only uses what you pasted.

**Framework:** LangGraph, with one LangChain agent in the first step.

**Files:** `backend/app/job_apply.py`, the review part of `job_docs.py`, `frontend/src/pages/job/Applications.tsx`

## The flow

Two LangGraph graphs, one inside the other. The inner one, `write` and `review`, runs once for the resume and once for the letter:

```mermaid
flowchart TD
    G[Your goal] --> choose[choose: agent searches<br/>and ranks saved jobs]
    choose -->|Send, one per job| prepare
    choose -->|nothing fits| summarise
    subgraph prepare[prepare: once per job, side by side]
        W[write] --> R[review]
        R -->|problems, 2 revisions at most| W
        R -->|approved or no tries left| S[(Save the drafts)]
    end
    prepare --> summarise
    summarise --> Y[You read and approve]
```

## How it was built, step by step

### 1. Search by meaning

```mermaid
flowchart LR
    Q[Python backend] --> E[Embedding]
    E --> P[(jobs in pgvector)]
    P --> L[Closest jobs first]
```

Each job got an embedding when it was saved. `search_saved_jobs("Python backend")` finds the closest ones, even when the post uses other words.

### 2. The agent chooses, and only that

```mermaid
flowchart TD
    S[search_saved_jobs] --> C[compare_jobs]
    C --> K[choose_jobs]
    S -->|poor results, other words| S
    K --> V{Compared first,<br/>and 3 at most?}
    V -->|no| X[Error to the agent] --> C
    V -->|yes| O[Chosen jobs]
    C -->|nothing fits| N[Explain why]
```

The `choose` node is an agent with three tools: `search_saved_jobs`, `compare_jobs` and `choose_jobs`. It can search again with different words, skip weak matches, and choose fewer than you asked for. In one test it was asked for two applications, prepared one, and explained that the second job needed skills the resume didn't have.

This is the part where a model is better than fixed rules. Writing and reviewing always happen in the same order, so the graph does them and not the agent.

### 3. Write, review, revise

```mermaid
flowchart TD
    S([START]) --> write
    write --> review
    review --> Q{Approved?}
    Q -->|yes| E([END])
    Q -->|no, tries left| F[Feedback] --> write
    Q -->|no, 2 revisions done| E
```

The draft graph is a pattern called **evaluator-optimizer**. The loop is one conditional edge:

```python
def good_enough(state):
    return END if state["review"].approved or state["revisions"] >= MAX_REVISIONS else "write"

graph.add_edge("write", "review")
graph.add_conditional_edges("review", good_enough, ["write", END])
```

The reviewer is a separate call with a strict prompt. It sees the original resume and lists every claim the resume doesn't support. A separate reviewer finds more than a writer who is asked "are you sure?".

### 4. Code has the last word

```mermaid
flowchart TD
    D[Draft] --> R[AI reviewer] --> C[Code adds every new number<br/>to the unsupported claims]
    C --> Q{Any unsupported claims?}
    Q -->|yes| N[Not approved, whatever<br/>the reviewer said]
    Q -->|no| V[The reviewer decides]
```

- A draft with an unsupported claim is never approved, even if the reviewer says it is.
- A new number in a draft always counts as unsupported.
- `choose_jobs` refuses a job that wasn't compared first, and more than 3 jobs. This also limits the cost.

### 5. What if it can't be fixed?

```mermaid
flowchart LR
    R[Resume review] --> Q{Both approved?}
    L[Letter review] --> Q
    Q -->|yes| A[ready]
    Q -->|no| B[needs attention,<br/>open problems listed]
```

After 2 revisions the application is saved as **needs attention**, with the open problems listed. It isn't hidden, and it isn't shown as good.

### 6. You approve

```mermaid
stateDiagram-v2
    [*] --> ready: reviews passed
    [*] --> needs_attention: open problems
    ready --> approved: you click approve
    needs_attention --> approved: you checked it and approve
    approved --> [*]: you apply yourself
```

The agent sets `ready` or `needs_attention`. Only your click sets `approved`, and that only marks it in the app. This is called **human in the loop**.

## What testing showed

In a live test the applications looked good, but a careful read found problems the reviewer had missed: a changed job title, and "3 years of experience" stretched to "3 years building REST APIs". Both prompts were tightened. Then a draft with three planted lies was tested, and the reviewer found all three.

**The reviewer is also a model and can miss things. Always read an application before you use it.**

## The whole project in one table

| Stage | Who decides the steps? | Study helper | Job helper |
|---|---|---|---|
| 1. Chat | nobody, one call | ask questions | ask for advice |
| 2. Automation | the code | notes to quiz | post to score |
| 3. Agent | the model, for one request | tutor | job assistant |
| 4. Agentic | the model, towards a goal, inside limits set by code | exam planner | application agent |

## Interview questions

**1. Explain the evaluator-optimizer pattern.**
One call writes, another checks it against clear criteria, and the feedback goes into the next draft, up to a limit. It works when quality can be judged and feedback really improves the result.

**2. Why use a separate call for the review?**
It has one task, a strict prompt and no interest in defending the draft. In the same conversation, models often agree with what they just wrote. A different model for the review can help too, because it makes different mistakes.

**3. Your reviewer is an LLM. How can you trust it?**
Not completely. I add checks in code for what can be checked, test the reviewer with planted errors, and keep a person at the end.

**4. What does human in the loop mean, and where do you put the human?**
A person must confirm certain steps. I put them before anything that can't be undone or that represents a person to others. For small, reversible steps, too many confirmations make people click without reading.

**5. One agent or several?**
I start with one. This project has one agent that chooses, and then fixed steps for writing and reviewing. Several independent agents make sense when tasks need different tools or can run in parallel, but they add cost, delay and new ways to fail.

**6. How do you find out why an agent did something strange?**
Log every step: tool, arguments, result and time. This app saves the agent's steps with each run and shows them on the page. In production I would add tracing, for example with LangSmith, after checking that personal data may be sent there. It is off in this project.

**7. Two applications finish at the same moment. How do you collect both results?**
Each `prepare` node returns its own list, and the state key has a reducer: `Annotated[list[dict], add]`. LangGraph joins the lists, then runs `summarise` once, after all of them finish. The database also has a unique rule for run and job as protection against duplicates.

**8. How would you move this to production?**
Add login and separate data per user, move long runs to a background queue with progress updates, add rate limits and spending limits, tracing, an eval set that runs before each prompt change, database migrations, backups and HTTPS.

**9. Why is the review loop a graph and not a `while` loop?**
A `while` loop would also work. The graph adds a retry for each step and shows the flow clearly. For a loop this small, both are good choices. The benefit grows with more steps and branches.

**10. Tell me about a problem you had in this project.**
A strong true example: with our model, function tools in Chat Completions failed because of reasoning. The error message named two solutions, both were tested, and the Responses API was chosen because it keeps reasoning between tool calls. Explain it in your own words, and only after you have read `llm.py` and `agent.py`.
