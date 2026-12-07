// Change this when the deployed runtime assets or their serving headers change.
// A new URL also avoids retaining a failed dynamic import in browser caches.
export const VAD_ASSET_VERSION = '20261022-mime1'

export function vadRuntimePaths(baseUrl, pageUrl) {
    const base = new URL(baseUrl.endsWith('/') ? baseUrl : `${baseUrl}/`, pageUrl)
    const assetUrl = filename => {
        const url = new URL(filename, base)
        url.searchParams.set('v', VAD_ASSET_VERSION)
        return url.href
    }
    return {
        mjs: assetUrl('ort-wasm-simd-threaded.mjs'),
        wasm: assetUrl('ort-wasm-simd-threaded.wasm'),
    }
}
