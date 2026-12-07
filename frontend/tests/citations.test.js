import test from 'node:test'
import assert from 'node:assert/strict'
import {citationReferences,groupReferences,evidenceGroups,sourceTitle} from '../src/js/scamcheck/citations.js'
const a='11111111-1111-1111-1111-111111111111',b='22222222-2222-2222-2222-222222222222'
const evidence=[{evidence_id:a,artifact_id:'file',original_filename:'粘贴图片-20261207.png',source_location:{page_number:1},content:'邀请函',active:true},{evidence_id:b,artifact_id:'file',original_filename:'粘贴图片-20261207.png',source_location:{page_number:1},content:'培训费3000元',active:true}]
test('number citations once without losing exact segment targets',()=>{
 const refs=citationReferences(`材料[证据:${a}][证据:${a}]收费[证据:${b}]`,evidence)
 assert.deepEqual(refs.map(e=>[e.number,e.evidence_id]),[[1,a],[2,b]])
 const groups=groupReferences(refs);assert.equal(groups.length,1);assert.equal(groups[0].references.length,2)
})
test('ignore invalid IDs and literal code citation examples',()=>{
 assert.deepEqual(citationReferences(`[证据:${a}]`,[]),[])
 assert.deepEqual(citationReferences('`[证据:'+a+']`\n```\n[证据:'+b+']\n```',evidence),[])
})
test('short screenshot name keeps original reference metadata',()=>{
 assert.equal(sourceTitle(evidence[0]),'截图材料');assert.equal(evidence[0].original_filename,'粘贴图片-20261207.png')
 assert.equal(sourceTitle({original_filename:'合同.pdf'}),'合同.pdf')
})
test('file evidence is grouped before chat and searched by content',()=>{
 const all=[{evidence_id:'chat',content:'你好',active:true},...evidence]
 const groups=evidenceGroups(all,[{artifact_id:'file',original_filename:'粘贴图片-20261207.png'}])
 assert.equal(groups[0].key,'file');assert.equal(groups[0].items.length,2);assert.equal(groups[1].key,'chat')
 const found=evidenceGroups(all,[],{query:'3000'});assert.equal(found.length,1);assert.equal(found[0].items[0].evidence_id,b)
})
test('corrected history stays available without mixing into active evidence',()=>{
 const all=[...evidence,{evidence_id:'old',content:'旧金额',active:false}]
 assert.equal(evidenceGroups(all,[]).flatMap(g=>g.items).length,2)
 assert.equal(evidenceGroups(all,[],{includeHistory:true}).flatMap(g=>g.items).length,3)
})
