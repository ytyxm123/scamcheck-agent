import test from 'node:test'
import assert from 'node:assert/strict'
import {riskPresentation,locateEvidence,isStaleReport} from '../src/js/scamcheck/presentation.js'
import {traceTree} from '../src/js/scamcheck/traceTree.js'
import {addDraftFiles,groupChats,evidenceParts} from '../src/js/scamcheck/chat.js'

test('unknown and unsupported risk values cannot become safe',()=>{
  for(const value of [undefined,null,'unknown','invalid','safe'])assert.equal(riskPresentation(value),'信息不足，待核实')
})
test('low is bounded observation, not a safety certification',()=>{
  assert.equal(riskPresentation('low'),'当前可见风险较低')
  assert.ok(!riskPresentation('low').includes('安全'))
})
test('citation resolves its own artifact and exact segment',()=>{
  const artifacts=[{artifact_id:'a',segments:[{segment_id:'s',page_number:3}]}]
  assert.equal(locateEvidence({artifact_id:'a',source_location:{segment_id:'s'}},artifacts).segment.page_number,3)
})
test('missing or foreign artifact is not replaced with another source',()=>{
  assert.equal(locateEvidence({artifact_id:'foreign'},[{artifact_id:'a',segments:[]}]),null)
  assert.equal(locateEvidence({},[]),null)
})
test('unresolved segment remains null rather than invented page',()=>{
  assert.equal(locateEvidence({artifact_id:'a',source_location:{segment_id:'missing'}},[{artifact_id:'a',segments:[]}]).segment,null)
})
test('report version changes remain visibly stale',()=>{
  assert.equal(isStaleReport({revision:1},2),true)
  assert.equal(isStaleReport({revision:2},2),false)
  assert.equal(isStaleReport({},2),true)
})

test('trace tree renders parents before children with actual depth',()=>{
  const rows=traceTree([{span_id:'child',parent_span_id:'root'},{span_id:'root',parent_span_id:null}])
  assert.deepEqual(rows.map(s=>[s.span_id,s.depth]),[['root',0],['child',1]])
})

test('orphan and cyclic trace records remain visible without infinite traversal',()=>{
  const rows=traceTree([{span_id:'orphan',parent_span_id:'missing'},{span_id:'a',parent_span_id:'b'},{span_id:'b',parent_span_id:'a'}])
  assert.equal(rows.length,3)
  assert.equal(rows[0].orphan,true)
})

test('attachment draft validates type, size, duplicate and count without uploading',()=>{
 const a={name:'a.png',size:100,lastModified:1}
 const result=addDraftFiles([a],[a,{name:'bad.exe',size:10},{name:'big.pdf',size:21*1024*1024}])
 assert.equal(result.accepted.length,1);assert.equal(result.errors.length,3)
 assert.equal(addDraftFiles(Array.from({length:20},(_,i)=>({name:i+'.txt',size:1,lastModified:i})),[{name:'new.txt',size:1}]).accepted.length,20)
})
test('history groups dates and applies case-insensitive search',()=>{
 const now=new Date('2026-12-06T12:00:00');const rows=[{title:'A',updated_at:'2026-12-06T09:00:00'},{title:'B',updated_at:'2026-12-03T09:00:00'},{title:'C',updated_at:'2026-01-01'}]
 assert.equal(groupChats(rows,'',now).length,3);assert.equal(groupChats(rows,'a',now)[0].items[0].title,'A')
})
test('citation chips are generated only for existing evidence',()=>{
 const id='11111111-1111-1111-1111-111111111111';const parts=evidenceParts(`原文[证据:${id}]`,new Set([id]));assert.equal(parts[1].evidenceId,id)
 assert.deepEqual(evidenceParts(`[证据:${id}]`,new Set()),[])
})
