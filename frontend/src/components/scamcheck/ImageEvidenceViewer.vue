<script setup>
import {computed, nextTick, onBeforeUnmount, onMounted, ref, useId} from 'vue'
import api from '@/js/http/api.js'
import {sourceTitle} from '@/js/scamcheck/citations.js'

const props = defineProps({
  artifact: {type: Object, required: true},
  initialSegment: {type: Object, default: null},
  evidence: {type: Object, default: null},
  caseId: {type: String, required: true},
  busy: Boolean,
})
const emit = defineEmits(['close', 'remove'])
const titleId = useId()
const dialog = ref(null)
const viewport = ref(null)
const imageUrl = ref('')
const imageFailed = ref(false)
const loading = ref(false)
const size = ref(null)
const scale = ref(1)
const fitted = ref(true)
const selected = ref(props.initialSegment)
const request = new AbortController()
let observer

const cited = computed(() => !!props.evidence && selected.value === props.initialSegment)
const excerpt = computed(() => cited.value ? props.evidence.content : selected.value?.text)
const polygon = computed(() => {
  const points = selected.value?.bounding_box
  if (!size.value || !Array.isArray(points) || points.length < 3 ||
      !points.every(point => Array.isArray(point) && point.length === 2 && point.every(Number.isFinite))) return null
  const {width, height} = size.value
  const xs = points.map(point => point[0])
  const ys = points.map(point => point[1])
  const left = Math.max(0, Math.min(...xs))
  const right = Math.min(width, Math.max(...xs))
  const top = Math.max(0, Math.min(...ys))
  const bottom = Math.min(height, Math.max(...ys))
  if (right <= left || bottom <= top) return null
  return {
    points: points.map(point => point.join(',')).join(' '),
    x: (left + right) / 2,
    y: (top + bottom) / 2,
    width: right - left,
    height: bottom - top,
  }
})

function fit() {
  const area = viewport.value
  if (!area || !size.value) return
  fitted.value = true
  scale.value = Math.min(1, (area.clientWidth - 32) / size.value.width, (area.clientHeight - 32) / size.value.height)
  area.scrollTo(0, 0)
}

async function zoom(value, center = null) {
  const area = viewport.value
  const image = area?.querySelector('img')
  const nextScale = Math.min(4, Math.max(0.01, value))
  if (!area || !image || !size.value) return
  const box = image.getBoundingClientRect()
  const frame = area.getBoundingClientRect()
  const point = center || {
    x: (frame.left + area.clientWidth / 2 - box.left) / scale.value,
    y: (frame.top + area.clientHeight / 2 - box.top) / scale.value,
  }
  fitted.value = false
  scale.value = nextScale
  await nextTick()
  const after = image.getBoundingClientRect()
  area.scrollBy(after.left + point.x * nextScale - frame.left - area.clientWidth / 2,
    after.top + point.y * nextScale - frame.top - area.clientHeight / 2)
}

function locate() {
  const mark = polygon.value
  const area = viewport.value
  if (!mark || !area) return
  const visibleScale = Math.min((area.clientWidth - 24) / mark.width, (area.clientHeight - 24) / mark.height)
  zoom(Math.min(Math.max(scale.value, 1), visibleScale), mark)
}

function selectLine(line) {
  selected.value = line
  locate()
}

function onImageLoad(event) {
  size.value = {width: event.target.naturalWidth, height: event.target.naturalHeight}
  fit()
  locate()
}

async function load() {
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
  imageUrl.value = ''
  size.value = null
  loading.value = true
  imageFailed.value = false
  try {
    const {data} = await api.get(
      `/api/scamcheck/cases/${props.caseId}/artifacts/${props.artifact.artifact_id}/content/`,
      {responseType: 'blob', signal: request.signal},
    )
    if (!request.signal.aborted) imageUrl.value = URL.createObjectURL(data)
  } catch {
    if (!request.signal.aborted) imageFailed.value = true
  } finally {
    loading.value = false
  }
}

