# Job search helper, stage 3: a job agent with tools

**What you can do:** ask "Compare my jobs and draft a cover letter for the best one". The agent finds the jobs, compares them and writes the letter. The documents appear under the chat.

**Framework:** LangChain, as in study stage 3.

**Files:** `backend/app/job_agent.py` (tools and prompt), `job_docs.py` (writing), `frontend/src/pages/job/JobAgent.tsx`

The agent is the same `run_agent()` as in [study stage 3](study-3-agent.md). Read that page first. Only the tools and the instructions are new, which shows that **an agent = loop + instructions + tools**.

## The flow

```mermaid
flowchart TD
    U[Your request] --> A[LangChain agent]
    A <--> L[list_jobs]
    A <--> C[compare_jobs]
    A <--> T[tailor_resume]
    A <--> D[draft_cover_letter]
    T --> P[(documents)]
    D --> P
    P --> V[Shown under the chat]
    A --> R[Short answer]
```

## How it was built, step by step

### 1. Four tools

```mermaid
sequenceDiagram
    participant Y as You
    participant A as Agent
    participant T as Tools
    Y->>A: Compare my jobs, draft a letter for the best
    A->>T: list_jobs()
    T-->>A: ids and titles
    A->>T: compare_jobs([1, 2, 3])
    T-->>A: Scores and missing skills
    A->>T: draft_cover_letter(1)
    T-->>A: Saved, with any warnings
    A->>Y: Which job is best and why
```

| Tool | What it does |
|---|---|
| `list_jobs` | ids and titles of the saved jobs |
| `compare_jobs` | scores several jobs, best first, with matched and missing skills |
| `tailor_resume` | writes and saves a resume version for one job |
| `draft_cover_letter` | writes and saves a cover letter for one job |

For the request above, the agent called `list_jobs`, then `compare_jobs`, then `draft_cover_letter` for the winner. Nobody programmed that order.

### 2. Tools that do a whole job

```mermaid
flowchart LR
    A[Agent: one call] --> C[compare_jobs]
    C --> J1[Match job 1]
    C --> J2[Match job 2]
    C --> J3[Match job 3]
    J1 --> S[Sorted, best first]
    J2 --> S
    J3 --> S
    S --> A
```

`compare_jobs` takes a list of ids and matches them in parallel. With a tool for only one job, comparing five jobs would need five requests from the model. Fewer, bigger tools make an agent faster and more reliable.

### 3. An AI call inside a tool

```mermaid
flowchart LR
    A[Agent decides WHAT to write] -->|LangChain tool| D[draft_cover_letter]
    D -->|plain OpenAI call| W[Writing prompt knows HOW]
    W --> S[(Saved document)]
```

`draft_cover_letter` makes its own call with its own prompt. That inner call uses the plain OpenAI API (`llm.complete`), because one question and one answer needs no framework. The agent decides **what** to write, and the writing prompt knows **how**. Each prompt stays short, with one task.

### 4. Honest documents

```mermaid
flowchart TD
    D[Draft] --> N{Number that is not in<br/>the resume or the post?}
    N -->|yes| W[Warning to the agent] --> Y[Agent tells you]
    N -->|no| O[No warning]
```

The `HONEST` rules are added to both writing prompts: use only facts from the resume, keep the job titles, and don't turn total years into years of one skill. The last two were added after testing, when a draft gave the candidate the title of the job they were applying for.

The code also compares numbers. If the draft says "40%" and neither the resume nor the post has a 40, the tool returns a warning and the agent passes it on.

### 5. Long text goes to the page, not through the model

```mermaid
flowchart LR
    W[Written document] --> P[(Postgres)] --> V[Page shows the full text]
    W --> A[Agent] --> S[Says in a few lines<br/>what it emphasised]
```

The document is saved in Postgres and shown on the page. The agent is told not to repeat it. That saves tokens and time, and the text can't change on the way.

## Interview questions

**1. How do you design good tools for an agent?**
Clear names, a description that says when to use the tool, few and simple arguments, and results with only what the model needs. Error messages should say how to fix the problem. One tool should finish a useful piece of work.

**2. The model calls a tool with an id that doesn't exist. What do you do?**
The tool raises a `ToolError`, and my middleware sends its text to the model: "There is no saved job with id 999". The model can then call `list_jobs`. I never trust the arguments just because the model produced them.

**3. How many tools can an agent have?**
There is no fixed number, but too many similar tools confuse the model and use up context. I keep them few and distinct. With many, I would load only the relevant ones or split the work between agents.

**4. Workflow or agent for this feature?**
An agent, because requests differ: compare only, write only, or both. For a fixed sequence, a workflow would be cheaper and easier to test.

**5. How do you stop the model from adding false claims to a resume?**
Several layers: strict rules in the prompt, a check of numbers in code, a reviewer step in stage 4, and a person who reads it at the end. No single layer is enough.

**6. Which actions should an agent never do alone?**
Anything that can't be undone or affects other people: sending, paying, deleting. Here the agent can only create drafts. If I added sending, the code would require a person's confirmation; I wouldn't rely on the prompt for that.

**7. Could you build this agent without LangChain?**
Yes. I would write the tool schemas, the loop and the matching of results to calls myself. The prompts and what the tools do would stay the same, which shows that most of the value is in them.

**8. What is MCP, and how is it related?**
The Model Context Protocol is an open standard for connecting AI applications to tools and data. With function calling, I define tools inside my own app. With MCP, a server offers tools that many AI applications can use. The model still chooses tools the same way.
