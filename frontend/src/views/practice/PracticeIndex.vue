<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import api from '@/js/http/api.js';
import streamApi from '@/js/http/streamApi.js';
import { useUserStore } from '@/stores/user.js';
import PracticeDiscussion from './PracticeDiscussion.vue';
import './practice.css';

const user = useUserStore();
const questions = ref([]);
const selectedKey = ref('');
const source = ref('personal');
const editor = ref(null);
const answerInput = ref(null);
const workArea = ref(null);
const stage = ref('write');
const sampleImproved = ref(false);
const isSavingQuestion = ref(false);
const questionError = ref('');
const newTitle = ref('');
const newPrompt = ref('');
const newPoints = ref('');
const isLoading = ref(false);
const isSubmitting = ref(false);
const answer = ref('');
const error = ref('');
const stats = ref(null);
const statsError = ref('');
let lastSubmission = null;

const visibleQuestions = computed(() => questions.value.filter(question =>
  question.key.startsWith('personal-') === (source.value === 'personal')
));
const selected = computed(() => visibleQuestions.value.find(question => question.key === selectedKey.value));
const latest = computed(() => selected.value?.latest);
const currentGrade = computed(() => selected.value?.graded[0]);
const personalCount = computed(() => questions.value.filter(question => question.key.startsWith('personal-')).length);
const pendingCount = computed(() => questions.value.filter(question => questionStatus(question) === '待复练').length);
const coveredCount = computed(() => questions.value.filter(question => questionStatus(question) === '已答全').length);
const previousGrade = computed(() => selected.value?.graded[1]);
const isWaiting = computed(() => latest.value?.status === 'processing' && !latest.value.can_retry);
const score = grade => Object.values(grade.result).filter(Boolean).length;
const missed = computed(() => selected.value?.points.filter(point => !currentGrade.value?.result[point.id]) ?? []);

function focusWork() {
  nextTick(() => workArea.value?.scrollIntoView({ block: 'nearest', behavior: 'auto' }));
}

function reviewOrWrite() {
  stage.value = currentGrade.value && !latest.value?.can_retry && !isWaiting.value ? 'review' : 'write';
}

function startRetry() {
  stage.value = 'write';
  nextTick(() => answerInput.value?.focus());
}

function openEditor() {
  questionError.value = '';
  editor.value?.showModal();
}

function questionStatus(question) {
  if (question.latest?.can_retry) return '待评分';
  if (question.latest?.status === 'processing') return '评分中';
  if (!question.graded.length) return '未练习';
  return score(question.graded[0]) < question.points.length ? '待复练' : '已答全';
}

function selectNext() {
  const next = visibleQuestions.value.find(question => ['待评分', '评分中', '待复练'].includes(questionStatus(question)))
    ?? visibleQuestions.value.find(question => questionStatus(question) === '未练习')
    ?? visibleQuestions.value[0];
  selectedKey.value = next?.key ?? '';
  reviewOrWrite();
}

function switchSource(next) {
  if (next === source.value) return;
  source.value = next;
  answer.value = '';
  error.value = '';
  lastSubmission = null;
  selectNext();
  focusWork();
}

async function addQuestion() {
  if (isSavingQuestion.value) return;
  const owner = user.id;
  const points = newPoints.value.split(/\r?\n/).map(point => point.trim()).filter(Boolean);
  if (points.length < 1 || points.length > 4 || points.some(point => point.length > 200)) {
    questionError.value = '请填写 1–4 条要点，每行一条，每条最多 200 字。';
    return;
  }
  isSavingQuestion.value = true;
  questionError.value = '';
  try {
    const { data } = await api.post('/api/practice/questions/', {
      title: newTitle.value.trim() || newPrompt.value.trim().slice(0, 28),
      prompt: newPrompt.value.trim(), points,
    });
    if (user.id !== owner) return;
    switchSource('personal');
    selectedKey.value = data.key;
    answer.value = '';
    lastSubmission = null;
    editor.value?.close();
    stage.value = 'write';
    newTitle.value = '';
    newPrompt.value = '';
    newPoints.value = '';
    await loadQuestions(owner);
  } catch {
    if (user.id === owner) questionError.value = '保存失败，请检查题目和要点后重试。';
  } finally {
    if (user.id === owner) isSavingQuestion.value = false;
  }
}

