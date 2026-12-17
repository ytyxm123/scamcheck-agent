<script setup>
import {computed} from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
import {citationReferences,groupReferences} from '@/js/scamcheck/citations.js'
const props=defineProps({content:{type:String,default:''},evidence:{type:Array,default:()=>[]}})
const emit=defineEmits(['source'])
const references=computed(()=>citationReferences(props.content,props.evidence))
const groups=computed(()=>groupReferences(references.value))
const markdown=new MarkdownIt({html:false,linkify:false,breaks:true})
// Links are rendered as plain text: untrusted payload URLs never become auto-open actions.
markdown.renderer.rules.link_open=()=>'<span class="text-link">'
markdown.renderer.rules.link_close=()=>'</span>'
markdown.renderer.rules.image=(tokens,index)=>markdown.utils.escapeHtml(tokens[index].content||'[图片]')
markdown.inline.ruler.before('text','case_evidence',(state,silent)=>{
 const match=/^\[证据:([0-9a-f-]{36})\]/i.exec(state.src.slice(state.pos))
 if(!match)return false
 if(!silent){const token=state.push('case_evidence','',0);token.meta={id:match[1].toLowerCase()}}
 state.pos+=match[0].length;return true
})
markdown.renderer.rules.case_evidence=(tokens,index)=>{
 const id=tokens[index].meta.id,e=references.value.find(e=>e.evidence_id===id)
 return e?`<button type="button" class="source-chip" data-evidence-id="${id}" aria-label="查看来源 ${e.number}" title="查看来源 ${e.number}">${e.number}</button>`:''
}
const rendered=computed(()=>DOMPurify.sanitize(markdown.render(props.content.replace(/(\[证据:([0-9a-f-]{36})\])(?:\s*\1)+/gi,'$1'))))
function click(event){const id=event.target.closest('[data-evidence-id]')?.getAttribute('data-evidence-id');if(props.evidence.some(e=>e.evidence_id===id))emit('source',id)}
</script>
<template><div class="answer-content"><div class="chat-prose" @click="click" v-html="rendered"></div><details v-if="references.length" class="answer-sources"><summary>引用来源 <span>{{references.length}}</span></summary><div v-for="group in groups" :key="group.key" class="source-group"><div class="source-name"><strong :title="group.references[0].original_filename||group.title">{{group.title}}</strong><small>{{group.location}}</small></div><div class="source-numbers"><button v-for="e in group.references" :key="e.evidence_id" type="button" :aria-label="`定位来源 ${e.number}`" @click="emit('source',e.evidence_id)">{{e.number}}</button></div></div></details></div></template>
<style scoped>
.chat-prose{line-height:1.85;overflow-wrap:anywhere;font-size:15px}.chat-prose :deep(p){margin:.45em 0}.chat-prose :deep(h1),.chat-prose :deep(h2),.chat-prose :deep(h3){font-size:1.05em;font-weight:650;margin:1em 0 .4em}.chat-prose :deep(ul),.chat-prose :deep(ol){padding-left:1.4em;list-style:revert}.chat-prose :deep(pre){background:#f5f4f7;border-radius:10px;padding:14px;overflow:auto;font-size:13px}.chat-prose :deep(table){display:block;overflow:auto;border-collapse:collapse;margin:12px 0;max-width:100%}.chat-prose :deep(td),.chat-prose :deep(th){padding:8px 12px;border:1px solid #e9e6ed;text-align:left}.chat-prose :deep(blockquote){border-left:3px solid #cdc2de;padding-left:15px;color:#746d7c}:deep(.source-chip){border:1px solid #e5deef;border-radius:7px;padding:2px 8px;color:#746096;font-size:11px;cursor:pointer;background:#faf8fd;margin:3px 0}
</style>
<style scoped>
.answer-content{min-width:0;max-width:100%}.chat-prose :deep(p){margin:.55em 0}.chat-prose :deep(li){margin:.35em 0}.chat-prose :deep(th){background:#faf9fc;font-weight:600}.chat-prose :deep(.source-chip){display:inline-flex;justify-content:center;align-items:center;vertical-align:super;min-width:16px;height:17px;line-height:1;padding:0 4px;margin:0 1px;border:0;border-radius:4px;color:#79628f;background:#f1edf6;font-size:10px;font-weight:600;cursor:pointer}.chat-prose :deep(.source-chip:hover),.source-numbers button:hover{background:#e8e0f1}.chat-prose :deep(.source-chip:focus-visible){outline:2px solid #9b80b6;outline-offset:2px}.answer-sources{margin-top:12px;color:#928599;font-size:11px}.answer-sources summary{display:inline-flex;align-items:center;gap:7px;cursor:pointer;list-style:none;padding:5px 0}.answer-sources summary::-webkit-details-marker{display:none}.answer-sources summary::before{content:'›';font-size:15px}.answer-sources[open] summary::before{transform:rotate(90deg)}.answer-sources summary span{color:#aa9eb4}.source-group{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:9px 0;border-bottom:1px solid #efecf3}.source-name{min-width:0;display:grid;gap:3px}.source-name strong{font-weight:500;font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.source-name small{font-size:10px;color:#a59aaa}.source-numbers{display:flex;flex-wrap:wrap;gap:4px;flex-shrink:0;max-width:55%}.source-numbers button{width:22px;height:22px;background:#f4f0f8;color:#806794;border-radius:5px;cursor:pointer}
</style>
<style scoped>
.chat-prose :deep(.source-chip){min-width:23px;height:23px;vertical-align:middle;margin-inline:2px;color:#594070;font-size:12px}
.answer-sources,.source-name strong{font-size:13px;color:#665377}
.answer-sources summary{min-height:32px}
.answer-sources summary span,.source-name small{color:#72617d}
.source-numbers button{width:30px;height:30px;color:#594070}
</style>
