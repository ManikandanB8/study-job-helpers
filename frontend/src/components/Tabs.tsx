import { useState, type ReactNode } from 'react'

/** Every tab stays mounted, so switching never loses a chat. */
export default function Tabs({ tabs }: { tabs: { name: string; content: ReactNode }[] }) {
  const [active, setActive] = useState(0)
  return (
    <>
      <div className="tabs">
        {tabs.map((t, i) => (
          <button key={t.name} aria-pressed={i === active} onClick={() => setActive(i)}>{t.name}</button>
        ))}
      </div>
      {tabs.map((t, i) => <section key={t.name} hidden={i !== active}>{t.content}</section>)}
    </>
  )
}
