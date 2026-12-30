# Study helper, stage 4: the exam planner

**What you can do:** type "Prepare me for Friday's test on photosynthesis". You get a plan with topics and quizzes. After each round it finds your weak spots, writes a short lesson for each one, and makes a new quiz about exactly what you got wrong.

**What changed from stage 3:** the tutor answers one message at a time. The planner has a **goal**, keeps its **state** over days, and **adjusts** to results.

**Framework:** LangGraph for the steps. The agents inside the steps are the LangChain agents from stage 3.

**File:** `backend/app/study_planner.py`

## The flow

```text
Goal ─> planner agent reads notes ─> saves topics ─> quiz for each topic
                                                          │
          ┌───────────────────────────────────────────────┘
          v
   you answer ─> code grades ─> all mastered? ─yes─> complete
          ^                          │no
          │                          v
   new quizzes <─ coach agent: looks at mistakes, re-teaches, writes quizzes
```

## How it was built, step by step

### 1. State in the database

You may answer today and come back tomorrow, so nothing can live only in memory. `study_plans` holds the goal, `plan_topics` holds each topic with its mastery, and the questions and answers link to a topic.

### 2. The LangGraph graph

LangGraph describes a process as a graph:

- **State:** a dictionary that the steps share. Here it is `PlanState`.
- **Node:** a function. It gets the state and returns what changed.
- **Edge:** what runs next. A **conditional edge** is a function that decides.

```text
START ─┬─ new goal ─────> plan ──> save ──┐
       ├─ answers ──────> grade ─┐        ├──> write_quiz ×N ──> finish ──> END
       └─ carry on ──────────────┴> coach ┘
                                 └─ all mastered ──> END
```

```python
graph.add_node("coach", coach_node, retry_policy=retry)
graph.add_conditional_edges("grade", next_after_grading, ["coach", "write_quiz", "finish", END])
```

What LangGraph does for us:

| Feature | Without LangGraph |
|---|---|
| **`Send`** starts one `write_quiz` for each topic, side by side, and waits for all | your own thread pool |
| **`RetryPolicy`** runs a node again after an unusable AI reply | `try` and loops around each step |
| **Conditional edges** show every possible path in one place | `if` statements spread over functions |

Under the hood it is simple: run the ready nodes, merge what they return into the state, ask the edges what is next, repeat until `END`.

The graph runs once per request. While you answer the quiz nothing is running, because everything needed later is in our tables. LangGraph can also save its own state (a **checkpointer**) and pause for a person (`interrupt`). We don't need them here, since the page shows plans and scores from the tables anyway.

### 3. The planner agent

It gets today's date, because a model doesn't know it and couldn't work out "Friday". It lists and searches your notes, then calls `save_plan`.

`save_plan` checks the plan: every topic must be found in the notes, and the date can't be in the past. If not, the agent gets an error and tries again.

### 4. Grading is done by code

The `grade` node marks the round and updates each topic: `mastered` at 80% or more, otherwise `weak`. With 3 questions, all 3 must be right.

The plan row is locked with `FOR UPDATE`, so a double click can't be graded twice.

### 5. The coach agent

When a topic is weak, the coach gets five tools: `get_progress`, `search_notes`, `reteach_topic`, `make_practice_quiz` and `add_topic`. It looks at *which* wrong answer you chose, works out the misunderstanding, and decides what to teach next.

Its tools are created for one plan only, so it can't change another plan by using a wrong id.

### 6. The agent decides, the code guarantees

This is the main design idea:

| The agent decides | The code guarantees |
|---|---|
| which topics to study | every topic is in your notes |
| what the misunderstanding is | the score is right |
| what to teach and ask next | every unfinished topic gets a quiz, even if the agent forgets |
| what to say to you | the plan ends: when all is mastered, or after 5 rounds |

`missing_quizzes` is the safety net. A test covers it: an agent that uses no tools at all still leaves you with a working plan.

### 7. When the AI fails in the middle

Grades are saved **before** the coach runs. The coach is retried once. If it fails again, your answers are safe and the page shows "Prepare the next round" to try again.

## Limits to know about

- Creating a plan or finishing a round takes about 10 to 60 seconds, and the page waits. With many users, this belongs in a background job like stage 2.
- There is no login, so everyone who can open the app sees the same data. That is fine on your own computer, but not on the internet.

## Interview questions

**1. What is the difference between an AI agent and agentic AI?**
The terms overlap and people use them differently. I use "agent" for a model that uses tools to answer a request, and "agentic" for a system that works towards a goal over many steps: it plans, acts, checks the results and changes the plan.

**2. How do you make an agentic system reliable?**
Let the model make the judgement calls, and keep facts and rules in code: scoring, limits, permissions and stopping. Validate every tool call, save state after each step, and add a safety net for when the model skips something.

**3. Where do you keep the agent's memory?**
Short-term memory is the message list during one run. Long-term memory is in Postgres: topics, answers and mastery. Each new run reads a short, fresh view through `get_progress`, not the full old conversation. That is cheaper and always up to date.

**4. When should an agent stop?**
At a condition that code can check, such as all topics mastered, plus hard limits on steps, rounds and cost. "The model says it is finished" isn't enough.

**5. How do you test something that gives different output every time?**
I test my code with a fake model that plays back scripted tool calls, including bad ones. That is fast, free and repeatable. For quality, I run the real model on example cases and check properties, such as "every topic is in the notes", not exact words. A set of such cases is called an eval.

**6. When would you not use an agent?**
When the steps are known in advance. Stage 2 is a fixed workflow, because every note needs the same steps. Agents cost more, are slower and are harder to predict, so I use one only when the next step depends on what was found.

**7. Two requests arrive at the same time. What could go wrong?**
Without protection, answers could be graded twice or a topic could get two quizzes. I lock the row in the transaction and check again after getting the lock.

**8. How would you control cost in production?**
Limit steps and rounds, use a small model for simple steps, send only the needed context, cache results, log tokens per user, and set spending limits.

**9. What is LangGraph, and how is it different from LangChain?**
LangChain gives you parts such as models, tools and a ready-made agent. LangGraph controls the process: nodes, edges and shared state, with loops, branches, parallel steps and retries. They work together, and LangChain's `create_agent` itself runs on LangGraph.

**10. When do you use LangGraph and not a simple agent?**
When the process has fixed points that must happen, such as grading before coaching, or needs branches, parallel work or pauses. An agent alone might skip a step. For one request with a few tools, a simple agent is enough.

**11. How does parallel work in LangGraph, and what is a reducer?**
An edge returns a list of `Send` objects, and each one starts a node with its own input. When parallel nodes write to the same key, a reducer says how to combine the values. In the job helper, `Annotated[list[dict], add]` joins the lists. Without it, LangGraph reports an error.

**12. What must you watch when a node can be retried?**
It runs again from the start, so repeating it must be harmless. Here a lesson is overwritten and a topic can't get a second open quiz. The `grade` node isn't retried, and it runs in one transaction.

**13. Compare the same feature with plain function calling and with a framework.**
Plain: you see every call, there are few dependencies, and you write loops, parallel work and retries yourself. Framework: less code for those parts and a clear structure, but more to learn and more versions to maintain. I built this project with the plain version first and then moved it. The prompts, tools and rules stayed almost the same.
