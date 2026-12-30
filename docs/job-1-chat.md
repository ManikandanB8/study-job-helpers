# Job search helper, stage 1: chat

**What you can do:** ask for advice about resumes, interviews and applications, with follow-up questions.

**Framework:** none. This stage calls the OpenAI API directly.

**Files:** `backend/app/chat.py`, the `JOB_CHAT` prompt in `jobs.py`, `job_routes.py`, `frontend/src/components/Chat.tsx`

Read [study stage 1](study-1-chat.md) first. It explains roles, history and errors. This page covers what is new.

## The flow

```mermaid
flowchart LR
    U[You ask for advice] --> C[Chat.tsx]
    C -->|history| R["/api/job/chat"]
    R -->|JOB_CHAT prompt + history| O[OpenAI]
    O --> C
```

## How it was built, step by step

### 1. The same code, another prompt

```mermaid
flowchart LR
    S["/api/study/chat"] -->|study prompt| A["ask()"]
    J["/api/job/chat"] -->|JOB_CHAT prompt| A
    A --> O[OpenAI]
```

`ask()` got one extra parameter:

```python
def ask(history: list[dict], system: str = SYSTEM) -> str:
```

The study route uses the default prompt and the job route passes `JOB_CHAT`. One function serves two apps, and only the system prompt makes them different.

### 2. What the prompt says, and why

```mermaid
flowchart LR
    P[JOB_CHAT prompt] --> R[Role: job search helper]
    P --> S[Style: simple, one example]
    P --> L[Limits: no job sites,<br/>no saved data]
    P --> H[Honesty: never invent experience]
```

| Line in the prompt | Why it is there |
|---|---|
| "practical, honest advice" | sets the style |
| "Explain simply, with one example" | sets the shape of the answer |
| "You can't see job sites or the user's saved data in this chat" | without it, the model may pretend that it looked something up |
| "Never invent experience for the user" | made-up resume lines could cost you a job |

Telling a model what it **can't** do is as useful as telling it what to do.

### 3. One chat component

```mermaid
flowchart TD
    C[Chat.tsx] --> A[Study chat]
    C --> B[Tutor agent]
    C --> D[Job chat]
    C --> E[Job agent]
    B --> S[Steps.tsx shows the tool calls]
    E --> S
```

`Chat.tsx` receives the address of the back end as a prop. Four tabs in the two apps use it: two plain chats and two agents. The agents also return `steps`, which the component shows when they exist.

## Interview questions

**1. What makes a good system prompt?**
A clear role, the task, the limits, the output format and what to do when information is missing. Short and specific is better than long. I change one thing at a time and test it with the same example questions.

**2. What is the difference between zero-shot and few-shot prompting?**
Zero-shot gives only instructions. Few-shot adds a few example inputs and outputs. Examples help when the format or judgement is hard to describe, but they cost tokens on every call.

**3. Prompting, RAG or fine-tuning: how do you choose?**
Start with prompting. Add RAG when the model needs facts it doesn't have, such as private or recent data. Consider fine-tuning for a consistent style or format, not for adding facts.

**4. A user asks this chat for "today's Python jobs in Chennai". What should happen?**
The model has no live data here, so it should say so and not invent jobs. The prompt states this limit. To support it properly, you need a tool with a permitted data source.

**5. Can the user change the system prompt?**
Not through the API: the server adds it, and only `user` and `assistant` roles are accepted. A user can still try to talk the model out of its instructions, so never put secrets in a prompt or rely on it for security.

**6. How do you avoid repeating code between two similar features?**
Find what really differs and make it a parameter: here, the prompt on the server and the address in React. I don't build a general framework before there is a second use.

**7. How do you know if a prompt change made things better?**
Keep a small set of example questions, run the old and new prompts on all of them, and compare against written criteria. One good answer proves little, because replies vary.
