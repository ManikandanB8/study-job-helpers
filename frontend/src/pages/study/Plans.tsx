import { useEffect, useRef, useState } from 'react'
import { api, errorText } from '../../api'

type Topic = {
  id: number
  name: string
  why: string
  lesson: string | null
  mastery: number | null
  status: 'todo' | 'weak' | 'mastered' | 'skipped'
  open_questions: { id: number; question: string; options: string[] }[]
  answered: { id: number; question: string; given: string; correct: boolean; answer: string }[]
}
type PlanRow = { id: number; goal: string; test_date: string | null; status: string }
type Plan = PlanRow & { rounds: number; coach_note: string; needs_next_step: boolean; topics: Topic[] }

export default function Plans() {
  const [plans, setPlans] = useState<PlanRow[]>([])
  const [plan, setPlan] = useState<Plan | null>(null)
  const [goal, setGoal] = useState('')
  const [picked, setPicked] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const card = useRef<HTMLElement>(null)

  useEffect(() => {
    api<PlanRow[]>('/api/study/plans').then(setPlans, (e) => setError(errorText(e)))
  }, [])

  async function run(label: string, action: () => Promise<Plan>) {
    setBusy(label)
    setError('')
    try {
      setPlan(await action())
      setPicked({})
      // The coach's note is at the top, the submit button at the bottom.
      requestAnimationFrame(() => card.current?.scrollIntoView())
    } catch (e) {
      setError(errorText(e))
      // Grades are saved even if the coach failed after them, so show the latest state.
      if (plan) await api<Plan>(`/api/study/plans/${plan.id}`).then(setPlan, () => undefined)
    } finally {
      setBusy('')
      await api<PlanRow[]>('/api/study/plans').then(setPlans, () => undefined)
    }
  }

  const questions = plan?.topics.flatMap((t) => t.open_questions) ?? []
  const allPicked = questions.length > 0 && questions.every((q) => q.id in picked)

  return (
    <>
      <form
        className="field"
        onSubmit={(e) => {
          e.preventDefault()
          run('Reading your notes and planning...', () => api<Plan>('/api/study/plans', { json: { goal } }))
        }}
      >
        <label htmlFor="goal">What are you preparing for?</label>
        <textarea id="goal" rows={2} placeholder="Prepare me for Friday's test on photosynthesis" value={goal} onChange={(e) => setGoal(e.target.value)} />
        <div><button disabled={!!busy || goal.trim().length < 3}>Make a plan</button></div>
      </form>
      {busy && <p className="muted" role="status">{busy} This can take up to a minute.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="list">
        {plans.map((p) => (
          <li key={p.id}>
            <span>{p.goal} <span className={`badge ${p.status}`}>{p.status}</span></span>
            <button disabled={!!busy} onClick={() => run('Opening...', () => api<Plan>(`/api/study/plans/${p.id}`))}>Open</button>
          </li>
        ))}
      </ul>
      {plan && (
        <article className="card" ref={card}>
          <h2>{plan.goal}</h2>
          <p className="muted">
            {plan.test_date ? `Test date: ${plan.test_date}. ` : ''}Rounds done: {plan.rounds}
          </p>
          <p className="pre"><strong>Coach:</strong> {plan.coach_note}</p>
          {plan.topics.map((t) => (
            <section key={t.id}>
              <h3>
                {t.name} <span className={`badge ${t.status}`}>{t.status}{t.mastery !== null && ` ${Math.round(t.mastery * 100)}%`}</span>
              </h3>
              <p className="muted">{t.why}</p>
              {t.lesson && <p className="pre"><strong>Lesson:</strong> {t.lesson}</p>}
              {t.answered.length > 0 && (
                <details>
                  <summary>Your past answers ({t.answered.filter((a) => a.correct).length} of {t.answered.length} right)</summary>
                  <ul>
                    {t.answered.map((a) => (
                      <li key={a.id}>
                        {a.question} <span className={a.correct ? 'good' : 'error'}>{a.given} {a.correct ? '✓' : '✗'}</span>
                        {!a.correct && <> Right answer: {a.answer}</>}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              <div className="quiz">
                {t.open_questions.map((q) => (
                  <fieldset key={q.id} disabled={!!busy}>
                    <legend>{q.question}</legend>
                    {q.options.map((o) => (
                      <label key={o}>
                        <input type="radio" name={`q${q.id}`} checked={picked[q.id] === o} onChange={() => setPicked({ ...picked, [q.id]: o })} /> {o}
                      </label>
                    ))}
                  </fieldset>
                ))}
              </div>
            </section>
          ))}
          {questions.length > 0 && (
            <button
              disabled={!allPicked || !!busy}
              onClick={() => run('Marking, then adjusting your plan...', () => api<Plan>(`/api/study/plans/${plan.id}/answers`, { json: { answers: picked } }))}
            >
              {allPicked ? 'Submit answers' : 'Answer every question to submit'}
            </button>
          )}
          {plan.needs_next_step && (
            <button disabled={!!busy} onClick={() => run('Preparing the next round...', () => api<Plan>(`/api/study/plans/${plan.id}/next`, { method: 'POST' }))}>
              Prepare the next round
            </button>
          )}
        </article>
      )}
    </>
  )
}
