# Job search helper, stage 4: the application agent

**What you can do:** give a goal such as "Prepare applications for my best 2 Python jobs". The agent searches your saved jobs, ranks them, writes a resume and a cover letter for the best ones, reviews its own work and revises it. You read each one and approve it.

**It never sends anything, and it never looks at job sites.** It only uses what you pasted.

**Files:** `backend/app/job_apply.py`, the review part of `job_docs.py`, `frontend/src/pages/job/Applications.tsx`

## The flow

```text
Goal ─> search saved jobs ─> rank ─> choose ─> prepare each one ─> summary ─> YOU approve
                                                  │
                                                  v
                                   write ─> review ─> good? ─yes─> save as "ready"
                                     ^                  │no
                                     └── feedback ──────┘  (2 revisions at most)
```

## How it was built, step by step

### 1. Search by meaning

Each job got an embedding when it was saved. `search_saved_jobs("Python backend")` finds the closest ones, even when the post uses other words.

### 2. The agent chooses

It can search again with different words, skip weak matches, and prepare fewer than you asked for. It explains its choices in the summary. This is the part where a model is better than fixed rules.

### 3. Write, review, revise

`write_and_review()` is a pattern called **evaluator-optimizer**:

```python
draft = write_doc(...)
review = review_doc(draft)
while not review.approved and revisions < MAX_REVISIONS:
    draft = write_doc(..., previous=draft, feedback=...)
    review = review_doc(draft)
```

The reviewer is a separate call with a strict prompt. It sees the original resume and lists every claim the resume doesn't support. A separate reviewer finds more than a writer who is asked "are you sure?".

### 4. Code has the last word

- A draft with an unsupported claim is never approved, even if the reviewer says it is.
- A new number in a draft always counts as unsupported.
- A job must be ranked before an application can be prepared.
- At most 3 applications per run. This also limits the cost.

### 5. What if it can't be fixed?

After 2 revisions the application is saved as **needs attention**, with the open problems listed. It isn't hidden, and it isn't shown as good.

### 6. You approve

The agent sets `ready` or `needs_attention`. Only your click sets `approved`, and that only marks it in the app. This is called **human in the loop**.

## What testing showed

The first live run gave two good applications in 29 seconds, but a careful read found problems the reviewer had missed: a changed job title, and "3 years of experience" stretched to "3 years building REST APIs". Both prompts were tightened. Then a draft with three planted lies was tested, and the reviewer found all three.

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
I start with one. This project has one agent that calls a separate writer and reviewer as steps. Several independent agents make sense when tasks need different tools or can run in parallel, but they add cost, delay and new ways to fail.

**6. How do you find out why an agent did something strange?**
Log every step: tool, arguments, result and time. This app saves the steps with each run and shows them on the page. In production I would add tracing with token counts and cost.

**7. The agent asks for the same application twice at the same moment. What happens?**
Tool calls run in parallel threads, so a lock protects the check. The second request gets "already prepared". The database also has a unique rule for run and job, as a second protection.

**8. How would you move this to production?**
Add login and separate data per user, move long runs to a background queue with progress updates, add rate limits and spending limits, tracing, an eval set that runs before each prompt change, database migrations, backups and HTTPS.

**9. Tell me about a problem you had in this project.**
A strong true example: with our model, function tools in Chat Completions failed because of reasoning. I read the error, tested two solutions, and chose the Responses API because it keeps reasoning between tool calls. Explain it in your own words, and only after you have read `agent.py`.
