import { useCallback, useEffect, useRef, useState } from 'react'
import { api, errorText } from '../../api'
import Quiz from '../../components/Quiz'

type NoteRow = { id: number; filename: string; status: 'pending' | 'processing' | 'ready' | 'failed'; error: string | null }
type Note = NoteRow & {
  summary: string | null
  key_points: string[]
  quiz: { id: number; question: string; options: string[]; answer: string }[]
}

export default function Notes() {
  const [notes, setNotes] = useState<NoteRow[]>([])
  const [open, setOpen] = useState<Note | null>(null)
  const [error, setError] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)

  const load = useCallback(async () => {
    try {
      setNotes(await api<NoteRow[]>('/api/study/notes'))
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  // The background job works on its own, and files can arrive in the inbox folder, so keep checking.
  useEffect(() => {
    const first = setTimeout(load)
    const timer = setInterval(load, 3000)
    return () => { clearTimeout(first); clearInterval(timer) }
  }, [load])

  async function run(action: () => Promise<void>) {
    setError('')
    try {
      await action()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const upload = (file: File) => run(async () => {
    const form = new FormData()
    form.append('file', file)
    await api('/api/study/notes', { form })
    await load()
  })
  const show = (id: number) => run(async () => setOpen(await api<Note>(`/api/study/notes/${id}`)))
  const remove = (note: NoteRow) => run(async () => {
    if (!confirm(`Delete ${note.filename} and its quiz?`)) return
    await api(`/api/study/notes/${note.id}`, { method: 'DELETE' })
    if (open?.id === note.id) setOpen(null)
    await load()
  })

  return (
    <>
      <label className="field">
        Upload notes (.txt, up to 100 KB)
        <input
          ref={fileInput}
          type="file"
          accept=".txt"
          onChange={async (e) => {
            const file = e.target.files?.[0]
            if (file) await upload(file)
            if (fileInput.current) fileInput.current.value = ''
          }}
        />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      {notes.length === 0 && <p className="muted">No notes yet. Upload a file to get a summary and a quiz.</p>}
      <ul className="list">
        {notes.map((n) => (
          <li key={n.id}>
            <span>{n.filename} <span className={`badge ${n.status}`}>{n.status}</span></span>
            {n.error && <span className="error">{n.error}</span>}
            <span className="row">
              <button disabled={n.status !== 'ready'} onClick={() => show(n.id)}>Open</button>
              <button onClick={() => remove(n)}>Delete</button>
            </span>
          </li>
        ))}
      </ul>
      {open && (
        <article className="card" key={open.id}>
          <h2>{open.filename}</h2>
          <p>{open.summary}</p>
          <h3>Key points</h3>
          <ul>{open.key_points.map((k) => <li key={k}>{k}</li>)}</ul>
          <h3>Quiz</h3>
          <Quiz questions={open.quiz} />
        </article>
      )}
    </>
  )
}
