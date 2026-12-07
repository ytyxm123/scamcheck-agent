export const allowedExtensions = ['png','jpg','jpeg','webp','pdf','docx','pptx','xlsx','txt','md','csv','eml']
export function addDraftFiles(existing, files) {
  const accepted=[...existing], errors=[]
  for(const file of files){
    const extension=file.name.split('.').at(-1)?.toLowerCase()
    if(!allowedExtensions.includes(extension)){errors.push(`${file.name}：不支持此文件格式`);continue}
    if(!file.size || file.size>20*1024*1024){errors.push(`${file.name}：文件为空或超过20MB`);continue}
    if(accepted.some(f=>f.name===file.name&&f.size===file.size&&f.lastModified===file.lastModified)){errors.push(`${file.name}：已添加`);continue}
    if(accepted.length>=20){errors.push('每轮最多20个附件');break}
    accepted.push(file)
  }
  return {accepted, errors}
}
export function groupChats(items, search='', now=new Date()){
  const day=new Date(now.getFullYear(),now.getMonth(),now.getDate()).getTime()
  const groups=[{label:'今天',items:[]},{label:'最近 7 天',items:[]},{label:'更早',items:[]}]
  for(const item of items.filter(c=>c.title.toLowerCase().includes(search.toLowerCase()))){
    const time=new Date(item.updated_at).getTime()
    groups[time>=day?0:time>=day-7*86400000?1:2].items.push(item)
  }
  return groups.filter(g=>g.items.length)
}
export function evidenceParts(text, validIds){
  const parts=[];let start=0;const expression=/\[证据:([0-9a-f-]{36})\]/gi;let match
  while((match=expression.exec(text))){
    if(match.index>start)parts.push({text:text.slice(start,match.index)})
    if(validIds.has(match[1]))parts.push({evidenceId:match[1]})
    start=expression.lastIndex
  }
  if(start<text.length)parts.push({text:text.slice(start)})
  return parts
}
