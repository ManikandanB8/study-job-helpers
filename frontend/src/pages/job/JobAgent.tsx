import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../../api'
import Chat from '../../components/Chat'
import DocumentText from './DocumentText'

type Doc = { id: number; kind: 'resume' | 'cover_letter'; content: string; title: string; company: string }

export default function JobAgent() {
  const [docs, setDocs] = useState<Doc[]>([])
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api<Doc[]>('/api/job/documents').then(setDocs, (e) => setError(errorText(e)))
  }, [])
  useEffect(load, [load])

  return (
    <>
      <Chat endpoint="/api/job/agent" placeholder="Try: compare my saved jobs, or draft a cover letter for the best one" onReply={load} />
      <h2>Your documents</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {docs.length === 0 && <p className="muted">Tailored resumes and cover letters appear here.</p>}
      {docs.map((d) => <DocumentText key={d.id} kind={d.kind} content={d.content} label={[d.title, d.company].filter(Boolean).join(', ')} />)}
    </>
  )
}
