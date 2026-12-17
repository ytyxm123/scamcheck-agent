<script setup>
import {ref,computed,watch,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {useRouter,useRoute} from 'vue-router'
import {useUserStore} from '@/stores/user.js'
import {PRODUCT_NAME} from '@/js/config/branding.js'
import api from '@/js/http/api.js'
import streamApi from '@/js/http/streamApi.js'
import ChatText from '@/components/scamcheck/ChatText.vue'
import ReplyTiming from '@/components/scamcheck/ReplyTiming.vue'
import ChatAttachment from '@/components/scamcheck/ChatAttachment.vue'
import EvidencePanel from '@/components/scamcheck/EvidencePanel.vue'
import ImageEvidenceViewer from '@/components/scamcheck/ImageEvidenceViewer.vue'
import {sourceTitle} from '@/js/scamcheck/citations.js'
import {addDraftFiles,groupChats} from '@/js/scamcheck/chat.js'
import {clipboardImages,fileFingerprint} from '@/js/scamcheck/clipboard.js'
import {locateEvidence} from '@/js/scamcheck/presentation.js'
import { captureFirst, clockNow, finishTiming, restoreTimings, saveTimings, timingFromJob } from '@/js/scamcheck/replyTiming.js'
const user=useUserStore(),router=useRouter(),route=useRoute()
const cases=ref([]),current=ref(null),draft=ref(''),search=ref(''),attachments=ref([]),error=ref(''),sending=ref(false),menu=ref(false),details=ref(false),tab=ref('files')
const selected=ref(null),segment=ref(null),imagePreview=ref(null),fileInput=ref(null),textarea=ref(null),scroll=ref(null),status=ref(''),job=ref(null),dragging=ref(false)
const switching=ref(false)
const pendingTiming = ref(null)
const replyTimings = ref({})
const waitingReplyId = ref(null)
const focusedEvidence=ref('')
const latestTrace=computed(()=>current.value?.jobs.find(j=>j.trace_id)?.trace_id)
const preparing=ref(0),uploadProgress=ref(null),uploadFailed=ref(false)
const groups=computed(()=>groupChats(cases.value,search.value)),busy=computed(()=>sending.value||switching.value||preparing.value>0||!!job.value)
const progressText=computed(()=>preparing.value?'正在添加附件…':sending.value&&attachments.value.length?(uploadProgress.value===100?'图片已上传，正在保存消息…':`正在上传附件${uploadProgress.value===null?'':' '+uploadProgress.value+'%'}…`):(status.value||'已收到，正在准备…'))
const suggestions=[
  {icon:'↗', label:'分析可疑短信', prompt:'我收到一条短信，请帮我找出风险信号和核验方法。短信内容：'},
  {icon:'◷', label:'试试招聘案例', prompt:'对方说面试通过了，但要先交 3000 元培训费才能入职。这有风险吗？我该怎么核实？'},
  {icon:'▤', label:'分析合同文件', prompt:'请帮我看看这份合同的付款条款，指出需要核实的地方。', needsFile:true},
  {icon:'⌁', label:'检查可疑网址', prompt:'这个链接是什么？能从网址看出哪些线索？\n'},
]
const states={pending:'等待读取',processing:'正在读取',completed:'已读取',failed:'读取失败'}
let controller=null,ticket=0,initializedOwner=null,poll=null,activeId=null,listTicket=0
let submissionId=null
let draftGeneration=0,draftQueue=Promise.resolve()
const key=()=>`scamcheck-chat-${user.id}`
const timingKey = () => `scamcheck-reply-timings-v1-${user.id}`
const filesFor=m=>(m.artifact_ids||[]).map(id=>current.value?.artifacts.find(a=>a.artifact_id===id)).filter(Boolean)
function fail(e){error.value=e.response?.data?.detail||e.message||'操作未完成，请重试。'}
const owner=()=>user.isLogin()?user.id:null
const inScope=(id,t)=>t===ticket&&activeId===id&&current.value?.case_id===id&&owner()===initializedOwner
function rememberTiming(messageId, timing) {
  if (timing === replyTimings.value[messageId]) return
  replyTimings.value = saveTimings(localStorage, timingKey(), { ...replyTimings.value, [messageId]: timing })
}

function syncTimings(data, protectedReply = null) {
  for (const item of [...data.jobs].reverse()) {
    if (item.kind !== 'chat' || item.conversation_id !== data.case_id || !item.response_message_id) continue
    const existing = replyTimings.value[item.response_message_id]
    if (item.response_message_id === protectedReply && existing) continue
    const previous = existing?.caseId === data.case_id ? existing : null
    const timing = timingFromJob(item, previous, clockNow())
    if (timing) rememberTiming(item.response_message_id, timing)
  }
}

function timingFor(messageId) {
  const timing = replyTimings.value[messageId]
  if (timing?.caseId !== current.value?.case_id) return null
  if (timing?.finishedAt != null || messageId === waitingReplyId.value || messageId === job.value?.response_message_id) {
    return timing
  }
  return null
}

const inlineTiming = computed(() => {
  const id = job.value?.response_message_id || waitingReplyId.value
  return !!id && !!current.value?.messages.some(message => message.id === id && timingFor(id))
})
async function list(){const u=owner(),n=++listTicket;const {data}=await api.get('/api/scamcheck/cases/');if(u===owner()&&n===listTicket)cases.value=data}
function clearDraft(){draftGeneration++;preparing.value=0;uploadFailed.value=false;uploadProgress.value=null;attachments.value.forEach(a=>a.url&&URL.revokeObjectURL(a.url));attachments.value=[];draft.value=''}
function detach(){controller?.abort();controller=null;clearInterval(poll);poll=null;job.value=null;waitingReplyId.value=null;status.value=''}
function clearDetails(){imagePreview.value=null;selected.value=null;segment.value=null;focusedEvidence.value='';details.value=false;tab.value='files'}
function reset(){ticket++;activeId=null;pendingTiming.value=null;detach();clearDraft();clearDetails();current.value=null;error.value='';sending.value=false;switching.value=false}
async function bottom(){await nextTick();if(scroll.value)scroll.value.scrollTop=scroll.value.scrollHeight}
async function refresh(id,t){
 const {data}=await api.get(`/api/scamcheck/cases/${id}/`)
 if(inScope(id,t)&&data.case_id===id){
  syncTimings(data, job.value?.response_message_id || waitingReplyId.value)
  current.value=data
 }
 return data
}
async function track(j,t,id){
 if(!inScope(id,t)||j.conversation_id!==id)return
 detach();job.value=j;const c=new AbortController();controller=c;let streamed=''
 poll=setInterval(()=>{if(inScope(id,t))refresh(id,t).catch(()=>{})},3000)
 try{await streamApi(`/api/scamcheck/jobs/${j.job_id}/chat-events/`,{signal:c.signal,onmessage:(event,done)=>{
  if(done||!inScope(id,t)||event.conversation_id!==id||event.job_id!==j.job_id)return
  if(event.type==='agent_status')status.value=event.cancelling?'正在停止…':event.stage
  if(['message_delta','message_snapshot'].includes(event.type)){
   streamed=event.type==='message_snapshot'?event.content:streamed+event.delta
   const m=current.value.messages.find(m=>m.id===event.message_id)
   if(m){m.content=streamed;m.status='streaming'}
   if(streamed.trim()){
    const previous = replyTimings.value[event.message_id]
    if(previous?.caseId===id)rememberTiming(event.message_id,captureFirst(previous,clockNow()))
   }
   bottom()
  }
  if(event.type==='message_done'){
   const previous=replyTimings.value[event.message_id]
   if(previous?.caseId===id){
    const completed=previous.serverOnly
     ? timingFromJob({...j,...event},previous,clockNow())
     : finishTiming(previous,clockNow(),event.status)
    rememberTiming(event.message_id,completed)
   }
  }
  if(event.type==='error')error.value=event.detail
 }});if(inScope(id,t)){await refresh(id,t);await list();if(inScope(id,t))await bottom()}}
 catch(e){if(!c.signal.aborted&&inScope(id,t))error.value='连接中断。已保存内容仍在，重新打开聊天可继续查看。'}
 finally{
  if(inScope(id,t)&&controller===c){
   const needsSync=!replyTimings.value[j.response_message_id]?.finishedAt
   detach()
   if(needsSync)await refresh(id,t).catch(()=>{})
  }
 }
}
async function open(id,{updateRoute=true}={}){
 const t=++ticket,u=owner();activeId=id;sending.value=false;switching.value=true;pendingTiming.value=null;detach();clearDraft();clearDetails();current.value=null;menu.value=false;error.value=''
 try{const {data}=await api.get(`/api/scamcheck/cases/${id}/`)
  if(t!==ticket||u!==owner()||data.case_id!==id)return
  syncTimings(data);current.value=data;localStorage.setItem(key(),id)
  if(updateRoute)await router.replace({query:{chat:id}})
  if(!inScope(id,t))return
  const j=data.jobs.find(j=>j.kind==='chat'&&['pending','processing'].includes(j.status));if(j)track(j,t,id);await bottom()
 }catch(e){if(t===ticket&&u===owner())fail(e)}finally{if(t===ticket)switching.value=false}
}
async function create(){
 if(sending.value||switching.value)return
 const t=++ticket,u=owner();activeId=null;detach();clearDraft();clearDetails();current.value=null;switching.value=true
 try{const {data}=await api.post('/api/scamcheck/cases/',{title:'新聊天'});if(t!==ticket||u!==owner())return;await list();if(t===ticket)await open(data.case_id)}
 catch(e){if(t===ticket)fail(e)}finally{if(t===ticket)switching.value=false}
}
async function initialize(){
 const u=owner();if(!u||initializedOwner===u)return
 reset();cases.value=[];listTicket++;initializedOwner=u
 replyTimings.value=restoreTimings(localStorage,timingKey())
 try{await list();if(owner()!==u)return;const id=String(route.query.chat||localStorage.getItem(key())||'');if(cases.value.some(c=>c.id===id))await open(id)}catch(e){if(owner()===u)fail(e)}
}
function add(input,initialErrors=[]){
 if(sending.value||switching.value){error.value='请等待当前附件发送完成，再添加文件。';return Promise.resolve()}
 const files=Array.from(input),generation=draftGeneration;preparing.value++;uploadFailed.value=false
 // Serialize additions so repeated Ctrl+V preserves order, even while hashing.
 draftQueue=draftQueue.then(async()=>{
  if(generation!==draftGeneration)return
  const existing=attachments.value.map(a=>a.file),r=addDraftFiles(existing,files),errors=[...initialErrors,...r.errors]
  for(const file of r.accepted.filter(f=>!existing.includes(f))){
   const hash=await fileFingerprint(file)
   if(generation!==draftGeneration)return
   if(attachments.value.some(a=>a.hash===hash)){errors.push(`${file.name}：相同内容已添加`);continue}
   attachments.value.push({file,hash,url:file.type.startsWith('image/')?URL.createObjectURL(file):'',key:crypto.randomUUID()})
  }
  error.value=errors.join('；')
 }).catch(()=>{if(generation===draftGeneration)error.value='无法读取附件，请重新复制图片，或点击＋上传。'})
 .finally(()=>{if(generation===draftGeneration)preparing.value--})
 return draftQueue
}
function removeDraft(i){const [a]=attachments.value.splice(i,1);if(a.url)URL.revokeObjectURL(a.url)}
function paste(e){
 const {files,text,errors,hasFiles}=clipboardImages(e.clipboardData)
 // Leave the native text insertion (selection, caret and undo) intact for mixed paste.
 if(!text&&(files.length||hasFiles))e.preventDefault()
 if(files.length)add(files,errors);else if(errors.length)error.value=errors.join('；')
}
function resize(){if(textarea.value){textarea.value.style.height='auto';textarea.value.style.height=Math.min(textarea.value.scrollHeight,200)+'px'}}
async function send(){
 if(busy.value||(!draft.value.trim()&&!attachments.value.length))return
 const text=draft.value,files=attachments.value.map(a=>a.file)
 const startedAt=clockNow();pendingTiming.value={startedAt};sending.value=true;error.value='';uploadFailed.value=false;uploadProgress.value=null
 const u=owner(),start=ticket
 let t=start,id=activeId,accepted=false
 try{if(!current.value){const {data}=await api.post('/api/scamcheck/cases/',{title:'新聊天'});if(start!==ticket||u!==owner())return;current.value=data;activeId=data.case_id;id=activeId;localStorage.setItem(key(),data.case_id);await router.replace({query:{chat:data.case_id}})}
  id=current.value.case_id;t=ticket;const form=new FormData();form.append('message',text);submissionId=submissionId||crypto.randomUUID();form.append('request_id',submissionId);files.forEach(file=>form.append('attachments',file))
  const {data}=await api.post(`/api/scamcheck/cases/${id}/turns/`,form,{onUploadProgress:p=>{if(inScope(id,t)&&p.total)uploadProgress.value=Math.min(100,Math.round(p.loaded/p.total*100))}})
  accepted=true
  if(!inScope(id,t))return
  if(data.job.response_message_id){
   waitingReplyId.value=data.job.response_message_id
   const existing=replyTimings.value[waitingReplyId.value]
   rememberTiming(waitingReplyId.value, existing?.caseId===id ? existing : {
    caseId:id, startedAt, acceptedAt:clockNow(),
   })
  }
  clearDraft();resize()
  await refresh(id,t)
  if(!inScope(id,t))return
  pendingTiming.value=null;sending.value=false
  await bottom()
  await track(data.job,t,id)
 }catch(e){if(t===ticket&&u===owner()){fail(e);if(!accepted){uploadFailed.value=files.length>0;error.value=(files.length?'上传失败':'发送失败')+'，文字和附件已保留，可重试。'+error.value}}}
 finally{
  if(t===ticket&&u===owner()){
   sending.value=false;pendingTiming.value=null;waitingReplyId.value=null;uploadProgress.value=null
  }
 }
}
async function stop(){const j=job.value,id=activeId,t=ticket;if(!j||!inScope(id,t))return;try{await api.post(`/api/scamcheck/jobs/${j.job_id}/cancel/`,{});if(inScope(id,t)&&job.value?.job_id===j.job_id)status.value='正在停止…'}catch(e){if(inScope(id,t))fail(e)}}
async function rename(item){const title=prompt('聊天名称',item.title);if(!title?.trim())return;try{await api.patch(`/api/scamcheck/cases/${item.id}/`,{title});await list();if(current.value?.case_id===item.id)current.value.title=title.trim()}catch(e){fail(e)}}
async function remove(item){if(!confirm(`删除“${item.title}”及其消息和文件？此操作无法撤销。`))return;try{await api.delete(`/api/scamcheck/cases/${item.id}/`);if(activeId===item.id){reset();localStorage.removeItem(key());await router.replace({query:{}})}await list()}catch(e){fail(e)}}
function preview(artifact, sourceSegment = null, evidence = null) {
  if (!inScope(activeId, ticket) || !current.value.artifacts.some(file => file.artifact_id === artifact.artifact_id)) return
  if (artifact.artifact_type === 'image') {
    imagePreview.value = {artifact, segment: sourceSegment, evidence}
    return
  }
  clearDetails()
  selected.value = artifact
  segment.value = sourceSegment
  details.value = true
}
function source(id) {
  const evidence = current.value?.evidence.find(item => item.evidence_id === id)
  if (!evidence) return
  const found = locateEvidence(evidence, current.value.artifacts)
  if (found) {
    preview(found.artifact, found.segment, evidence)
  } else {
    details.value = true
    tab.value = 'evidence'
    focusedEvidence.value = id
  }
}
function trySuggestion(suggestion) {
  draft.value = suggestion.prompt
  if (suggestion.needsFile) fileInput.value?.click()
  else nextTick(() => textarea.value?.focus())
}
async function correct(e){const content=prompt('输入更正内容，旧线索会保留在历史中。');if(!content)return;const id=activeId,t=ticket;try{sending.value=true;const {data}=await api.post(`/api/scamcheck/cases/${id}/messages/`,{content,correction_evidence_ids:[e.evidence_id]});await streamApi(`/api/scamcheck/jobs/${data.job_id}/events/`,{});if(inScope(id,t))await refresh(id,t)}catch(e){if(inScope(id,t))fail(e)}finally{if(inScope(id,t))sending.value=false}}
async function deleteFile(a){if(!confirm('删除该文件及衍生分析？'))return;const id=activeId,t=ticket;try{await api.delete(`/api/scamcheck/cases/${id}/artifacts/${a.artifact_id}/`);if(inScope(id,t)){clearDetails();await refresh(id,t)}}catch(e){if(inScope(id,t))fail(e)}}
async function download(a){const id=activeId,t=ticket;try{const {data}=await api.get(`/api/scamcheck/cases/${id}/artifacts/${a.artifact_id}/content/`,{responseType:'blob'});if(!inScope(id,t))return;const url=URL.createObjectURL(data),link=document.createElement('a');link.href=url;link.download=a.original_filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){if(inScope(id,t))fail(e)}}
async function logout(){try{await api.post('/api/user/logout/',{});detach();user.logout();await router.push({name:'login-index'})}catch(e){fail(e)}}
watch([draft,()=>attachments.value.map(a=>a.key).join(',')],()=>{submissionId=null;nextTick(resize)})
watch(owner,u=>{if(u)initialize();else{reset();initializedOwner=null;cases.value=[];listTicket++}})
watch(()=>route.query.chat,id=>{const value=String(id||'');if(owner()&&initializedOwner===owner()&&value!==String(activeId||'')){if(value)open(value,{updateRoute:false});else reset()}})
onMounted(initialize);onBeforeUnmount(reset)
</script>

<template>
<div class="chat-shell" @dragover.prevent="dragging=true" @drop.prevent="dragging=false;add($event.dataTransfer.files)">
 <div v-if="menu" class="backdrop" @click="menu=false"></div>
 <aside class="sidebar" :class="{open:menu}">
  <div class="brand"><span class="mark">核<small>✓</small></span><strong>{{ PRODUCT_NAME }}</strong><button class="mobile icon" @click="menu=false" aria-label="关闭聊天列表">×</button></div>
  <button class="new-chat" @click="create">＋ 新建聊天 <small>↗</small></button>
  <label class="search"><span>⌕</span><input v-model="search" placeholder="搜索聊天" aria-label="搜索聊天"></label>
  <nav class="history" aria-label="聊天列表"><section v-for="group in groups" :key="group.label"><h2>{{group.label}}</h2><div v-for="item in group.items" :key="item.id" class="history-row" :class="{selected:current?.case_id===item.id}"><button @click="open(item.id)"><span>{{item.title}}</span><small>{{new Date(item.updated_at).toLocaleDateString('zh-CN',{month:'numeric',day:'numeric'})}}</small></button><details class="row-menu"><summary aria-label="聊天操作">···</summary><div><button @click="rename(item)">重命名</button><button @click="remove(item)">删除聊天</button></div></details></div></section><p v-if="!groups.length" class="muted">{{search?'没有匹配的聊天':'开始一段聊天，记录会保存在这里。'}}</p></nav>
  <div class="user"><span class="avatar">{{user.username?.slice(0,1)?.toUpperCase()||'我'}}</span><div><strong>{{user.username}}</strong><small>你的材料仅对本人可见</small></div><details class="account-menu"><summary aria-label="账户设置">⚙</summary><div><RouterLink :to="{name:'profile-index'}">用户设置</RouterLink><RouterLink :to="{name:'change-password'}">修改密码</RouterLink><button @click="logout">退出登录</button></div></details></div>
 </aside>
 <main class="chat-main">
  <header class="chat-header"><button class="mobile icon" aria-label="打开聊天列表" @click="menu=true">☰</button><div><h1>{{current?.title||PRODUCT_NAME}}</h1><small>多模态可疑信息核验助手</small></div><button class="detail-toggle" aria-label="聊天详情" :disabled="!current" @click="details=!details">☷ <span>聊天详情</span></button></header>
  <div ref="scroll" class="chat-scroll">
   <p v-if="switching" class="muted" role="status">正在打开聊天…</p>
   <div v-else-if="!current?.messages?.length" class="welcome"><div class="welcome-mark">核<small>✓</small></div><div class="eyebrow">{{ PRODUCT_NAME }}</div><h2>有什么可疑信息<br class="mobile">需要帮你核验？</h2><p>粘贴截图、上传文件，或直接描述你想核验的问题。</p><div class="suggestions"><button v-for="suggestion in suggestions" :key="suggestion.label" @click="trySuggestion(suggestion)"><span aria-hidden="true">{{suggestion.icon}}</span>{{suggestion.label}}</button></div></div>
   <div v-else class="messages"><article v-for="m in current.messages" :key="m.id" :class="['message',m.role]"><div v-if="m.role==='assistant'" class="assistant-label"><span>核</span> {{ PRODUCT_NAME }}</div><div class="message-body"><div v-if="filesFor(m).length" class="sent-files"><button v-for="a in filesFor(m)" :key="a.artifact_id" @click="preview(a)"><ChatAttachment :artifact="a" :case-id="current.case_id"/><div><strong>{{a.original_filename}}</strong><small>{{states[a.extraction_status]}}</small></div></button></div><ChatText v-if="m.role==='assistant'&&m.content" :content="m.content" :evidence="current.evidence" @source="source"/><p v-else-if="m.content" class="user-text">{{m.content}}</p><span v-if="m.role==='assistant'&&!m.content&&['pending','streaming'].includes(m.status)" class="thinking">● ● ●</span><small v-if="m.status==='stopped'" class="message-note">已停止，以上内容已保存</small><small v-if="m.status==='failed'" class="message-note">回复未完成，材料仍保留</small><small v-if="m.metadata?.degraded" class="message-note">回复服务暂不可用，本次为基础提示</small><ReplyTiming v-if="m.role==='assistant'&&timingFor(m.id)" class="assistant-timing" :timing="timingFor(m.id)" :label="m.content?'正在回复':progressText.replace(/…$/, '')"/></div><time v-if="m.role==='user'">{{new Date(m.created_at).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})}}</time></article></div>
  </div>
  <div class="composer-wrap"><div v-if="busy&&!inlineTiming" class="chat-progress"><span></span><span class="progress-label" role="status">{{progressText}}</span><ReplyTiming v-if="pendingTiming" :timing="pendingTiming"/></div><p v-if="error" role="alert" class="error">{{error}}<button aria-label="关闭提示" @click="error=''">×</button></p><form class="composer" @submit.prevent="send"><div v-if="attachments.length" class="draft-files"><div v-for="(a,i) in attachments" :key="a.key" class="draft-file"><img v-if="a.url" :src="a.url" alt="待发送图片预览"><span v-else>▤</span><div><strong :title="a.file.name">{{a.file.name}}</strong><small>{{(a.file.size/1024).toFixed(1)}} KB · {{sending?'上传中':uploadFailed?'上传失败，待重试':'待发送'}}</small></div><button type="button" aria-label="移除附件" :disabled="sending||switching" @click="removeDraft(i)">×</button></div></div><textarea ref="textarea" v-model="draft" rows="2" aria-label="聊天消息" placeholder="描述你想核验的内容，或者上传图片、文档让我帮你分析…" :disabled="sending||switching" @paste="paste" @keydown.enter.exact="!$event.isComposing&&($event.preventDefault(),send())" @keydown.ctrl.enter.prevent="send"></textarea><div class="toolbar"><input ref="fileInput" type="file" multiple hidden :disabled="sending||switching" accept=".png,.jpg,.jpeg,.webp,.pdf,.docx,.pptx,.xlsx,.txt,.md,.csv,.eml" @change="add($event.target.files);$event.target.value=''"><button class="add-file" type="button" aria-label="添加文件" :disabled="sending||switching" title="选择文件，也可拖拽或粘贴图片" @click="fileInput.click()">＋</button><small>图片、文档 · 每个不超过 20MB</small><button v-if="job" type="button" class="send stop" aria-label="停止生成" @click="stop">■</button><button v-else type="submit" class="send" aria-label="发送消息" :disabled="sending||switching||preparing>0||(!draft.trim()&&!attachments.length)">↑</button></div></form><p class="footnote">核验提供风险线索，不代表已确认事实。<span>Shift + Enter 换行</span></p></div>
 </main>
 <button v-if="details" class="drawer-backdrop" aria-label="收起聊天详情" @click="details=false"></button>
 <aside v-if="details" class="details-panel" aria-label="聊天详情">
  <header><div><strong>聊天详情</strong><small>查看本聊天的文件与来源</small></div><button class="icon" aria-label="关闭详情" @click="details=false">×</button></header>
  <div class="tabs" role="tablist" aria-label="聊天资料分类"><button v-for="[k,label,count] in [['files','文件',current?.artifacts.length||0],['evidence','证据',current?.evidence.filter(e=>e.active).length||0]]" :key="k" role="tab" :aria-selected="tab===k" :class="{active:tab===k}" @click="tab=k">{{label}}<small>{{count}}</small></button></div>
  <div class="detail-body"><template v-if="tab==='files'"><p class="muted">已发送文件 · {{current?.artifacts.length||0}} 个</p><button v-for="a in current?.artifacts||[]" :key="a.artifact_id" class="file-row" @click="preview(a)"><span>{{a.artifact_type==='image'?'▧':'▤'}}</span><div><strong :title="a.original_filename">{{sourceTitle(a)}}</strong><small>{{states[a.extraction_status]}} · {{a.segments?.length||0}} 个片段</small></div><small v-if="a.artifact_type==='image'" class="open-image">查看图片 ↗</small></button><template v-if="selected"><h3 :title="selected.original_filename">{{sourceTitle(selected)}}</h3><button v-if="selected.original_available" class="text-action" @click="download(selected)">下载原文件 ↗</button><p v-if="!selected.original_available" class="muted">原文件已过保留期限或被删除。</p><p v-if="selected.structured_content?.qr" class="muted">二维码仅提取内容，未自动打开链接。</p><article v-for="s in selected.segments" :key="s.segment_id" class="segment" :class="{highlight:segment?.segment_id===s.segment_id}" @click="segment=s"><small>{{s.page_number?'第 '+s.page_number+' 页':'段落 '+(s.paragraph_index+1)}}<template v-if="s.location?.sheet"> · {{s.location.sheet}} {{s.location.cell||s.location.cell_range}}</template><template v-if="s.location?.table_number"> · 表{{s.location.table_number}} 第{{s.location.row}}行</template></small><p>{{s.text}}</p></article><button class="text-action danger" :disabled="busy" @click="deleteFile(selected)">删除此文件及衍生分析</button></template></template>
   <EvidencePanel v-if="tab==='evidence'" :evidence="current?.evidence||[]" :artifacts="current?.artifacts||[]" :focused-id="focusedEvidence" :busy="busy" @source="source" @correct="correct"/>
  </div>
  <footer v-if="user.isStaff" class="detail-admin"><span>管理员</span><RouterLink v-if="latestTrace" :to="`/admin/traces/${latestTrace}/`">执行记录 ↗</RouterLink><RouterLink to="/admin/mcp/">MCP 管理 ↗</RouterLink></footer>
 </aside>
 <ImageEvidenceViewer v-if="imagePreview" :case-id="current.case_id" :artifact="imagePreview.artifact"
   :initial-segment="imagePreview.segment" :evidence="imagePreview.evidence" :busy="busy"
   @close="imagePreview=null" @remove="deleteFile"/>
 <div v-if="dragging" class="drop-overlay" @dragleave.prevent="dragging=false"><strong>松开以添加附件</strong><p>文件先放入输入框，点击发送后再分析。</p></div>
