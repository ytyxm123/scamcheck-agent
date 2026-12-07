export function riskPresentation(level) {
  const values={high:'发现高风险信号',medium:'存在待核实的风险信号',low:'当前可见风险较低'}
  return values[level]||'信息不足，待核实'
}

export function locateEvidence(evidence,artifacts) {
  if(!evidence?.artifact_id)return null
  const artifact=artifacts.find(a=>a.artifact_id===evidence.artifact_id)
  if(!artifact)return null
  const segment=artifact.segments?.find(s=>s.segment_id===evidence.source_location?.segment_id)||null
  return {artifact,segment}
}

export function isStaleReport(report,currentRevision) {
  return !Number.isInteger(report?.revision)||report.revision!==currentRevision
}
