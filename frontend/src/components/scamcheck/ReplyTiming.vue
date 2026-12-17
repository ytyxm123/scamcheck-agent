<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { clockNow, formatSeconds } from '@/js/scamcheck/replyTiming.js'

const props = defineProps({
  timing: { type: Object, required: true },
  label: { type: String, default: '' },
})
const now = ref(clockNow())
const finished = computed(() => props.timing.finishedAt != null)
const elapsed = computed(() => formatSeconds((props.timing.finishedAt ?? now.value) - props.timing.startedAt))
const first = computed(() => props.timing.firstAt == null
  ? ''
  : formatSeconds(props.timing.firstAt - props.timing.startedAt))
let ticker

function stopClock() {
  clearInterval(ticker)
}

watch([finished, () => props.timing.startedAt], () => {
  stopClock()
  now.value = clockNow()
  if (!finished.value) ticker = setInterval(() => { now.value = clockNow() }, 100)
}, { immediate: true })

onBeforeUnmount(stopClock)
</script>

<template>
  <details v-if="finished" class="reply-timing">
    <summary>{{ timing.serverOnly ? '服务用时' : '用时' }} {{ elapsed }}</summary>
    <dl>
      <template v-if="first">
        <dt>看到首段</dt><dd>{{ first }}</dd>
      </template>
      <dt>本轮{{ timing.status === 'cancelled' ? '停止' : timing.status === 'failed' ? '结束' : '完成' }}</dt>
      <dd>{{ elapsed }}</dd>
    </dl>
  </details>
  <span v-else class="reply-timing live" aria-live="off">
    <template v-if="label">{{ label }} · </template>{{ elapsed }}
  </span>
</template>

<style scoped>
.reply-timing {
  color: #756485;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.reply-timing summary {
  width: fit-content;
  cursor: pointer;
}
.reply-timing dl {
  display: grid;
  grid-template-columns: auto auto;
  gap: 3px 12px;
  width: fit-content;
  margin: 5px 0 0;
}
.reply-timing dd { margin: 0; }
.live { white-space: nowrap; }
</style>
