import type { ReactNode } from 'react'

export function MessageFrame({ role, children }: { role: 'user' | 'assistant'; children: ReactNode }) {
  return <article className={`message ${role} message-frame`}>{children}</article>
}
