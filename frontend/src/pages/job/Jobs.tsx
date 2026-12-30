import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from '../../api'

type JobRow = { id: number; title: string; company: string; summary: string; score: number | null }
type Job = JobRow & {
  required_skills: string[]
  nice_skills: string[]
  skills: { skill: string; kind: 'required' | 'nice'; found: boolean; evidence: string }[] | null
}

export default function Jobs() {
  const [resume, setResume] = useState('')
  const [savedResume, setSavedResume] = useState('')
  const [post, setPost] = useState('')
  const [jobs, setJobs] = useState<JobRow[]>([])
  const [open, setOpen] = useState<Job | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const loadJobs = useCallback(async () => setJobs(await api<JobRow[]>('/api/job/jobs')), [])

  const run = useCallback(async (label: string, action: () => Promise<void>) => {
    setBusy(label)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy('')
    }
  }, [])

  useEffect(() => {
    const first = setTimeout(() => run('Loading...', async () => {
      const saved = await api<{ content: string } | null>('/api/job/resume')
      setResume(saved?.content ?? '')
      setSavedResume(saved?.content ?? '')
      await loadJobs()
    }))
    return () => clearTimeout(first)
  }, [loadJobs, run])

  return (
    <>
      <label className="field">
        Your resume, as plain text
        <textarea rows={8} value={resume} onChange={(e) => setResume(e.target.value)} placeholder="Paste your resume here" />
      </label>
      <button
        disabled={!!busy || resume.trim().length < 30 || resume.trim() === savedResume}
        onClick={() => run('Saving...', async () => {
          const saved = await api<{ content: string }>('/api/job/resume', { method: 'PUT', json: { content: resume } })
          setResume(saved.content)
          setSavedResume(saved.content)
          setOpen(null) // old scores belong to the old resume
          await loadJobs()
        })}
      >
        {savedResume && resume.trim() === savedResume ? 'Resume saved' : 'Save resume'}
      </button>

      <h2>Add a job</h2>
      <label className="field">
        Paste a job post
        <textarea rows={6} value={post} onChange={(e) => setPost(e.target.value)} placeholder="Paste the full text of the post" />
      </label>
      <button
        disabled={!!busy || post.trim().length < 30}
        onClick={() => run('Reading the job post...', async () => {
          setOpen(await api<Job>('/api/job/jobs', { json: { content: post } }))
          setPost('')
          await loadJobs()
        })}
      >
        Add job
      </button>
      {busy && <p className="muted" role="status">{busy}</p>}
      {error && <p className="error" role="alert">{error}</p>}

      <h2>Saved jobs</h2>
      {jobs.length === 0 && <p className="muted">No jobs yet. Paste a post above.</p>}
      <ul className="list">
        {jobs.map((j) => (
          <li key={j.id}>
            <span>
              {j.title}{j.company && `, ${j.company}`} {j.score !== null && <span className="badge">{j.score}% match</span>}
            </span>
            <span className="row">
              <button disabled={!!busy} onClick={() => run('Opening...', async () => setOpen(await api<Job>(`/api/job/jobs/${j.id}`)))}>Open</button>
              <button
                disabled={!!busy || !savedResume}
                onClick={() => run('Comparing with your resume...', async () => {
                  setOpen(await api<Job>(`/api/job/jobs/${j.id}/match`, { method: 'POST' }))
                  await loadJobs()
                })}
              >
                Match my resume
              </button>
              <button
                disabled={!!busy}
                onClick={() => {
                  if (!confirm(`Delete ${j.title}?`)) return
                  run('Deleting...', async () => {
                    await api(`/api/job/jobs/${j.id}`, { method: 'DELETE' })
                    if (open?.id === j.id) setOpen(null)
                    await loadJobs()
                  })
                }}
              >
                Delete
              </button>
            </span>
          </li>
        ))}
      </ul>
      {open && (
        <article className="card">
          <h2>{open.title}{open.company && `, ${open.company}`}</h2>
          <p>{open.summary}</p>
          {open.skills ? (
            <>
              <h3>Match: {open.score}%</h3>
              <ul>
                {open.skills.map((s) => (
                  <li key={s.skill}>
                    <span className={s.found ? 'good' : 'error'}>{s.found ? '✓' : '✗'} {s.skill}</span>
                    {s.kind === 'nice' && ' (nice to have)'}
                    {s.evidence && <span className="muted"> “{s.evidence}”</span>}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <>
              <h3>Required skills</h3>
              <ul>{open.required_skills.map((s) => <li key={s}>{s}</li>)}</ul>
              {open.nice_skills.length > 0 && <><h3>Nice to have</h3><ul>{open.nice_skills.map((s) => <li key={s}>{s}</li>)}</ul></>}
            </>
          )}
        </article>
      )}
    </>
  )
}
