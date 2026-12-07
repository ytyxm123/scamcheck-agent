// Clipboard files use the same binary multipart upload as selected/dropped files.
const extensions={'image/png':'png','image/jpeg':'jpg','image/webp':'webp'}
let sequence=0

export function clipboardImages(data){
  const files=[],errors=[]
  if(!data)return {files,text:'',errors:['浏览器未提供剪贴板数据，请点击＋或拖拽上传图片。'],hasFiles:false}
  const text=data.getData('text/plain')||''
  const items=Array.from(data.items||[]).filter(item=>item.kind==='file')
  // Some browsers expose only files. Do not traverse both lists and add twice.
  const raw=items.length?items.map(item=>item.getAsFile()).filter(Boolean):Array.from(data.files||[])
  const hasFiles=items.length>0||raw.length>0||Array.from(data.types||[]).includes('Files')
  const seen=new Set()
  for(const blob of raw){
    if(seen.has(blob))continue
    seen.add(blob)
    const type=blob.type.toLowerCase(),ext=extensions[type]
    if(!ext){errors.push('剪贴板图片仅支持 PNG、JPEG、WebP；其他文件请点击＋或拖拽上传。');continue}
    let stem=(blob.name||'').replace(/^.*[\\/]/,'').replace(/\.[^.]*$/,'').replace(/[\u0000-\u001f<>:"|?*]/g,'').slice(0,100)
    if(!stem||/^(image|blob|clipboard|screenshot)$/i.test(stem)){
      stem='粘贴图片-'+new Date().toISOString().replace(/[-:TZ.]/g,'')+'-'+(++sequence)
    }
    files.push(new File([blob],`${stem}.${ext}`,{type,lastModified:blob.lastModified||Date.now()}))
  }
  const imageHtml=/<img\b/i.test(data.getData('text/html')||'')
  if(!raw.length&&(hasFiles||imageHtml||(!text&&!Array.from(data.types||[]).length))){
    errors.push('浏览器未提供可读取的图片数据。请使用截图或“复制图像”，也可以点击＋或拖拽上传。')
  }
  return {files,text,errors,hasFiles}
}

export async function fileFingerprint(file){
  const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer())
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')
}
