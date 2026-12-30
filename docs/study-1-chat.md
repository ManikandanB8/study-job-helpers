# Study helper, stage 1: chat with history

**What you can do:** ask a question, get a simple explanation, and ask follow-up questions that remember what came before.

**Framework:** none. This stage calls the OpenAI API directly.

**Files:** `backend/app/chat.py`, `backend/app/schemas.py`, `backend/app/study_routes.py`, `frontend/src/components/Chat.tsx`

## The flow

```mermaid
flowchart LR
    U[You type a question] --> R[React adds it to the history]
    R -->|whole history| F[FastAPI checks the input]
    F -->|system prompt + history| O[OpenAI]
    O -->|answer| F --> R --> U
```

## How it was built, step by step

### 1. One call to the model

```mermaid
flowchart LR
    S[System message<br/>from the server] --> M[Messages list]
    H[History<br/>from the browser] --> M
    M --> C[chat.completions.create]
    C --> A[Reply text]
```

`ask()` in `chat.py` sends a list of messages and returns the reply text:

```python
messages = [{"role": "system", "content": system}] + history
response = llm.client.chat.completions.create(model=llm.model_name(), messages=messages)
return response.choices[0].message.content
```

There are three roles:

| Role | Who wrote it | What it is for |
|---|---|---|
| `system` | you, the developer | sets the behaviour: "You are a study helper..." |
| `user` | the student | the questions |
| `assistant` | the model | its earlier answers |

The system message is added on the server. The browser never sends it, so a user can't replace it.

### 2. History

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant O as OpenAI
    B->>S: What is RAM?
    S->>O: system + 1 message
    O-->>B: RAM is...
    Note over B: Saves both messages
    B->>S: 3 messages, the last is "Is it faster than a disk?"
    S->>O: system + the latest 20 at most
    O-->>B: Yes, because...
```

**The model remembers nothing between calls.** The chat seems to have a memory only because the browser sends the whole conversation every time:

```text
Call 1: [user: What is RAM?]
Call 2: [user: What is RAM?, assistant: RAM is..., user: Is it faster than a disk?]
```

Without the first two messages in call 2, the model couldn't know what "it" means.

Longer history means more tokens, so each question costs more than the last. `ChatRequest.history()` sends only the latest 20 messages. The price is that very old messages are forgotten.

### 3. Checking the input

```mermaid
flowchart LR
    R[Request] --> P{Pydantic: roles and<br/>text are valid?}
    P -->|no| E[422 error, no AI call]
    P -->|yes| K[Keep the latest 20] --> O[OpenAI]
```

`Message` allows only the roles `user` and `assistant`. If a browser sends `"role": "system"`, Pydantic refuses it and FastAPI answers 422 before any money is spent on an AI call.

### 4. The page

```mermaid
flowchart TD
    S[Send] --> A[Show your message at once]
    A --> W[Show Thinking...]
    W --> Q{Did it work?}
    Q -->|yes| R[Show the reply]
    Q -->|no| B[Remove the message, put your<br/>text back, show the error]
```

`Chat.tsx` shows your message at once, then waits for the reply. If the call fails, it removes the message and puts your text back in the box, so you never have to retype it.

### 5. Errors and secrets

```mermaid
flowchart TD
    C[Call OpenAI, 90 s limit] --> Q{Result?}
    Q -->|good| A[Answer]
    Q -->|temporary error| R[Retry, at most 2 times] --> C
    Q -->|still failing| L[Real reason goes to the server log]
    L --> F[Friendly 502 message in the browser]
```

- The API key lives in `backend/.env`, which Git ignores. Only the server uses it.
- `main.py` turns every OpenAI error into a 502 with a friendly message. The real reason goes to the server log only.
- The shared client in `llm.py` waits at most 90 seconds per attempt and retries twice on temporary errors such as rate limits.

## Interview questions

**1. An LLM has no memory. How does a chatbot remember the conversation?**
The application stores the messages and sends them again with every request. The model reads the whole conversation each time as input. In this app the browser holds the history; a bigger product would keep it in a database.

**2. What is the difference between the system, user and assistant roles?**
System messages carry the developer's instructions and have higher priority. User messages carry the person's input. Assistant messages are earlier model replies, included so the model can see the conversation. I add the system message on the server so the client can't change it.

**3. What happens when a conversation gets very long?**
Cost and response time grow, and in the end you reach the context window limit. Common solutions are a sliding window (keep the last N messages), summarising older messages, or retrieving only the relevant ones. I used a sliding window of 20 because it is simple and predictable.

**4. What is a token?**
A piece of text the model reads or writes, on average about four characters of English. Pricing and context limits are counted in tokens, and both input and output count.

**5. What does temperature do?**
It controls randomness when the model picks the next token. Low values give more repeatable answers, high values give more variety. Even 0 doesn't guarantee identical answers. Some reasoning models don't let you set it.

**6. Why not call OpenAI directly from React?**
Everything in the browser is visible to the user, so the API key would leak. The back end keeps the key secret and is also where you validate input, limit usage and control the system prompt.

**7. How would you make replies appear word by word?**
With streaming: ask OpenAI for `stream=True`, forward the pieces from FastAPI with a `StreamingResponse` (often as server-sent events), and append them in React. The total time is the same, but the first words appear much sooner. This app doesn't stream yet, so it would be a good next exercise.

**8. The AI provider is slow or down. What should the app do?**
Set a timeout, retry temporary errors with increasing waits, don't retry errors that can't succeed (such as a bad key), return a clear message, and keep the user's input. This app does all of these.
