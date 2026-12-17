<script setup>
import {computed,ref,watch,nextTick} from 'vue'
import {evidenceGroups,sourceLocation} from '@/js/scamcheck/citations.js'
const props=defineProps({evidence:{type:Array,default:()=>[]},artifacts:{type:Array,default:()=>[]},focusedId:{type:String,default:''},busy:Boolean})
const emit=defineEmits(['source','correct'])
const query=ref(''),history=ref(false),expanded=ref('')
const groups=computed(()=>evidenceGroups(props.evidence,props.artifacts,{query:query.value,includeHistory:history.value}))
const count=computed(()=>groups.value.reduce((n,g)=>n+g.items.length,0))
const imageIds=computed(()=>new Set(props.artifacts.filter(a=>a.artifact_type==='image').map(a=>a.artifact_id)))
watch(()=>props.focusedId,async id=>{if(!id)return;expanded.value=id;query.value='';const e=props.evidence.find(e=>e.evidence_id===id);if(e&&!e.active)history.value=true;await nextTick();document.getElementById(`evidence-${id}`)?.scrollIntoView({block:'nearest'})},{immediate:true})
</script>
<template>
 <section class="evidence-browser" aria-label="证据列表">
  <p class="evidence-hint">按来源整理材料线索。提取到的内容仍需核实。</p>
  <label class="evidence-search"><span>⌕</span><input v-model="query" aria-label="搜索证据" placeholder="搜索内容或文件名"></label>
  <div class="evidence-options"><span>{{count}} 条线索</span><label><input v-model="history" type="checkbox">包含更正历史</label></div>
  <p v-if="!groups.length" class="evidence-empty">{{query?'没有匹配的线索':'还没有可展示的证据，上传材料后会在这里整理。'}}</p>
  <details v-for="group in groups" :key="group.key" class="evidence-group" :open="group.isFile||!!query||group.items.some(e=>e.evidence_id===focusedId)">
   <summary><span>{{group.isFile?'▤':'◌'}}</span><strong :title="group.originalName||group.title">{{group.title}}</strong><small>{{group.items.length}}</small></summary>
   <article v-for="e in group.items" :id="`evidence-${e.evidence_id}`" :key="e.evidence_id" class="evidence-item" :class="{focused:e.evidence_id===focusedId,historical:!e.active}">
    <button class="evidence-excerpt" :aria-expanded="expanded===e.evidence_id" @click="expanded=expanded===e.evidence_id?'':e.evidence_id">
     <span class="evidence-meta"><span>{{sourceLocation(e)}}</span><small>{{e.active?'待核实':'已更正'}}</small></span>
     <span class="evidence-content" :class="{expanded:expanded===e.evidence_id}">{{e.content}}</span>
    </button>
    <div class="evidence-actions"><button @click="emit('source',e.evidence_id)">{{imageIds.has(e.artifact_id)?'查看原图':e.artifact_id?'定位原文':'查看线索'}} ↗</button><button v-if="e.active" :disabled="busy" @click="emit('correct',e)">更正</button></div>
   </article>
  </details>
 </section>
</template>
<style scoped>
.evidence-hint{font-size:11px;line-height:1.7;color:#94899e;margin:0 0 15px}.evidence-search{display:flex;align-items:center;gap:8px;border:1px solid #e9e3ef;border-radius:8px;padding:8px 10px;color:#a495b0}.evidence-search input{outline:none;border:0;background:transparent;width:100%;font-size:12px;min-width:0}.evidence-options{display:flex;justify-content:space-between;align-items:center;color:#a194ab;font-size:10px;margin:12px 0 18px}.evidence-options label{display:flex;align-items:center;gap:5px}.evidence-options input{accent-color:#8e71a8}.evidence-empty{padding:25px 10px;color:#a194ab;font-size:12px;line-height:1.8;text-align:center}.evidence-group{margin:0 0 18px}.evidence-group>summary{display:flex;align-items:center;gap:8px;cursor:pointer;list-style:none;margin-bottom:8px;padding:6px 0}.evidence-group>summary::-webkit-details-marker{display:none}.evidence-group>summary::after{content:'›';color:#b3a6be;transform:rotate(90deg)}.evidence-group:not([open])>summary::after{transform:none}.evidence-group>summary>span{color:#9b80b6;font-size:17px}.evidence-group>summary strong{font-size:12px;font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.evidence-group>summary small{margin-left:auto;flex-shrink:0;color:#a395ad;font-size:10px}.evidence-item{border:1px solid #ebe6f0;border-radius:10px;margin-bottom:8px;background:#fff;overflow:hidden}.evidence-item.focused{border-color:#bca7d0;background:#faf7fd}.evidence-item.historical{opacity:.65}.evidence-excerpt{display:block;width:100%;padding:12px 12px 8px;text-align:left;cursor:pointer}.evidence-meta{display:flex;align-items:center;justify-content:space-between;color:#a193ac;font-size:10px;gap:8px;margin-bottom:8px}.evidence-meta small{font-size:9px;background:#f5f1f9;border-radius:4px;padding:2px 5px}.evidence-content{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;white-space:pre-wrap;overflow-wrap:anywhere;color:#514659;font-size:12px;line-height:1.8}.evidence-content.expanded{display:block;-webkit-line-clamp:unset}.evidence-actions{display:flex;justify-content:space-between;gap:12px;padding:0 12px 10px}.evidence-actions button{color:#957ca9;font-size:10px;cursor:pointer;padding:3px 0}.evidence-actions button:disabled{opacity:.4;cursor:default}
</style>
<style scoped>
.evidence-content{font-size:14px;color:#3d3047;line-height:1.65}
.evidence-hint,.evidence-options,.evidence-meta{color:#695b75;font-size:12px}
.evidence-actions button{min-height:34px;padding:3px 8px;border-radius:6px;color:#625078;font-size:13px}
.evidence-actions button:first-child{background:#f2ecf7}
.evidence-actions button:hover:not(:disabled){background:#eae0f1}
</style>
