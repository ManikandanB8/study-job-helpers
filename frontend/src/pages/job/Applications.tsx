import { useEffect, useState } from 'react'
import { api, errorText } from '../../api'
import Steps, { type Step } from '../../components/Steps'
import DocumentText from './DocumentText'

type Kind = 'resume' | 'cover_letter'
type Review = { approved: boolean; unsupported_claims: string[]; improvements: string[]; revisions: number }
type Application = {
  id: number
  title: string
  company: string
  score: number
  status: 'ready' | 'needs_attention' | 'approved'
  reviews: Record<Kind, Review>
  documents: { id: number; kind: Kind; content: string }[]
}
type RunRow = { id: number; goal: string; applications: number }
type Run = { id: number; goal: string; summary: string; steps: Step[]; applications: Application[] }

const STATUS = { ready: 'ready for you to check', needs_attention: 'needs attention', approved: 'approved by you' }

export default function Applications() {
  const [runs, setRuns] = useState<RunRow[]>([])
  const [run, setRun] = useState<Run | null>(null)
  const [goal, setGoal] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api<RunRow[]>('/api/job/runs').then(setRuns, (e) => setError(errorText(e)))
  }, [])

  async function go(label: string, action: () => Promise<Run>) {
    setBusy(label)
    setError('')
    try {
      setRun(await action())
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy('')
      await api<RunRow[]>('/api/job/runs').then(setRuns, () => undefined)
    }
  }

  return (
    <>
      <form className="field" onSubmit={(e) => { e.preventDefault(); go('Searching, ranking, writing and reviewing... This can take a minute or two.', () => api<Run>('/api/job/runs', { json: { goal } })) }}>
        <label htmlFor="job-goal">What are you looking for?</label>
        <textarea id="job-goal" rows={2} placeholder="Prepare applications for my best 2 Python jobs" value={goal} onChange={(e) => setGoal(e.target.value)} />
        <div><button disabled={!!busy || goal.trim().length < 3}>Prepare applications</button></div>
      </form>
      <p className="muted">The agent uses only the jobs and resume you saved. It never sends anything: you check each application and apply yourself.</p>
      {busy && <p className="muted" role="status">{busy}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="list">
        {runs.map((r) => (
          <li key={r.id}>
            <span>{r.goal} <span className="badge">{r.applications} prepared</span></span>
            <button disabled={!!busy} onClick={() => go('Opening...', () => api<Run>(`/api/job/runs/${r.id}`))}>Open</button>
          </li>
        ))}
      </ul>
      {run && (
        <article className="card">
          <h2>{run.goal}</h2>
          <Steps steps={run.steps} />
          <p className="pre">{run.summary}</p>
          {run.applications.map((a) => (
            <section key={a.id}>
              <h3>
                {a.title}{a.company && `, ${a.company}`} <span className="badge">{a.score}% match</span>{' '}
                <span className={`badge ${a.status}`}>{STATUS[a.status]}</span>
              </h3>
              {a.documents.map((d) => (
                <div key={d.id}>
                  <DocumentText kind={d.kind} content={d.content} />
                  <p className="muted">
                    Self-review: {a.reviews[d.kind].approved ? 'passed' : 'not passed'}, {a.reviews[d.kind].revisions} revision(s)
                  </p>
                  {a.reviews[d.kind].unsupported_claims.length > 0 && (
                    <ul className="error">{a.reviews[d.kind].unsupported_claims.map((c) => <li key={c}>{c}</li>)}</ul>
                  )}
                  {a.reviews[d.kind].improvements.length > 0 && (
                    <details>
                      <summary>Reviewer's suggestions</summary>
                      <ul>{a.reviews[d.kind].improvements.map((s) => <li key={s}>{s}</li>)}</ul>
                    </details>
                  )}
                </div>
              ))}
              {a.status !== 'approved' && (
                <button disabled={!!busy} onClick={() => go('Saving...', () => api<Run>(`/api/job/applications/${a.id}/approve`, { method: 'POST' }))}>
                  I checked it, approve
                </button>
              )}
            </section>
          ))}
        </article>
      )}
    </>
  )
}
