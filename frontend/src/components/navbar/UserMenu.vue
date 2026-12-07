<script setup>
import api from '@/js/http/api.js';
import { useUserStore } from '@/stores/user.js';
import { ref } from 'vue';
import { useRouter } from 'vue-router';

const user = useUserStore();
const router = useRouter();
const logoutError = ref('');

async function logout() {
  logoutError.value = '';
  try {
    const { data } = await api.post('/api/user/logout/');
    if (data.result !== 'success') throw new Error('logout failed');
    user.logout();
    await router.push({ name: 'practice-index' });
  } catch {
    logoutError.value = '退出失败，请重试。';
  }
}
</script>

<template>
  <details class="dropdown dropdown-end">
    <summary class="btn btn-sm btn-ghost max-w-42 truncate" style="color:#655477">{{ user.username }}</summary>
    <ul class="menu dropdown-content z-10 mt-2 w-40 rounded-xl border border-base-300 bg-base-100 p-2 shadow-sm">
      <li><RouterLink :to="{ name: 'profile-index' }">编辑资料</RouterLink></li>
      <li><RouterLink :to="{name:'change-password'}">修改密码</RouterLink></li>
      <li v-if="user.isStaff"><RouterLink to="/admin/traces/">调查调用记录</RouterLink></li>
      <li v-if="user.isStaff"><RouterLink to="/admin/mcp/">MCP 管理</RouterLink></li>
      <li><button type="button" @click="logout">退出登录</button></li>
      <li v-if="logoutError" role="alert" class="text-xs text-error">{{ logoutError }}</li>
    </ul>
  </details>
</template>
