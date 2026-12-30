import { useState } from "react";

export default function StudyHelper() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [loading, setLoading] = useState(false);

  async function send() {
    setLoading(true);
    const res = await fetch("/api/study/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    setAnswer(data.answer);
    setLoading(false);
  }

  return (
    <div>
      <h1>Study helper</h1>
      <textarea value={question} onChange={(e) => setQuestion(e.target.value)} />
      <button onClick={send} disabled={loading || !question}>
        {loading ? "Thinking..." : "Send"}
      </button>
      <p>{answer}</p>
    </div>
  );
}