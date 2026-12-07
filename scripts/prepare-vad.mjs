import {copyFileSync, mkdirSync, readdirSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {join} from 'node:path'

const root = fileURLToPath(new URL('../frontend/', import.meta.url))
const target = join(root, 'public/vad')
mkdirSync(target, {recursive: true})
for (const [directory, matches] of [
    ['@ricky0123/vad-web/dist', name => name.endsWith('.onnx') || name === 'vad.worklet.bundle.min.js'],
    ['onnxruntime-web/dist', name => name.endsWith('.wasm') || name.endsWith('.mjs')],
]) {
    const source = join(root, 'node_modules', directory)
    const files = readdirSync(source).filter(matches)
    if (!files.length) throw new Error(`Missing VAD assets: ${directory}`)
    for (const name of files) copyFileSync(join(source, name), join(target, name))
}
console.log('Local VAD runtime assets prepared.')
