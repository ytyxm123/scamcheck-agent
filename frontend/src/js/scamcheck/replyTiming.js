const LIMIT = 150
const terminal = new Set(['completed', 'failed', 'cancelled'])

export const clockNow = () => performance.timeOrigin + performance.now()

export function formatSeconds(milliseconds) {
  return (Math.max(0, milliseconds) / 1000).toFixed(1) + ' 秒'
}

export function restoreTimings(storage, key) {
  try {
    return Object.fromEntries(Object.entries(JSON.parse(storage.getItem(key)) || {})
      .filter(([, value]) => typeof value?.caseId === 'string' && Number.isFinite(value.startedAt)))
  } catch {
    return {}
  }
}

export function saveTimings(storage, key, timings) {
  const bounded = Object.fromEntries(Object.entries(timings)
    .sort(([, a], [, b]) => b.startedAt - a.startedAt).slice(0, LIMIT))
  try {
    storage.setItem(key, JSON.stringify(bounded))
  } catch {
    // Timing still works when storage is unavailable.
  }
  return bounded
}

export function captureFirst(timing, now) {
  if (!timing || timing.firstAt != null || timing.finishedAt != null) return timing
  return { ...timing, firstAt: Math.max(timing.startedAt, now) }
}

export function finishTiming(timing, now, status) {
  if (!timing || timing.finishedAt != null) return timing
  return { ...timing, status, finishedAt: Math.max(timing.startedAt, timing.firstAt ?? 0, now) }
}

export function timingFromJob(job, current, now) {
  const started = Date.parse(job?.created_at)
  if (!Number.isFinite(started) || !job.response_message_id) return current
  const timing = current || { caseId: job.conversation_id, startedAt: started, serverOnly: true }
  const finished = Date.parse(job.finished_at)
  if (!terminal.has(job.status) || !Number.isFinite(finished)) return timing
  const completion = timing.acceptedAt == null
    ? finished
    : Math.min(now, timing.acceptedAt + Math.max(0, finished - started))
  return finishTiming(timing, completion, job.status)
}
