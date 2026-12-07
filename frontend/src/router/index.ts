import { createRouter, createWebHistory } from 'vue-router'

// @ts-ignore
import NotFoundIndex from '@/views/error/NotFoundIndex.vue'
// @ts-ignore
import ProfileIndex from '@/views/user/profile/ProfileIndex.vue'
// @ts-ignore
import LoginIndex from '@/views/user/account/LoginIndex.vue'
// @ts-ignore
import RegisterIndex from '@/views/user/account/RegisterIndex.vue'
// @ts-ignore
import { useUserStore } from '@/stores/user'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/investigations/' },
    { path: '/practice/', redirect: '/investigations/' },
    {
      path: '/investigations/',
      // @ts-ignore
      component: () => import('@/views/scamcheck/ScamCheckIndex.vue'),
      name: 'practice-index',
      meta: { needLogin: true },
    },
    { path: '/login/', component: LoginIndex, name: 'login-index' },
    { path: '/register/', component: RegisterIndex, name: 'register-index' },
    {
      path: '/account/password/',
      // @ts-ignore -- JavaScript-only account component.
      component: () => import('@/views/user/account/ChangePassword.vue'),
      name: 'change-password',
      meta: {needLogin: true},
    },
    {
      path: '/profile/',
      component: ProfileIndex,
      name: 'profile-index',
      meta: { needLogin: true },
    },
    { path: '/friend/:pathMatch(.*)*', redirect: '/practice/' },
    { path: '/create/:pathMatch(.*)*', redirect: '/practice/' },
    { path: '/space/:pathMatch(.*)*', redirect: '/practice/' },
    {
      path: '/admin/traces/',
      // @ts-ignore
      component: () => import('@/views/admin/TraceAdminIndex.vue'),
      name: 'trace-admin-index',
      meta: { needLogin: true, staffOnly: true },
    },
    {
      path: '/admin/traces/:trace_id/',
      // @ts-ignore
      component: () => import('@/views/admin/TraceDetail.vue'),
      name: 'trace-admin-detail',
      meta: { needLogin: true, staffOnly: true },
    },
    { path: '/admin/mcp/',
      // @ts-ignore -- inherited JavaScript-only admin component.
      component: () => import('@/views/admin/McpAdmin.vue'), meta: {needLogin:true,staffOnly:true} },
    { path: '/admin/:pathMatch(.*)*', redirect: '/investigations/' },
    { path: '/:pathMatch(.*)*', component: NotFoundIndex, name: 'not-found' },
  ],
})

router.beforeEach(to => {
  const user = useUserStore()
  if (to.meta.needLogin && user.HasPullInfo && !user.isLogin()) {
    return { name: 'login-index' }
  }
  if (to.meta.staffOnly && user.HasPullInfo && !user.isStaff) {
    return { name: 'practice-index' }
  }
})

export default router