function close() {
  dialog.value?.close()
}

onMounted(() => {
  dialog.value.showModal()
  observer = new ResizeObserver(() => {
    if (fitted.value) fit()
  })
  observer.observe(viewport.value)
  if (props.artifact.original_available) load()
})
onBeforeUnmount(() => {
  request.abort()
  observer?.disconnect()
  close()
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
})
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" class="image-evidence" :aria-labelledby="titleId" @close="emit('close')">
      <header class="viewer-heading">
        <div>
          <h2 :id="titleId">{{ evidence ? '图片证据' : '图片原件' }}</h2>
          <p :title="artifact.original_filename">{{ sourceTitle(artifact) }}</p>
        </div>
        <button type="button" class="close-viewer" aria-label="关闭图片预览" autofocus @click="close">×</button>
      </header>
      <div v-if="size && !imageFailed" class="image-tools" role="group" aria-label="图片缩放">
        <button type="button" aria-label="缩小" :disabled="scale <= 0.01" @click="zoom(scale / 1.35)">−</button>
        <span aria-label="当前缩放比例">{{ Math.max(1, Math.round(scale * 100)) }}%</span>
        <button type="button" aria-label="放大" :disabled="scale >= 4" @click="zoom(scale * 1.35)">＋</button>
        <button type="button" @click="fit">适应窗口</button>
        <button type="button" @click="zoom(1)">原始大小</button>
        <button v-if="polygon" type="button" @click="locate">定位原文</button>
      </div>
      <div class="viewer-content">
        <div ref="viewport" class="image-viewport" tabindex="0" role="region" aria-label="原图浏览区">
          <div v-if="imageUrl && !imageFailed" class="image-surface">
            <div class="image-canvas" :style="size ? {width: size.width * scale + 'px', height: size.height * scale + 'px'} : null">
              <img :src="imageUrl" alt="上传的原始图片" draggable="false" @load="onImageLoad" @error="imageFailed = true">
              <svg v-if="polygon" :viewBox="`0 0 ${size.width} ${size.height}`" aria-hidden="true">
                <polygon :points="polygon.points" vector-effect="non-scaling-stroke"/>
              </svg>
            </div>
          </div>
          <div v-else class="image-empty" role="status">
            <template v-if="loading">正在加载原图…</template>
            <template v-else-if="imageFailed">
              <p>暂时无法打开原图，可以查看已识别的文字。</p>
              <button type="button" @click="load">重新加载</button>
            </template>
            <template v-else>原图已不可用，可以查看已保留的识别文字。</template>
          </div>
        </div>
        <section class="image-context" aria-label="图片识别文字">
          <h3>{{ cited ? '引用片段' : '识别文字' }}</h3>
          <p v-if="excerpt" class="image-excerpt">{{ excerpt }}</p>
          <p v-else-if="!artifact.segments?.length" class="image-note">暂无识别文字。</p>
          <p v-if="excerpt && !polygon && size && !imageFailed" class="image-note">这条文字没有可定位的原图位置。</p>
          <details v-if="artifact.segments?.length" :open="!initialSegment && !evidence">
            <summary>全部识别文字 · {{ artifact.segments.length }} 段</summary>
            <button v-for="line in artifact.segments" :key="line.segment_id" type="button"
              class="ocr-line" :aria-pressed="selected?.segment_id === line.segment_id"
              @click="selectLine(line)">{{ line.text }}</button>
          </details>
          <p v-if="artifact.structured_content?.qr?.payloads?.length" class="image-note">二维码仅提取内容，未自动打开链接。</p>
          <details class="image-options">
            <summary>文件操作</summary>
            <a v-if="imageUrl" :href="imageUrl" :download="artifact.original_filename">下载原图</a>
            <button type="button" :disabled="busy" @click="emit('remove', artifact)">删除文件及衍生分析</button>
          </details>
        </section>
      </div>
    </dialog>
  </Teleport>
</template>