</div>
</template>

<style scoped>
.chat-shell{--accent:#7560a7;--ink:#302c36;--muted:#948d9c;display:flex;height:100dvh;background:#fff;color:var(--ink);font-size:14px;overflow:hidden}.sidebar{width:244px;flex-shrink:0;background:#f6f5f8;border-right:1px solid #eeecf1;display:flex;flex-direction:column;padding:25px 14px 14px}.brand{display:flex;align-items:center;gap:10px;padding:0 10px 27px;font-size:18px;letter-spacing:-.5px}.mark{position:relative;font-size:22px;font-weight:650;background:#ebe6f2;border:1px solid #e2dbea;border-radius:11px;width:33px;height:34px;text-align:center;color:var(--accent)}.mark small{position:absolute;font-size:11px;right:-3px;bottom:-3px;background:#f6f5f8;border-radius:50%}.new-chat{display:flex;align-items:center;gap:8px;background:#fff;border:1px solid #e4deec;border-radius:10px;padding:11px 13px;color:#67547f;cursor:pointer;font-weight:550}.new-chat small{margin-left:auto;color:#b2a7bf}.search{display:flex;gap:8px;padding:12px;color:#a29aa9;margin:10px 0 6px}.search input{width:100%;font-size:12px;background:transparent;border:0;outline:none}.history{flex:1;overflow:auto;min-height:0}.history h2{font-size:10px;color:#a29aa9;margin:22px 12px 9px;letter-spacing:.04em}.history-row{display:flex;align-items:center;border-radius:8px;margin:3px 0;position:relative}.history-row:hover{background:#efecf3}.history-row.selected{background:#eae5f1;color:#6c568b}.history-row>button{display:grid;text-align:left;flex:1;min-width:0;padding:10px 11px;gap:5px;cursor:pointer}.history-row>button span{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;max-width:164px;font-size:12px}.history-row small{font-size:9px;color:#a9a0b1}.row-menu summary{padding:7px;cursor:pointer;list-style:none;color:#958a9e}.row-menu>div,.account-menu>div{position:absolute;z-index:20;right:7px;top:35px;width:130px;padding:5px;background:#fff;border:1px solid #e9e5ee;border-radius:8px;box-shadow:0 8px 25px #30203c12}.row-menu button,.account-menu button,.account-menu a{display:block;width:100%;text-align:left;padding:9px;font-size:12px;border-radius:5px;cursor:pointer}.row-menu button:hover,.account-menu button:hover{background:#f4f1f8}.muted{font-size:11px;color:var(--muted);padding:10px 3px;line-height:1.9}.user{display:flex;align-items:center;gap:9px;padding:15px 7px 2px;border-top:1px solid #e9e5ee}.avatar{width:32px;height:32px;border-radius:50%;background:#e7e0ee;display:grid;place-items:center;color:#7e688e;font-size:13px}.user>div{display:grid;gap:3px;min-width:0}.user strong{font-size:11px;font-weight:550}.user small{font-size:9px;color:var(--muted)}.account-menu{position:relative;margin-left:auto}.account-menu summary{cursor:pointer;color:#958a9e;list-style:none;padding:5px}.account-menu>div{bottom:32px;top:auto}.chat-main{flex:1;min-width:0;display:flex;flex-direction:column}.chat-header{height:83px;padding:0 38px;display:flex;align-items:center;gap:14px;flex-shrink:0}.chat-header h1{font-size:14px;font-weight:550;max-width:50vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.chat-header small{font-size:10px;color:#aaa2b1;display:block;margin-top:4px}.detail-toggle{margin-left:auto;display:flex;align-items:center;gap:8px;font-size:11px;color:#94869f;border:1px solid #ece8f0;border-radius:8px;padding:8px 11px;cursor:pointer}.detail-toggle:disabled{opacity:.4}.chat-scroll{flex:1;overflow:auto;min-height:0;padding:15px 38px;scroll-behavior:smooth}.welcome{max-width:680px;margin:max(30px,calc((100dvh - 610px)/2)) auto 45px;text-align:center}.welcome-mark{position:relative;font-size:34px;font-weight:550;color:#796494;background:#f4f0f8;border:1px solid #eae3f0;border-radius:20px;width:66px;height:66px;display:grid;place-items:center;margin:0 auto 23px}.welcome-mark small{font-size:14px;position:absolute;bottom:5px;right:7px}.eyebrow{font-size:9px;letter-spacing:.21em;color:#a69ab3;margin-bottom:13px}.welcome h2{font-size:28px;font-weight:550;letter-spacing:-.8px;line-height:1.5}.welcome p{color:#a199a9;font-size:12px;line-height:1.95;margin:17px 0 29px}.suggestions{display:flex;flex-wrap:wrap;justify-content:center;gap:9px}.suggestions button{border:1px solid #e9e5ee;border-radius:9px;padding:10px 12px;background:#fff;color:#8a7b97;font-size:11px;cursor:pointer}.suggestions button:hover{background:#faf7fd;border-color:#cdbfdb}.suggestions span{margin-right:6px;color:#af9cc1}.messages{max-width:760px;margin:auto;padding:12px 0 35px}.message{margin:0 0 32px}.message.user{display:flex;flex-direction:column;align-items:flex-end;border:0;padding:0;background:transparent;gap:0}.message.user .message-body{background:#f2eff7;border-radius:17px 17px 4px 17px;padding:12px 18px;max-width:85%}.user-text{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8;font-size:14px}.message time{font-size:9px;color:#bcb3c5;margin:6px 3px}.assistant-label{display:flex;gap:8px;align-items:center;font-size:11px;font-weight:550;margin-bottom:10px;color:#84728f}.assistant-label>span{display:grid;place-items:center;width:22px;height:22px;background:#ede7f4;border-radius:7px;color:#7c6595}.message.assistant .message-body{padding-left:30px;min-height:22px}.message-note{display:block;color:#a497af;font-size:10px;margin-top:10px}.thinking{font-size:10px;color:#b2a5c1;letter-spacing:3px;animation:breathe 1.6s infinite}.composer-wrap{width:100%;max-width:836px;padding:0 38px 17px;margin:0 auto}.composer{border:1px solid #e2dce9;border-radius:18px;padding:16px 17px 10px;box-shadow:0 4px 22px #33233e04;background:#fff}.composer:focus-within{border-color:#baa8d0;box-shadow:0 0 0 2px #d5c9e312}.composer textarea{display:block;width:100%;border:0;background:transparent;resize:none;min-height:56px;max-height:200px;outline:none;font:inherit;font-size:13px;line-height:1.8;color:#544c5c}.composer textarea::placeholder{color:#b1a7bb}.toolbar{display:flex;align-items:center;gap:10px;margin-top:8px}.toolbar small{color:#b4a9bf;font-size:9px}.add-file{width:28px;height:28px;font-size:24px;font-weight:300;color:#9585a4;cursor:pointer}.send{margin-left:auto;border-radius:10px;background:#8064a6;color:#fff;width:33px;height:33px;font-size:23px;display:grid;place-items:center;cursor:pointer}.send:disabled{background:#eee9f4;color:#b5a5c5;cursor:default}.send.stop{font-size:13px;background:#8b789e}.footnote{font-size:9px;color:#b6adbf;text-align:center;margin-top:10px}.footnote span{margin-left:12px;color:#c1b8c9}.chat-progress{width:100%;height:auto;min-height:20px;aspect-ratio:auto;white-space:nowrap;flex-shrink:0;display:flex;gap:8px;align-items:center;font-size:11px;color:#9789a3;margin:8px 4px 13px}.chat-progress>span:first-child{width:5px;height:5px;border-radius:50%;background:#a28bbb;animation:breathe 1.5s infinite}.error{color:#a56868;background:#fff7f5;font-size:12px;padding:9px 12px;margin:8px 0;border-radius:8px;display:flex;justify-content:space-between}.error button{margin-left:9px;cursor:pointer}.draft-files,.sent-files{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}.draft-file,.sent-files button{display:flex;align-items:center;gap:8px;border:1px solid #e8e1ee;background:#fcfbfe;border-radius:10px;padding:7px;max-width:220px}.draft-file img{width:36px;height:36px;object-fit:cover;border-radius:5px}.draft-file>div,.sent-files button>div{display:grid;min-width:0;gap:4px;text-align:left}.draft-file strong,.sent-files strong{font-size:10px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;max-width:135px;font-weight:500}.draft-file small,.sent-files small{font-size:9px;color:#aa9cb7}.draft-file>button{cursor:pointer;color:#a595b2}.draft-file>span{font-size:24px;color:#a28ab6}.sent-files button{cursor:pointer;padding:9px 12px}.sent-files button>span{font-size:24px;color:#b19bc6}.details-panel{width:354px;flex-shrink:0;display:flex;flex-direction:column;border-left:1px solid #ece8f0;background:#fff;min-height:0}.details-panel>header{display:flex;align-items:center;justify-content:space-between;padding:25px 20px 16px;font-size:13px}.icon{font-size:22px;color:#a394ad;cursor:pointer}.tabs{display:flex;padding:0 20px;border-bottom:1px solid #eeebf2;gap:24px}.tabs button{padding:10px 0;color:#a395af;font-size:12px;border-bottom:2px solid transparent;cursor:pointer}.tabs button.active{border-color:#9b80b6;color:#79608f}.detail-body{padding:15px 20px;overflow:auto;overflow-wrap:anywhere;font-size:12px}.file-row{display:flex;gap:9px;padding:11px 9px;border:1px solid #ece5f2;border-radius:9px;width:100%;margin:8px 0;text-align:left;cursor:pointer}.file-row>span{font-size:23px;color:#aa91be}.file-row>div{display:grid;gap:5px}.file-row strong{font-size:11px;font-weight:500}.file-row small{font-size:9px;color:#ab9ab8}.detail-body h3{margin:20px 0 12px;font-size:12px;font-weight:600}.segment{padding:12px 4px;border-bottom:1px solid #eee9f3;cursor:pointer}.segment p{white-space:pre-wrap;line-height:1.9;max-height:300px;overflow:auto}.segment small{font-size:9px;color:#b39cc1}.segment.highlight{background:#f5effb;border-radius:8px;padding:12px 9px}.text-action{display:inline-block;color:#9271ad;font-size:10px;margin:7px 10px 7px 0;cursor:pointer}.danger{color:#b28585}.drop-overlay{position:absolute;inset:10px;background:#faf8feee;z-index:50;border:2px dashed #bea7d4;border-radius:20px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;color:#9b80b4}.drop-overlay p{font-size:13px}.mobile{display:none}@keyframes breathe{50%{opacity:.35}}@media(max-width:1100px){.details-panel{position:fixed;right:0;top:0;bottom:0;z-index:30;box-shadow:-20px 0 80px #33233e18}.chat-header{padding:0 24px}}@media(max-width:700px){.mobile{display:inline-block}.sidebar{position:fixed;inset:0 auto 0 0;z-index:40;transform:translateX(-100%);transition:transform .18s}.sidebar.open{transform:translateX(0)}.backdrop{position:fixed;inset:0;background:#33283b44;z-index:35}.chat-header{height:69px;padding:0 17px;gap:13px}.chat-header h1{font-size:13px}.chat-header small{font-size:8px}.detail-toggle{padding:6px 8px;font-size:12px}.detail-toggle span{display:none}.chat-scroll{padding:12px 20px}.welcome{margin:60px auto 35px}.welcome h2{font-size:24px}.suggestions{max-width:330px;margin:auto;gap:8px}.suggestions button{font-size:10px}.composer-wrap{padding:0 13px max(12px,env(safe-area-inset-bottom))}.composer{padding:12px 13px 9px;border-radius:16px}.footnote span{display:none}.toolbar small{font-size:8px}.message.assistant .message-body{padding-left:0}.message.user .message-body{max-width:92%}.details-panel{width:min(100%,380px)}.draft-file{max-width:170px}.draft-file strong{max-width:100px}}

</style>

<style scoped>
.details-panel{width:390px}.details-panel>header{padding:23px 22px 18px}.details-panel>header>div{display:grid;gap:6px}.details-panel>header small{font-size:10px;color:#a497ad;font-weight:400}.tabs{padding:0 22px;gap:28px}.tabs button{display:flex;align-items:center;gap:7px;padding:12px 0}.tabs button small{font-size:9px;padding:1px 5px;border-radius:4px;background:#f4f0f8;color:#ab98bb}.detail-body{padding:20px 22px;flex:1;min-height:0}.file-row{align-items:center;padding:13px 12px;margin:10px 0;border-radius:10px}.file-row>div{flex:1;min-width:0;gap:6px}.file-row strong{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.file-row>span{font-size:21px;background:#f5f0fa;width:34px;height:38px;display:grid;place-items:center;flex-shrink:0;border-radius:7px}.file-row small{font-size:10px}.detail-body h3{overflow-wrap:anywhere}.detail-admin{border-top:1px solid #efebf4;padding:14px 22px;display:flex;align-items:center;gap:14px;font-size:10px;color:#9783a7}.detail-admin>span{color:#afa0b9;margin-right:auto}.drawer-backdrop{display:none}.chat-prose :deep(.source-chip){white-space:nowrap}@media(max-width:1100px){.drawer-backdrop{display:block;position:fixed;inset:0;background:#30233712;z-index:29}.details-panel{box-shadow:-12px 0 45px #33233e12}}@media(max-width:700px){.details-panel{width:min(100%,390px)}}
</style>

<style scoped>
.assistant-timing { display: block; margin-top: 8px; }
</style>
<style scoped>
.file-row .open-image{flex:none;color:#625078;font-size:12px}
.suggestions button{color:#625078;font-size:12px;min-height:36px}
.welcome p{color:#6f6379;font-size:14px}
</style>
