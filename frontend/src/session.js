export function shouldExpireSession(status, hasToken) {
  return status === 401 && Boolean(hasToken)
}

export function sourceElementId(messageId, label) {
  return `source-${messageId}-${label}`
}
