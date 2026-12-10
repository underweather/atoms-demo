<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NButton, NCard, NInput } from 'naive-ui'
import { getApiErrorMessage } from '../api/client'
import { fetchProjects, loginAdmin } from '../api/projects'

const route = useRoute()
const router = useRouter()
const password = ref('')
const error = ref('')
const submitting = ref(false)

async function submit(): Promise<void> {
  if (!password.value || submitting.value) return

  submitting.value = true
  error.value = ''
  try {
    await loginAdmin(password.value)
    await fetchProjects()
    sessionStorage.setItem('atoms-admin-authenticated', '1')
    const redirect =
      typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.replace(redirect)
  } catch (requestError) {
    error.value = getApiErrorMessage(requestError)
  } finally {
    submitting.value = false
    password.value = ''
  }
}
</script>

<template>
  <main class="admin-login-shell">
    <NCard class="admin-login-card" :bordered="false">
      <div class="brand-mark">A</div>
      <p class="login-eyebrow">站长入口</p>
      <h1>登录管理工作区</h1>
      <p class="login-copy">已发布的应用页面可公开访问，项目管理仅限站长。</p>
      <form @submit.prevent="submit">
        <NInput
          v-model:value="password"
          type="password"
          show-password-on="click"
          autocomplete="current-password"
          placeholder="输入站长密码"
          aria-label="站长密码"
        />
        <NButton
          class="login-button"
          type="primary"
          attr-type="submit"
          :loading="submitting"
          :disabled="!password"
        >
          登录
        </NButton>
      </form>
      <NAlert v-if="error" class="login-error" type="error" :show-icon="false">
        {{ error }}
      </NAlert>
    </NCard>
  </main>
</template>

<style scoped>
.admin-login-shell {
  display: grid;
  min-height: 100vh;
  place-items: center;
  padding: 24px;
  background:
    radial-gradient(ellipse at 50% 0%, rgba(139, 124, 255, 0.18), transparent 55%),
    #101014;
}

.admin-login-card {
  width: min(100%, 420px);
  padding: 16px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 20px;
  background: #19191f;
  color: #f5f3ff;
}

.brand-mark {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 13px;
  background: #8b7cff;
  font-size: 20px;
  font-weight: 700;
}

.login-eyebrow {
  margin: 28px 0 8px;
  color: #a194ff;
  font-size: 12px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

h1 {
  margin: 0;
  font-size: 26px;
}

.login-copy {
  margin: 10px 0 24px;
  color: #aaa8b5;
  line-height: 1.6;
}

form {
  display: grid;
  gap: 12px;
}

.login-button {
  width: 100%;
}

.login-error {
  margin-top: 16px;
}
</style>
