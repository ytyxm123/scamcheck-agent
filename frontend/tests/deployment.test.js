import {test} from 'node:test'
import assert from 'node:assert/strict'
import {createPinia, setActivePinia} from 'pinia'
import {useUserStore} from '../src/stores/user.js'
import {vadRuntimePaths, VAD_ASSET_VERSION} from '../src/js/config/vadAssets.js'

test('a token alone must not render profile links', () => {
    setActivePinia(createPinia())
    const user = useUserStore()
    assert.equal(user.isLogin(), false)
    user.setAccessToken('test-token')
    assert.equal(user.isLogin(), false)
    user.setUserInfo({user_id: 7, username: 'test', is_staff: false})
    assert.equal(user.isLogin(), true)
    assert.equal(user.id, 7)
    user.logout()
    assert.equal(user.isLogin(), false)
    assert.equal(user.id, 0)
})

test('invalid profile IDs do not count as authenticated UI state', () => {
    for (const id of [undefined, null, 0, -1]) {
        setActivePinia(createPinia())
        const user = useUserStore()
        user.setAccessToken('test-token')
        user.setUserInfo({user_id: id})
        assert.equal(user.isLogin(), false)
    }
})

test('production VAD overrides both runtime URLs with cache versions', () => {
    const paths = vadRuntimePaths('/vad/', 'https://example.com/friend/')
    assert.equal(paths.mjs, `https://example.com/vad/ort-wasm-simd-threaded.mjs?v=${VAD_ASSET_VERSION}`)
    assert.equal(paths.wasm, `https://example.com/vad/ort-wasm-simd-threaded.wasm?v=${VAD_ASSET_VERSION}`)
})

test('development VAD URLs keep the configured development host', () => {
    const paths = vadRuntimePaths('http://127.0.0.1:5173/vad', 'http://localhost:5173/')
    assert.equal(new URL(paths.mjs).origin, 'http://127.0.0.1:5173')
    assert.equal(new URL(paths.mjs).pathname, '/vad/ort-wasm-simd-threaded.mjs')
})
