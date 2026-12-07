<script setup>
import {ref} from 'vue'
import {useRouter} from 'vue-router'
import {useUserStore} from '@/stores/user.js'
import api from '@/js/http/api.js'

const router=useRouter(),user=useUserStore()
const current=ref(''),password=ref(''),confirmation=ref(''),error=ref(''),saving=ref(false)
async function submit(){
  if(saving.value)return
  error.value=''
  if(password.value!==confirmation.value){error.value='两次输入的新密码不一致。';return}
  if(password.value===current.value){error.value='新密码不能与当前密码相同。';return}
  saving.value=true
  try{
    await api.post('/api/user/password/change/',{old_password:current.value,new_password:password.value,confirm_password:confirmation.value})
    current.value='';password.value='';confirmation.value=''
    await router.replace({name:'login-index',query:{password_changed:'1'}})
    user.logout()
  }catch(e){error.value=e.response?.data?.detail||'修改失败，请稍后重试。'}
  finally{saving.value=false}
}
</script>

<template>
  <main class="password-page">
    <form class="password-card" @submit.prevent="submit">
      <RouterLink :to="{name:'practice-index'}" class="back">← 返回聊天</RouterLink>
      <h1>修改密码</h1>
      <p class="note">为 {{ user.username }} 设置新密码。修改成功后，请重新登录。</p>
      <fieldset :disabled="saving">
        <label for="current-password">当前密码</label>
        <input id="current-password" v-model="current" type="password" autocomplete="current-password" required maxlength="128" placeholder="请输入当前密码">
        <label for="new-password">新密码</label>
        <input id="new-password" v-model="password" type="password" autocomplete="new-password" required minlength="8" maxlength="128" placeholder="请输入至少 8 位新密码" aria-describedby="password-hint">
        <small id="password-hint">至少 8 位，避免使用纯数字、常见密码或与用户名相似的内容。</small>
        <label for="confirm-password">确认新密码</label>
        <input id="confirm-password" v-model="confirmation" type="password" autocomplete="new-password" required minlength="8" maxlength="128" placeholder="请再次输入新密码">
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <button type="submit">{{ saving?'正在修改…':'保存新密码' }}</button>
      </fieldset>
    </form>
  </main>
</template>

<style scoped>
.password-page{padding:clamp(28px,8vh,80px) 16px;display:grid;place-items:start center;color:#55485f}
.password-card{width:min(100%,440px);padding:28px;border:1px solid #e8e1ef;background:#fff;border-radius:18px;box-shadow:0 8px 32px #65547708}
.back{font-size:12px;color:#8a739e}.password-card h1{font-size:24px;font-weight:600;margin:22px 0 10px}
.note{font-size:12px;color:#95879f;line-height:1.8;margin-bottom:22px}
fieldset{border:0;padding:0;display:grid;gap:10px;min-width:0}label{font-size:13px;margin-top:6px}
input{width:100%;min-width:0;padding:11px 12px;border:1px solid #e3dce9;border-radius:9px;background:#fff;font-size:14px;color:#55485f}
input:focus{outline:2px solid #d8cbe6;outline-offset:1px}small{font-size:11px;color:#a294ad;line-height:1.7}
button{padding:12px;margin-top:14px;background:#8064a6;color:#fff;border:0;border-radius:9px;font-size:14px;cursor:pointer}
fieldset:disabled{opacity:.65}fieldset:disabled button{cursor:wait}.error{font-size:12px;color:#a45555;line-height:1.8;background:#fff5f4;border-radius:7px;padding:9px}
</style>
