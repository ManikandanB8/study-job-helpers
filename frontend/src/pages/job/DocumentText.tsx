import { useState } from 'react'

type Props = { kind: 'resume' | 'cover_letter'; content: string; label?: string }

export default function DocumentText({ kind, content, label }: Props) {
  const [copied, setCopied] = useState('')
  return (
    <details>
      <summary>{kind === 'resume' ? 'Tailored resume' : 'Cover letter'}{label && ` for ${label}`}</summary>
      <button onClick={() => navigator.clipboard.writeText(content).then(() => setCopied('Copied'), () => setCopied('Could not copy'))}>
        {copied || 'Copy text'}
      </button>
      <p className="pre">{content}</p>
    </details>
  )
}
