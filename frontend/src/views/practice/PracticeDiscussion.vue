<script setup>
import { ref } from 'vue';
import api from '@/js/http/api.js';
import streamApi from '@/js/http/streamApi.js';

const props = defineProps({ attemptId: { type: String, required: true } });
const endpoint = `/api/practice/attempts/${props.attemptId}/discussion/`;
const turns = ref([]);
const message = ref('');
const partial = ref('');
const sources = ref([]);
const traceId = ref(null);
const loading = ref(false);
const loaded = ref(false);
const sending = ref(false);
const error = ref('');
let retry = null;

async function load() {
  if (loading.value || sending.value) return;
  loading.value = true;
  error.value = '';
  try {
    const { data } = await api.get(endpoint);
    turns.value = data.turns;
    if (retry && turns.value.some(turn => turn.request_id === retry.request_id)) {
      message.value = '';
      retry = null;
    }
    loaded.value = true;
  } catch {
    error.value = '对话加载失败，请刷新。';
  } finally {
    loading.value = false;
  }
}

async function send(preset) {
  if (sending.value || loading.value) return;
  if (preset) message.value = preset;
  const text = message.value.trim();
  if (!text) return;
  if (retry?.message !== text) {
    retry = { request_id: crypto.randomUUID(), message: text };
  }
  sending.value = true;
  partial.value = '';
  sources.value = [];
  traceId.value = null;
  error.value = '';
  try {
    await streamApi(endpoint, {
      body: retry,
      onmessage(event, done) {
        if (done) return;
        if (event.content) partial.value += event.content;
        if (event.error) error.value = event.error;
        if (event.sources) sources.value = event.sources;
        if (event.trace_id) traceId.value = event.trace_id;
      },
    });
    if (!error.value && partial.value) {
      turns.value = [...turns.value, {
        ...retry, reply: partial.value, sources: sources.value, trace_id: traceId.value,
      }].slice(-12);
      message.value = '';
      retry = null;
    }
  } catch {
    error.value = '对话连接中断。可以重发，或刷新查看已保存的回复。';
  } finally {
    sending.value = false;
    partial.value = '';
  }
}
</script>

<template>
  <details class="rp-card rp-conversation"
           @toggle="event => { if (event.currentTarget.open && !loaded) load() }">
    <summary>
      <span><strong>问 AI</strong><small>针对这道题，解释漏答点或举个例子。</small></span>
      <span aria-hidden="true" class="rp-conversation-arrow">⌄</span>
    </summary>

    <div class="rp-conversation-body">
      <p v-if="loading" role="status" class="rp-note">正在加载对话…</p>
      <div v-if="!turns.length" class="rp-actions">
        <button type="button" class="rp-button rp-button-secondary" :disabled="loading || sending"
                @click="send('结合我的回答，说说这题最该补哪一点。')">这题哪里没答好？</button>
        <button type="button" class="rp-button rp-button-secondary" :disabled="loading || sending"
                @click="send('举一个具体例子解释这道题的关键点。')">举个例子</button>
      </div>

      <ol v-if="turns.length || sending" aria-label="错题讲解对话" class="rp-chat-turns">
        <li v-for="turn in turns" :key="turn.request_id">
          <p class="rp-chat-message rp-chat-user"><span class="sr-only">你的提问：</span>{{ turn.message }}</p>
          <p class="rp-chat-message rp-chat-ai"><span class="sr-only">AI 讲解：</span>{{ turn.reply }}</p>
          <details v-if="turn.sources?.length" class="rp-source-box">
            <summary>参考资料 · {{ turn.sources.length }} 条</summary>
            <ul>
              <li v-for="source in turn.sources" :key="source.id">
                <strong>{{ source.id }} · {{ source.title }}</strong>
                <span v-if="turn.trace_id" class="ml-2 text-xs">{{ source.transport === 'mcp' ? 'MCP' : '本地备援' }}</span>
                <p>{{ source.excerpt }}</p>
              </li>
            </ul>
          </details>
          <RouterLink v-if="turn.trace_id" :to="{ name: 'trace-admin-detail', params: { trace_id: turn.trace_id } }"
                      class="rp-small-link">查看这次调用</RouterLink>
        </li>
        <li v-if="sending">
          <p class="rp-chat-message rp-chat-user">{{ retry?.message }}</p>
          <p role="status" class="rp-chat-message rp-chat-ai">{{ partial || '正在讲解…' }}</p>
        </li>
      </ol>

      <div v-if="error" class="rp-actions">
        <p role="alert" class="rp-error">{{ error }}</p>
        <button type="button" class="rp-button rp-button-secondary" :disabled="loading || sending" @click="load">刷新对话</button>
      </div>

      <form class="rp-chat-form" @submit.prevent="send()">
        <label for="practice-discussion-input" class="sr-only">关于这道题的追问</label>
        <textarea id="practice-discussion-input" v-model="message" rows="2" maxlength="1200"
                  placeholder="还有哪里没弄懂？" :disabled="loading || sending"></textarea>
        <button class="rp-button rp-button-primary" :disabled="loading || sending || !message.trim()">发送</button>
      </form>
    </div>
  </details>
</template>
