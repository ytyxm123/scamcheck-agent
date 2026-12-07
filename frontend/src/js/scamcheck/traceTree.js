// Keep all rows visible, including orphan/cyclic historical spans.
export function traceTree(spans) {
  const byId = new Map(spans.filter(s => s.span_id).map(s => [s.span_id, s]))
  const visited = new Set(), result = []
  function append(span, depth, orphan = false) {
    if (visited.has(span)) return
    visited.add(span)
    result.push({...span, depth, orphan})
    for (const child of spans) if (child.parent_span_id === span.span_id && child !== span) append(child, depth + 1)
  }
  for (const span of spans) if (!span.parent_span_id || !byId.has(span.parent_span_id)) append(span, 0, !!span.parent_span_id)
  for (const span of spans) if (!visited.has(span)) append(span, 0, true)
  return result
}
