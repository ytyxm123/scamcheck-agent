<script setup>
import {computed} from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
const props=defineProps({content:{type:String,default:''},evidence:{type:Array,default:()=>[]}})
const emit=defineEmits(['source'])
const markdown=new MarkdownIt({html:false,linkify:false,breaks:true})
// Links are rendered as plain text: untrusted payload URLs never become auto-open actions.
markdown.renderer.rules.link_open=()=>'<span class="text-link">'
markdown.renderer.rules.link_close=()=>'</span>'
markdown.renderer.rules.image=(tokens,index)=>markdown.utils.escapeHtml(tokens[index].content||'[图片]')
function label(e){const loc=e.source_location||{};return '来源：'+(e.original_filename||'聊天线索')+(loc.page_number?' · 第'+loc.page_number+'页':loc.paragraph_index!=null?' · 第'+(loc.paragraph_index+1)+'段':'')}
const rendered=computed(()=>{
 const safe=DOMPurify.sanitize(markdown.render(props.content))
 return DOMPurify.sanitize(safe.replace(/\[证据:([0-9a-f-]{36})\]/gi,(_,id)=>{
  const e=props.evidence.find(e=>e.evidence_id===id);if(!e)return ''
  const text=label(e).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  return `<button type="button" class="source-chip" data-evidence-id="${id}">${text} ↗</button>`
 }))
})
function click(event){const id=event.target.closest('[data-evidence-id]')?.getAttribute('data-evidence-id');if(props.evidence.some(e=>e.evidence_id===id))emit('source',id)}
</script>
<template><div class="chat-prose" @click="click" v-html="rendered"></div></template>
<style scoped>
.chat-prose{line-height:1.85;overflow-wrap:anywhere;font-size:15px}.chat-prose :deep(p){margin:.45em 0}.chat-prose :deep(h1),.chat-prose :deep(h2),.chat-prose :deep(h3){font-size:1.05em;font-weight:650;margin:1em 0 .4em}.chat-prose :deep(ul),.chat-prose :deep(ol){padding-left:1.4em;list-style:revert}.chat-prose :deep(pre){background:#f5f4f7;border-radius:10px;padding:14px;overflow:auto;font-size:13px}.chat-prose :deep(table){display:block;overflow:auto;border-collapse:collapse;margin:12px 0;max-width:100%}.chat-prose :deep(td),.chat-prose :deep(th){padding:8px 12px;border:1px solid #e9e6ed;text-align:left}.chat-prose :deep(blockquote){border-left:3px solid #cdc2de;padding-left:15px;color:#746d7c}:deep(.source-chip){border:1px solid #e5deef;border-radius:7px;padding:2px 8px;color:#746096;font-size:11px;cursor:pointer;background:#faf8fd;margin:3px 0}
</style>
