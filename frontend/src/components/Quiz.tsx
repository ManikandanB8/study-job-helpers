import { useState } from 'react'

type Question = { id: number; question: string; options: string[]; answer: string }

/** Self-check quiz: shows right or wrong as soon as you pick. */
export default function Quiz({ questions }: { questions: Question[] }) {
  const [picked, setPicked] = useState<Record<number, string>>({})
  return (
    <ol className="quiz">
      {questions.map((q) => (
        <li key={q.id}>
          <p>{q.question}</p>
          {q.options.map((o) => {
            const done = q.id in picked
            const state = !done ? '' : o === q.answer ? 'right' : o === picked[q.id] ? 'wrong' : ''
            return (
              <button key={o} className={`option ${state}`} disabled={done} onClick={() => setPicked({ ...picked, [q.id]: o })}>
                {o}{state === 'right' && ' ✓'}{state === 'wrong' && ' ✗'}
              </button>
            )
          })}
        </li>
      ))}
    </ol>
  )
}
