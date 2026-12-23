import { useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import type { Source } from '../api'

export function SourcePanel({ messageId, sources, getSourceId }: { messageId: number; sources: Source[]; getSourceId: (messageId: number, label: string) => string }) {
  const [expanded, setExpanded] = useState(false)
  return <section className="sources">
    <button className="sources-toggle" type="button" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
      <span>{expanded ? <ChevronDown size={14}/> : <ChevronRight size={14}/>} RETRIEVED EVIDENCE</span><em>{sources.length} source{sources.length === 1 ? '' : 's'}</em>
    </button>
    {expanded && <div className="sources-list">{sources.map(source => {
      const id = getSourceId(messageId, source.label)
      return <span id={id} key={id}><b>{source.label}</b><a href={source.kind === 'web' ? source.url : '#' + id} target={source.kind === 'web' ? '_blank' : undefined} rel={source.kind === 'web' ? 'noopener noreferrer' : undefined}>{source.document}<small>{source.kind === 'web' ? 'Web source' : source.page ? 'p. ' + source.page : 'document'}</small></a>{source.snippet ? <small className="source-excerpt">{source.snippet}</small> : null}</span>
    })}</div>}
  </section>
}
