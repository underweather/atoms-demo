import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'admin-login',
      component: () => import('../pages/AdminLoginPage.vue'),
    },
    { path: '/', name: 'home', component: () => import('../pages/HomePage.vue') },
    {
      path: '/projects/:projectId',
      name: 'workspace',
      component: () => import('../pages/WorkspacePage.vue'),
    },
    {
      path: '/p/:projectId',
      name: 'published-app',
      component: () => import('../pages/PublishedPage.vue'),
    },
  ],
})

router.beforeEach((to) => {
  if (
    import.meta.env.VITE_ADMIN_AUTH_ENABLED !== 'true' ||
    to.name === 'published-app'
  ) {
    return true
  }

  const authenticated =
    sessionStorage.getItem('atoms-admin-authenticated') === '1'
  if (to.name === 'admin-login') {
    return authenticated ? { name: 'home' } : true
  }
  if (!authenticated) {
    return {
      name: 'admin-login',
      query: { redirect: to.fullPath },
    }
  }
  return true
})

export default router
