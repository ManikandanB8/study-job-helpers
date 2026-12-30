export type Step = { tool: string; args: Record<string, unknown>; result: string; ok: boolean }

/** What the agent did before it answered. */
export default function Steps({ steps }: { steps: Step[] }) {
  if (steps.length === 0) return null
  return (
    <details className="steps">
      <summary>{steps.length} tool {steps.length === 1 ? 'call' : 'calls'}</summary>
      <ol>
        {steps.map((s, i) => (
          <li key={i}>
            <code>{s.tool}({JSON.stringify(s.args)})</code>
            <div className={s.ok ? 'muted' : 'error'}>{s.result}</div>
          </li>
        ))}
      </ol>
    </details>
  )
}
