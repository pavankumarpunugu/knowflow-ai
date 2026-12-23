export function shouldExpireSession(status, hasToken) {
  return status === 401 && Boolean(hasToken)
}

export function sourceElementId(messageId, label) {
  return `source-${messageId}-${label}`
}


export function sourceNavigationTarget(href) {
  if (typeof href !== 'string') return null
  const match = href.match(/^#(source-\d+-(?:S|W)\d+)$/)
  return match ? match[1] : null
}

export function stoppedAnswer(content) {
  return {
    content: content || 'Generation stopped before any text was received.',
    stopped: true,
  }
}
