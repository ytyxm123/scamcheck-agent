<script setup>
import UserMenu from '@/components/navbar/UserMenu.vue';
import { useUserStore } from '@/stores/user.js';
import {useRoute} from 'vue-router';
import {PRODUCT_NAME} from '@/js/config/branding.js'

const user = useUserStore();
const route=useRoute();
</script>

<template>
  <header v-if="!route.path.startsWith('/investigations')" class="site-header">
    <nav aria-label="主导航">
      <RouterLink :to="{ name: 'practice-index' }" class="site-brand">
        <span class="site-mark" aria-hidden="true"><i></i><i></i><i></i></span>
        <span>{{ PRODUCT_NAME }}</span>
      </RouterLink>
      <UserMenu v-if="user.isLogin()" />
      <RouterLink v-else :to="{ name: 'login-index' }" class="site-login">登录</RouterLink>
    </nav>
  </header>
  <slot />
</template>

<style scoped>
.site-header { background: #fff; border-bottom: 1px solid #eae6ef; color: #322747; }
nav { width: min(1160px, 100% - 64px); height: 63px; display: flex; align-items: center; justify-content: space-between; gap: 14px; margin: auto; }
.site-brand { display: flex; align-items: center; gap: 10px; font-size: .99rem; font-weight: 720; }
.site-mark { display: grid; place-content: center; gap: 3px; width: 31px; height: 31px; border-radius: 8px; background: #7052ca; }
.site-mark i { display: block; width: 14px; height: 2px; border-radius: 3px; background: #e6f3db; }
.site-mark i:nth-child(2) { width: 10px; }
.site-mark i:nth-child(3) { width: 6px; }
.site-login { color: #125e50; padding: 8px 14px; border: 1px solid #ccd9d1; border-radius: 8px; font-weight: 650; font-size: .86rem; }
.site-login:hover, .site-brand:hover { color: #0d7762; }
@media (max-width: 820px) { nav { width: calc(100% - 34px); } }
@media (max-width: 550px) { nav { width: calc(100% - 28px); } }
</style>
