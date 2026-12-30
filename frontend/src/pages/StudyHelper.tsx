import { useState } from "react";

export default function StudyHelper() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  type Msg = { role: "user" | "assistant"; content: string };
  const [messages, setMessages] = useState<Msg[]>([]);

async function send() {
  const next: Msg[] = [...messages, { role: "user", content: question }];
  setMessages(next);
  setQuestion("");
  setError("");
  setLoading(true);
  try {
    const res = await fetch("/api/study/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: next }),
    });
    if (!res.ok) throw new Error(`Server error ${res.status}`);
    const data = await res.json();
    setMessages([...next, { role: "assistant", content: data.answer }]);
  } catch {
    setMessages(messages);
    setQuestion(question);
    setError("Something went wrong. Please try again.");
  } finally {
    setLoading(false);
  }
}

  return (
    <div>
      <h1>Study helper</h1>
      <textarea disabled={loading} value={question} onChange={(e) => setQuestion(e.target.value)} />
      <button onClick={send} disabled={loading || !question}>
        {loading ? "Thinking..." : "Send"}
      </button>
      <div>
        {messages.map((msg, i) => (
          <p key={i} className={msg.role === "user" ? "text-blue-500" : "text-green-500"}>
            <strong>{msg.role === "user" ? "You" : "Assistant"}:</strong> {msg.content}
          </p>
        ))}
        {error && <p style={{ color: "red" }}>{error}</p>}
      </div>
    </div>
  );
}