async function loadQuestions(owner = user.id) {
  isLoading.value = true;
  try {
    const { data } = await api.get('/api/practice/questions/');
    if (user.id !== owner) return;
    const firstLoad = !questions.value.length;
    questions.value = data.questions;
    if (firstLoad && !personalCount.value && data.questions.some(question => question.latest)) {
      source.value = 'bank';
    }
    if (!selected.value) selectNext();
  } catch {
    if (user.id === owner) error.value = '练习记录加载失败，请重试。';
  } finally {
    if (user.id === owner) isLoading.value = false;
  }
}

function choose(question) {
  if (!question || isSubmitting.value || selectedKey.value === question.key) return;
  selectedKey.value = question.key;
  reviewOrWrite();
  focusWork();
  answer.value = '';
  error.value = '';
  lastSubmission = null;
}

async function submit(retry = false) {
  if (isSubmitting.value || !selected.value) return;
  const owner = user.id;
  const text = retry ? latest.value?.answer : answer.value.trim();
  if (!text) return;
  const questionKey = selectedKey.value;
  const prompt = retry ? latest.value.question : selected.value.prompt;
  const sameAnswer = lastSubmission?.answer === text
    && lastSubmission.question_key === questionKey && lastSubmission.question === prompt;
  const requestId = retry ? latest.value.request_id
    : sameAnswer ? lastSubmission.request_id : crypto.randomUUID();

  lastSubmission = { request_id: requestId, question_key: questionKey, question: prompt, answer: text };
  isSubmitting.value = true;
  error.value = '';
  let status = null;
  try {
    await streamApi('/api/practice/attempts/', {
      body: lastSubmission,
      onmessage(event, done) {
        if (!done) status = event.status;
      },
    });
    if (user.id !== owner) return;
    if (status === 'graded' || status === 'failed' || status === 'processing') {
      answer.value = '';
      lastSubmission = null;
    }
  } catch {
    if (user.id === owner) error.value = '连接中断。可以刷新进度，或重新提交同一答案。';
  } finally {
    if (user.id === owner) {
      await loadQuestions(owner);
      isSubmitting.value = false;
      if (status === 'graded' && currentGrade.value) {
        stage.value = 'review';
        focusWork();
      }
    }
  }
}

async function loadStats() {
  statsError.value = '';
  const owner = user.id;
  try {
    const { data } = await api.get('/api/practice/stats/');
    if (user.id === owner && user.isStaff) stats.value = data;
  } catch {
    if (user.id === owner) statsError.value = '统计加载失败，请重试。';
  }
}

watch(() => user.id, owner => {
  questions.value = [];
  selectedKey.value = '';
  source.value = 'personal';
  editor.value?.close();
  stage.value = 'write';
  isSavingQuestion.value = false;
  questionError.value = '';
  newTitle.value = '';
  newPrompt.value = '';
  newPoints.value = '';
  answer.value = '';
  error.value = '';
  stats.value = null;
  isLoading.value = false;
  isSubmitting.value = false;
  lastSubmission = null;
  if (owner) void loadQuestions(owner);
}, { immediate: true });
</script>

