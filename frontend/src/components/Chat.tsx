import { useState } from 'react'
import { api, errorText } from '../api'
import Steps, { type Step } from './Steps'

type Msg = { role: 'user' | 'assistant'; content: string; steps?: Step[] }
type Props = { endpoint: string; placeholder: string; onReply?: () => void }

/** Chat box used by the plain chats and by the agents, which also return their steps. */
export default function Chat({ endpoint, placeholder, onReply }: Props) {
  const [messages, setMessages] = useState<Msg[]>([])
  const [text, setText] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function send() {
    const next: Msg[] = [...messages, { role: 'user', content: text }]
    setMessages(next)
    setText('')
    setError('')
    setLoading(true)
    try {
      const history = next.map(({ role, content }) => ({ role, content }))
      const data = await api<{ answer: string; steps?: Step[] }>(endpoint, { json: { messages: history } })
      setMessages([...next, { role: 'assistant', content: data.answer, steps: data.steps }])
      onReply?.()
    } catch (e) {
      setMessages(messages)
      setText(text)
      setError(errorText(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="chat">
      {messages.map((m, i) => (
        <div key={i} className={`bubble ${m.role}`}>
          {m.steps && <Steps steps={m.steps} />}
          {m.content}
        </div>
      ))}
      {loading && <p className="muted" role="status">Thinking...</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <form onSubmit={(e) => { e.preventDefault(); if (text.trim() && !loading) send() }}>
        <textarea
          aria-label="Message"
          rows={3}
          placeholder={placeholder}
          value={text}
          disabled={loading}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              e.currentTarget.form?.requestSubmit()
            }
          }}
        />
        <button disabled={loading || !text.trim()}>Send</button>
      </form>
    </div>
  )
}