<style scoped>
.image-evidence{position:fixed;inset:0;margin:auto;padding:0;width:min(1200px,calc(100vw - 48px));height:min(880px,calc(100dvh - 48px));max-width:none;max-height:none;border:1px solid #e4dcec;border-radius:16px;background:#fff;color:#302c36;box-shadow:0 20px 70px #21193335;overflow:hidden}
.image-evidence[open]{display:flex;flex-direction:column}
.image-evidence::backdrop{background:#282033ad}
.viewer-heading{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:14px 18px;border-bottom:1px solid #e8e1ef}
.viewer-heading>div{min-width:0}
.viewer-heading h2{font-size:18px;font-weight:650}
.viewer-heading p{margin-top:3px;font-size:13px;color:#6f6379;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.image-evidence button,.image-evidence a{cursor:pointer}
.image-evidence button:disabled{cursor:default;opacity:.4}
.image-evidence :is(button,a,summary,[tabindex]):focus-visible{outline:2px solid #735496;outline-offset:-2px}
.close-viewer{flex:none;width:40px;height:40px;border-radius:8px;background:#f1ebf6;color:#523c66;font-size:25px}
.image-tools{display:flex;align-items:center;flex-wrap:wrap;gap:6px;padding:7px 14px;border-bottom:1px solid #e8e1ef;color:#4c3c5b;font-size:13px}
.image-tools button,.image-empty button{min-height:36px;min-width:36px;padding:0 8px;border:1px solid #e0d5e9;border-radius:7px;background:#faf7fc}
.image-tools span{min-width:38px;text-align:center;font-variant-numeric:tabular-nums}
.image-tools button:hover:not(:disabled),.close-viewer:hover,.ocr-line:hover{background:#eae0f1}
.viewer-content{display:grid;grid-template-columns:minmax(0,1fr) minmax(245px,29%);flex:1;min-height:0}
.image-viewport{overflow:auto;min-width:0;min-height:0;background:#eeebf2;overscroll-behavior:contain}
.image-surface{display:flex;width:max-content;height:max-content;min-width:100%;min-height:100%;padding:16px;box-sizing:border-box}
.image-canvas{position:relative;flex:none;margin:auto;background:#fff;box-shadow:0 2px 10px #231a302e}
.image-canvas img{display:block;width:100%;height:100%;max-width:none}
.image-canvas svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.image-canvas polygon{stroke:#ac5710;stroke-width:3;fill:#ffe09e1c}
.image-empty{display:grid;min-height:100%;place-content:center;justify-items:center;gap:12px;padding:24px;text-align:center;color:#645672;font-size:14px}
.image-context{overflow:auto;border-left:1px solid #e8e1ef;padding:18px;color:#352b42;overscroll-behavior:contain}
.image-context h3{font-size:15px;font-weight:650}
.image-excerpt{margin:10px 0;background:#f5effa;border-left:3px solid #8c70a9;padding:12px 13px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px;line-height:1.65;user-select:text}
.image-note{font-size:13px;line-height:1.6;margin-top:8px;color:#6f6379}
.image-context details{margin-top:15px;padding-top:8px;border-top:1px solid #ece6f1}
.image-context summary{cursor:pointer;font-size:13px;font-weight:600;padding:5px 0;color:#584269}
.ocr-line{display:block;width:100%;padding:8px;border-radius:6px;text-align:left;font-size:14px;overflow-wrap:anywhere}
.ocr-line[aria-pressed=true]{background:#f1e8f7}
.image-options :is(a,button){display:block;padding:7px 0;font-size:13px;color:#5e4674}
.image-options button{color:#913e48}
@media(max-width:680px){
  .image-evidence{width:100%;height:100dvh;border:0;border-radius:0}
  .viewer-heading{padding:10px 12px}
  .image-tools{padding:6px 8px;gap:4px}
  .image-tools button{padding:0 6px}
  .viewer-content{grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr) min(32%,200px)}
  .image-context{padding:12px;border-left:0;border-top:1px solid #e8e1ef}
}
</style>
