import test from 'node:test'
import assert from 'node:assert/strict'
import {clipboardImages,fileFingerprint} from '../src/js/scamcheck/clipboard.js'
import {addDraftFiles} from '../src/js/scamcheck/chat.js'

const image=(type='image/png',name='image.png',data='image bytes')=>new File([data],name,{type,lastModified:10})
function clipboard(files=[],text='',html=''){
  return {items:files.map(f=>({kind:'file',type:f?.type,getAsFile:()=>f})),files,
    types:files.length?['Files',...(text?['text/plain']:[])]:text?['text/plain']:[],
    getData:type=>type==='text/plain'?text:type==='text/html'?html:''}
}
for(const [mime,ext] of [['image/png','png'],['image/jpeg','jpg'],['image/webp','webp']]){
  test(`clipboard ${mime} is a binary File with a matching extension`,()=>{
    const result=clipboardImages(clipboard([image(mime,'image.wrong')]))
    assert.equal(result.files.length,1)
    assert.equal(result.files[0].type,mime)
    assert.ok(result.files[0].name.endsWith('.'+ext))
    assert.equal(result.files[0].size,11)
    assert.deepEqual(result.errors,[])
  })
}
test('mixed paste returns the untouched text and images separately',()=>{
  const result=clipboardImages(clipboard([image()],'选区中插入的文字\n第二行'))
  assert.equal(result.text,'选区中插入的文字\n第二行');assert.equal(result.files.length,1)
})
test('plain text produces no empty attachment or error',()=>{
  const result=clipboardImages(clipboard([],'普通文字'))
  assert.deepEqual(result.files,[]);assert.deepEqual(result.errors,[])
})
test('same clipboard item and items/files overlap are not added twice',()=>{
  const file=image();assert.equal(clipboardImages(clipboard([file,file])).files.length,1)
  assert.equal(clipboardImages(clipboard([file])).files.length,1)
})
test('files-only browser payload is supported',()=>{
  const result=clipboardImages({...clipboard([image()]),items:[]})
  assert.equal(result.files.length,1)
})
test('non-image binary clipboard data creates no attachment',()=>{
  const result=clipboardImages(clipboard([new File(['pdf'],'a.pdf',{type:'application/pdf'})]))
  assert.equal(result.files.length,0);assert.match(result.errors[0],/点击＋/)
})
test('inaccessible file data has explicit manual-upload guidance',()=>{
  const result=clipboardImages({...clipboard([null]),files:[]})
  assert.equal(result.files.length,0);assert.match(result.errors[0],/未提供可读取/)
})
test('HTML image URL without bytes is not fetched or made into a fake attachment',()=>{
  const result=clipboardImages(clipboard([],'','<img src="https://example.invalid/image.png">'))
  assert.equal(result.files.length,0);assert.equal(result.errors.length,1)
})
test('multiple images preserve order and pasted image names cannot become paths',()=>{
  const result=clipboardImages(clipboard([image('image/png','../first.png'),image('image/jpeg','second.jpeg')]))
  assert.deepEqual(result.files.map(f=>f.name),['first.png','second.jpg'])
})
test('clipboard images still obey the existing 20MB attachment limit',()=>{
  const large=new File([new Uint8Array(20*1024*1024+1)],'large.png',{type:'image/png'})
  const result=addDraftFiles([],clipboardImages(clipboard([large])).files)
  assert.equal(result.accepted.length,0);assert.match(result.errors[0],/20MB/)
})
test('content hashes detect duplicates with different clipboard names/timestamps',async()=>{
  assert.equal(await fileFingerprint(image('image/png','a.png','same bytes')),await fileFingerprint(image('image/png','b.png','same bytes')))
  assert.notEqual(await fileFingerprint(image('image/png','a.png','other')),await fileFingerprint(image('image/png','a.png','same bytes')))
})
