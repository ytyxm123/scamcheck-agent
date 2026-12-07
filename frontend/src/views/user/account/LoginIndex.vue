<script setup >
import {useUserStore} from "@/stores/user";
import {ref} from "vue";
import {useRoute,useRouter} from "vue-router";
import api from "@/js/http/api.js";
import {PRODUCT_NAME} from '@/js/config/branding.js'
import "@/views/practice/practice.css";

const user = useUserStore()
const username = ref('')
const password = ref('')
const error_message = ref('')
const router = useRouter()
const route = useRoute()
const signingIn = ref(false)

async function login() {
  if (signingIn.value) return;
  error_message.value = '';
  if (!username.value.trim()) {
      error_message.value = '用户名不能为空';
  }else if(!password.value.trim()) {
    error_message.value = '密码不能为空'
  }else{
    signingIn.value = true
    try{
        const res =await api.post("api/user/login/", {
          username: username.value,
          password: password.value
        })
      const data = res.data
      if(data.result ==='success'){
        user.setAccessToken(data.access)
        user.setUserInfo(data)
       await router.push({
          name:'practice-index'
        })
      }
      else{
        error_message.value = data.result
      }
    }catch (err){
      error_message.value = '连不上服务，请稍后重试。'
    }finally{
      signingIn.value = false
    }
  }
}
</script>

<template>
  <main class="rp-login">
    <form class="rp-card rp-login-form" @submit.prevent="login">
      <h1>登录{{ PRODUCT_NAME }}</h1>
      <p class="rp-note">保存调查材料，继续核验并查看证据报告。</p>
      <p v-if="route.query.password_changed==='1'" role="status" class="rp-note">密码已修改，请使用新密码登录。</p>
      <label for="login-username">用户名</label>
      <input id="login-username" v-model="username" type="text" autocomplete="username" placeholder="请输入用户名" :disabled="signingIn">
      <label for="login-password">密码</label>
      <input id="login-password" v-model="password" type="password" autocomplete="current-password" placeholder="请输入密码" :disabled="signingIn">
      <p v-if="error_message" role="alert" class="rp-error">{{ error_message }}</p>
      <button class="rp-button rp-button-primary" :disabled="signingIn">{{ signingIn ? '登录中…' : '登录' }}</button>
      <RouterLink :to="{name:'register-index'}" class="rp-small-link">创建账号</RouterLink>
    </form>
  </main>
</template>

<style scoped>
.rp-login { display: grid; place-items: start center; padding: clamp(28px, 8vh, 90px) 14px; }
.rp-login-form { width: min(100%, 410px); padding: 27px; display: grid; gap: 10px; }
.rp-login-form h1 { font-size: 1.4rem; font-weight: 730; }
.rp-login-form > label { font-size: .87rem; font-weight: 650; margin-top: 5px; }
.rp-login-form > button { margin-top: 7px; }
.rp-login-form > a { justify-self: center; }
</style>