<template>
  <main class="rp-page">
    <div class="rp-shell">
      <section class="rp-hero" aria-labelledby="practice-title">
        <div class="rp-hero-copy">
          <h1 id="practice-title">面试错题本</h1>
          <p>记下没答好的题。弄懂漏答点，再练一遍。</p>
        </div>
        <div v-if="user.isLogin()" class="rp-hero-side">
          <dl class="rp-metrics" aria-label="练习进度">
            <div><dt>待复练</dt><dd>{{ pendingCount }}</dd></div>
            <div><dt>已答全</dt><dd>{{ coveredCount }}</dd></div>
          </dl>
          <button type="button" class="rp-button rp-button-invert"
                  :disabled="isSubmitting" @click="openEditor">＋ 录入错题</button>
        </div>
        <RouterLink v-else :to="{ name: 'login-index' }" class="rp-button rp-button-invert">登录开始练习 <span aria-hidden="true">→</span></RouterLink>
      </section>

      <section v-if="!user.isLogin()" class="rp-guest" aria-labelledby="sample-title">
        <div class="rp-guest-copy">
          <h2 id="sample-title">一题怎么练</h2>
          <ol class="rp-instructions">
            <li><strong>先按自己的理解回答</strong><p>选一道内置题，或录入面试遇到的题。</p></li>
            <li><strong>看自己漏讲了什么</strong><p>逐条看点评，有疑问就问 AI。</p></li>
            <li><strong>重新说一遍</strong><p>对比两次回答，看看补上了哪些点。</p></li>
          </ol>
        </div>
        <div class="rp-card rp-sample">
          <div class="rp-sample-head">
            <h3>多路召回怎么用 RRF 融合？</h3>
            <span class="rp-tag">示例数据</span>
          </div>
          <div class="rp-segment">
            <button type="button" :aria-pressed="!sampleImproved" @click="sampleImproved = false">第一次回答</button>
            <button type="button" :aria-pressed="sampleImproved" @click="sampleImproved = true">复练后</button>
          </div>
          <div class="rp-quote">
            {{ sampleImproved ? '每路按 1/(k+名次) 算贡献。同一个文档的分数相加，再排序。' : '把关键词和向量两路的结果按排名合在一起。' }}
          </div>
          <p class="rp-sample-note">
            <strong>{{ sampleImproved ? '3 / 3 个要点' : '1 / 3 个要点' }}</strong>
            {{ sampleImproved ? '补上了贡献公式和合并规则。' : '已经讲到了排名，还差贡献公式和合并规则。' }}
          </p>
        </div>
      </section>

      <template v-else>
        <div v-if="error" class="rp-alert" role="alert">
          <span>{{ error }}</span>
          <button type="button" class="rp-button rp-button-secondary" :disabled="isLoading || isSubmitting"
                  @click="error = ''; loadQuestions()">刷新练习</button>
        </div>

        <div class="rp-workspace">
          <aside class="rp-card rp-side" aria-label="选题">
            <h2>选题</h2>
            <div class="rp-segment" aria-label="题目来源">
              <button type="button" :aria-pressed="source === 'personal'" :disabled="isSubmitting"
                      @click="switchSource('personal')">我的错题 <span>{{ personalCount }}</span></button>
              <button type="button" :aria-pressed="source === 'bank'" :disabled="isSubmitting"
                      @click="switchSource('bank')">内置面试题</button>
            </div>

            <p v-if="isLoading && !questions.length" class="rp-side-empty" role="status">正在加载题目…</p>
            <p v-else-if="!visibleQuestions.length" class="rp-side-empty">你录入的错题会出现在这里。</p>
            <template v-else>
              <label class="rp-mobile-picker">
                <span class="sr-only">当前题目</span>
                <select :value="selectedKey" :disabled="isSubmitting"
                        @change="choose(visibleQuestions.find(item => item.key === $event.target.value))">
                  <option v-for="question in visibleQuestions" :key="question.key" :value="question.key">
                    {{ question.title }} · {{ questionStatus(question) }}
                  </option>
                </select>
              </label>
              <ul class="rp-question-list">
                <li v-for="question in visibleQuestions" :key="question.key">
                  <button type="button" :aria-current="question.key === selectedKey ? 'true' : undefined"
                          :disabled="isSubmitting" @click="choose(question)">
                    <strong>{{ question.title }}</strong>
                    <span class="rp-list-status">{{ questionStatus(question) }}</span>
                  </button>
                </li>
              </ul>
            </template>
          </aside>

          <div ref="workArea" class="rp-work">
            <section v-if="!selected && !isLoading && !error" class="rp-card rp-empty">
              <div class="rp-empty-symbol" aria-hidden="true">?</div>
              <h2>先练一道题</h2>
              <p>可以先用题库熟悉流程，也可以录入你最近没答好的面试题。</p>
              <div class="rp-actions">
                <button type="button" class="rp-button rp-button-primary" @click="switchSource('bank')">试一道内置题 <span aria-hidden="true">→</span></button>
                <button type="button" class="rp-button rp-button-secondary" @click="openEditor">录入自己的题</button>
              </div>
            </section>

            <template v-if="selected">
              <section class="rp-card rp-exercise" aria-labelledby="current-title">
                <header class="rp-exercise-head">
                  <div>
                    <p class="rp-note">{{ source === 'personal' ? '我的错题' : '内置面试题' }}</p>
                    <h2 id="current-title">{{ selected.title }}</h2>
                  </div>
                  <div v-if="currentGrade" class="rp-segment rp-exercise-tabs" aria-label="练习步骤">
                    <button type="button" :aria-pressed="stage === 'write'" :disabled="isSubmitting" @click="stage = 'write'">作答</button>
                    <button type="button" :aria-pressed="stage === 'review'" :disabled="isSubmitting" @click="stage = 'review'">点评</button>
                  </div>
                </header>

                <div v-if="stage === 'review' && currentGrade" class="rp-result">
                  <div class="rp-result-summary">
                    <div>
                      <h3>{{ previousGrade ? '复练点评' : '本次点评' }}</h3>
                      <p>{{ missed.length ? '先看下面漏答的点。有疑问可以继续问 AI。' : '这次答到了全部参考要点。' }}</p>
                    </div>
                    <div class="rp-score">
                      <strong>{{ score(currentGrade) }}<span> / {{ selected.points.length }}</span></strong>
                      <span>要点已答到</span>
                    </div>
                  </div>

                  <ul class="rp-points">
                    <li v-for="point in [...missed, ...selected.points.filter(item => currentGrade.result[item.id])]" :key="point.id">
                      <div class="rp-point-title">
                        <span class="rp-tag" :class="currentGrade.result[point.id] ? 'rp-tag-ok' : 'rp-tag-warn'">
                          {{ !currentGrade.result[point.id] ? '漏答' : previousGrade && !previousGrade.result[point.id] ? '本次补上' : '已答到' }}
                        </span>
                        <strong>{{ point.label }}</strong>
                      </div>
                      <p>{{ currentGrade.result[point.id] ? '「' + currentGrade.result[point.id] + '」' : point.reference }}</p>
                    </li>
                  </ul>

                  <div class="rp-result-footer">
                    <details class="rp-history">
                      <summary>{{ previousGrade ? '对比两次回答' : '回看原回答' }}</summary>
                      <div class="rp-history-grid" :class="{ 'rp-history-pair': previousGrade }">
                        <div v-for="(grade, index) in (previousGrade ? [previousGrade, currentGrade] : [currentGrade])"
                             :key="grade.request_id" class="rp-quote">
                          <strong>{{ previousGrade && index === 0 ? '上一次' : '这一次' }} · {{ score(grade) }} / {{ selected.points.length }} 个要点</strong>
                          <p>{{ grade.question }}</p>
                          <p>{{ grade.answer }}</p>
                        </div>
                      </div>
                    </details>
                    <button type="button" class="rp-button rp-button-primary" @click="startRetry">重新作答 <span aria-hidden="true">→</span></button>
                  </div>
                </div>

                <div v-else-if="latest?.can_retry || isWaiting" class="rp-answer">
                  <strong>{{ latest.question }}</strong>
                  <p class="rp-quote">{{ latest.answer }}</p>
                  <p role="status" class="rp-note">{{ isSubmitting ? '正在看你的答案…' : latest.can_retry ? '答案已保存，点评可以重试。' : '答案已保存，正在等待点评。' }}</p>
                  <button v-if="latest.can_retry" type="button" class="rp-button rp-button-primary"
                          :disabled="isSubmitting" @click="submit(true)">重试点评</button>
                  <button v-else type="button" class="rp-button rp-button-secondary" :disabled="isLoading || isSubmitting"
                          @click="loadQuestions()">刷新进度</button>
                </div>

                <form v-else class="rp-answer" @submit.prevent="submit()">
                  <label for="practice-answer">{{ selected.prompt }}</label>
                  <textarea id="practice-answer" ref="answerInput" v-model="answer" maxlength="4000" rows="6"
                            placeholder="就当面试官在问你，用自己的话回答…" :disabled="isSubmitting"></textarea>
                  <div class="rp-answer-footer">
                    <span v-if="isSubmitting" role="status" class="rp-note">正在生成点评，答案会先保存…</span>
                    <span v-else class="rp-note">{{ answer.length ? answer.length + ' / 4000 字' : '提交后会告诉你答到了什么、漏了什么。' }}</span>
                    <button class="rp-button rp-button-primary" :disabled="isSubmitting || !answer.trim()">
                      {{ isSubmitting ? '点评中…' : '提交并看点评' }}
                    </button>
                  </div>
                </form>
              </section>

              <PracticeDiscussion v-if="stage === 'review' && currentGrade" :key="currentGrade.request_id"
                                  :attempt-id="currentGrade.request_id" />
            </template>
          </div>
        </div>

        <dialog ref="editor" class="rp-dialog" aria-labelledby="editor-title" @cancel.prevent="!isSavingQuestion && editor.close()">
          <form class="rp-editor" @submit.prevent="addQuestion">
            <header class="rp-editor-head">
              <div><h2 id="editor-title">录入错题</h2><p>写下原题和答题时应该讲清的点。</p></div>
              <button type="button" class="rp-icon-button" aria-label="关闭录题" :disabled="isSavingQuestion" @click="editor.close()">×</button>
            </header>
            <label for="new-question-prompt">题目</label>
            <textarea id="new-question-prompt" v-model="newPrompt" rows="2" maxlength="500"
                      placeholder="例如：MCP 工具调用超时后怎么处理？" required autofocus :disabled="isSavingQuestion"></textarea>
            <label for="new-question-points">参考要点</label>
            <textarea id="new-question-points" v-model="newPoints" rows="3" maxlength="804"
                      placeholder="每行写一条，例如：只对可安全重试的操作重试" required :disabled="isSavingQuestion"></textarea>
            <p class="rp-note">填 1–4 条，AI 会逐条对照你的回答。</p>
            <label for="new-question-title">简称 <span class="rp-note">可选</span></label>
            <input id="new-question-title" v-model="newTitle" maxlength="80" placeholder="例如：MCP 超时" :disabled="isSavingQuestion">
            <p v-if="questionError" role="alert" class="rp-error">{{ questionError }}</p>
            <div class="rp-actions rp-editor-actions">
              <button type="button" class="rp-button rp-button-secondary" :disabled="isSavingQuestion" @click="editor.close()">取消</button>
              <button class="rp-button rp-button-primary" :disabled="isSavingQuestion">{{ isSavingQuestion ? '保存中…' : '保存并练习' }}</button>
            </div>
          </form>
        </dialog>

        <details v-if="user.isStaff" class="rp-card rp-admin" @toggle="event => event.currentTarget.open && !stats && loadStats()">
          <summary>管理与统计</summary>
          <div class="rp-admin-inner">
            <div class="rp-answer-footer">
              <h2>最近 30 天练习</h2>
              <div class="rp-actions">
                <RouterLink :to="{ name: 'trace-admin-index' }" class="rp-button rp-button-secondary">Agent 调用链路</RouterLink>
                <button type="button" class="rp-button rp-button-secondary" @click="loadStats()">更新统计</button>
              </div>
            </div>
            <p v-if="statsError" role="alert" class="rp-error">{{ statsError }}</p>
            <template v-if="stats">
              <dl class="rp-admin-metrics">
                <div><dt>练习账号</dt><dd>{{ stats.users }}</dd></div>
                <div><dt>重练账号</dt><dd>{{ stats.returned_users }}</dd></div>
                <div><dt>答题次数</dt><dd>{{ stats.attempts }}</dd></div>
                <div><dt>复练补上的点</dt><dd>{{ stats.recovered_points }}</dd></div>
              </dl>
              <div v-if="stats.recent_users.length" class="rp-admin-table">
                <table>
                  <caption>最近练习账号</caption>
                  <thead><tr><th>账号编号</th><th>答题次数</th><th>最近练习</th></tr></thead>
                  <tbody>
                    <tr v-for="row in stats.recent_users" :key="row.user_id">
                      <td>#{{ row.user_id }}</td><td>{{ row.attempts }}</td><td>{{ new Date(row.last).toLocaleString('zh-CN') }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p v-else class="rp-note">暂无练习记录。</p>
            </template>
          </div>
        </details>
      </template>
    </div>
  </main>
</template>
