export function sourceTitle(e) {
  if(e.original_filename)return /^(粘贴图片|screenshot|clipboard)[-_]/i.test(e.original_filename)?'截图材料':e.original_filename
  return e.source_location?.tool||e.source_url?'核验记录':'聊天线索'
}
export function sourceLocation(e) {
  const loc=e.source_location||{}
  if(loc.page_number)return `第 ${loc.page_number} 页`
  if(loc.paragraph_index!=null)return `第 ${loc.paragraph_index+1} 段`
  if(loc.sheet)return `${loc.sheet} ${loc.cell||loc.cell_range||''}`.trim()
  return e.artifact_id?'原始材料':'本次聊天'
}
export function citationReferences(content,evidence) {
  const valid=new Map(evidence.map(e=>[e.evidence_id,e])),seen=new Set(),references=[]
  const prose=content.replace(/```[\s\S]*?(?:```|$)|`[^`\n]*`/g,'')
  for(const match of prose.matchAll(/\[证据:([0-9a-f-]{36})\]/gi)) {
    const id=match[1].toLowerCase(),e=valid.get(id)
    if(e&&!seen.has(id)){seen.add(id);references.push({...e,number:references.length+1})}
  }
  return references
}
export function groupReferences(references) {
  const groups=new Map()
  for(const e of references){
    const key=`${e.artifact_id||e.source_location?.tool||'chat'}:${sourceLocation(e)}`
    if(!groups.has(key))groups.set(key,{key,title:sourceTitle(e),location:sourceLocation(e),references:[]})
    groups.get(key).references.push(e)
  }
  return [...groups.values()]
}
export function evidenceGroups(evidence,artifacts,{query='',includeHistory=false}={}) {
  const groups=new Map(),needle=query.trim().toLowerCase()
  for(const e of evidence){
    if(!e.active&&!includeHistory)continue
    const a=artifacts.find(a=>a.artifact_id===e.artifact_id),name=a?.original_filename||sourceTitle(e)
    if(needle&&!`${name} ${e.content}`.toLowerCase().includes(needle))continue
    const key=e.artifact_id||(e.source_location?.tool||e.source_url?'records':'chat')
    if(!groups.has(key))groups.set(key,{key,title:a?sourceTitle({...e,original_filename:a.original_filename}):name,originalName:a?.original_filename||'',isFile:!!a,items:[]})
    groups.get(key).items.push(e)
  }
  return [...groups.values()].sort((a,b)=>Number(b.isFile)-Number(a.isFile))
}
