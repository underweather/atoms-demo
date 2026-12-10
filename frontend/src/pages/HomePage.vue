<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NAlert,
  NButton,
  NCard,
  NInput,
  NSelect,
  NSpin,
  NTag,
  useMessage,
} from 'naive-ui'
import { getApiErrorMessage } from '../api/client'
import { checkModelConfiguration } from '../api/projects'
import { useProjectsStore } from '../stores/projects'
import type { ProjectType } from '../types/project'

const router = useRouter()
const message = useMessage()
const store = useProjectsStore()
const prompt = ref('')
const projectType = ref<ProjectType>('website')
const creating = ref(false)
const loadError = ref('')
const modelConfigured = ref<boolean | null>(null)

const projectTypeOptions = [
  { label: '网站 / 落地页', value: 'website' },
  { label: 'SaaS 应用', value: 'saas' },
  { label: '数据仪表板', value: 'dashboard' },
  { label: '内部工具', value: 'internal_tool' },
  { label: '其他应用', value: 'other' },
]

const canCreate = computed(() => prompt.value.trim().length >= 10 && !creating.value)

onMounted(async () => {
  const results = await Promise.allSettled([
    store.loadProjects(),
    checkModelConfiguration(),
  ])
  if (results[0].status === 'rejected') {
    loadError.value = getApiErrorMessage(results[0].reason)
  }
  if (results[1].status === 'fulfilled') {
    modelConfigured.value = results[1].value.llm_configured
  } else if (!loadError.value) {
    loadError.value = getApiErrorMessage(results[1].reason)
  }
})

async function handleCreate(): Promise<void> {
  if (!canCreate.value) return

  creating.value = true
  loadError.value = ''
  try {
    const project = await store.addProject({
      prompt: prompt.value.trim(),
      project_type: projectType.value,
    })
    await router.push({ name: 'workspace', params: { projectId: project.id } })
  } catch (error) {
    message.error(getApiErrorMessage(error))
  } finally {
    creating.value = false
  }
}

function openProject(projectId: string): void {
  void router.push({ name: 'workspace', params: { projectId } })
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('zh-CN', { month: 'short', day: 'numeric' }).format(
    new Date(value),
  )
}

function projectStatusLabel(status: string): string {
  return (
    {
      draft: '草稿',
      building: '构建中',
      ready: '已就绪',
      published: '已发布',
      failed: '构建失败',
    }[status] ?? status
  )
}

function projectStatusType(status: string): 'default' | 'info' | 'success' | 'error' {
  if (status === 'ready' || status === 'published') return 'success'
  if (status === 'building') return 'info'
  if (status === 'failed') return 'error'
  return 'default'
}
</script>

<template>
  <main class="home-shell">
    <header class="topbar">
      <a class="brand" href="/" aria-label="Atoms Demo 首页">
        <span class="brand-mark">A</span>
        <span>atoms<span class="brand-muted"> demo</span></span>
      </a>
      <div class="topbar-right">
        <span class="demo-indicator"><i></i>公开体验版</span>
      </div>
    </header>

    <section class="hero-section">
      <div class="eyebrow"><span class="sparkle">✳</span> 从想法到可运行的应用</div>
      <h1>把你的想法，<span>变成产品。</span></h1>
      <p class="hero-copy">
        描述你想构建的应用，配置模型服务后即可生成应用方案和代码，<br class="desktop-break" />
        在这里查看可交互预览、迭代并发布。
      </p>

      <NCard class="prompt-card" :bordered="false">
        <NInput
          v-model:value="prompt"
          class="prompt-input"
          type="textarea"
          :autosize="{ minRows: 3, maxRows: 6 }"
          maxlength="3000"
          show-count
          placeholder="描述你想构建什么，例如：一个帮助独立设计师管理客户预约和项目进度的工作台……"
          aria-label="描述要构建的应用"
        />
        <div class="prompt-controls">
          <NSelect
            v-model:value="projectType"
            class="type-select"
            :options="projectTypeOptions"
            aria-label="应用类型"
          />
          <NButton
            type="primary"
            size="large"
            :disabled="!canCreate"
            :loading="creating"
            @click="handleCreate"
          >
            下一步：选择模型 <span class="button-arrow">↗</span>
          </NButton>
        </div>
      </NCard>
      <p class="prompt-hint">无需登录 · 项目保存在此 Demo 实例中 · 请勿输入敏感数据</p>

      <NAlert
        v-if="modelConfigured === false"
        class="api-alert"
        type="warning"
        :show-icon="false"
      >
        还没有可用模型。项目仍可创建和保存；请在 backend/.env 按 backend/.env.example 配置至少一个模型档案并重启后端，再到工作区选择各 Agent 使用的模型。远程服务需要 API Key，本机 Ollama 可留空。
      </NAlert>
      <NAlert v-if="loadError" class="api-alert" type="warning" :show-icon="false">
        {{ loadError }}
      </NAlert>
    </section>

    <section class="projects-section">
      <div class="section-heading">
        <div>
          <div class="section-kicker">WORKSPACE</div>
          <h2>最近的项目</h2>
        </div>
        <span class="project-count">{{ store.projects.length }} 个项目</span>
      </div>

      <NSpin :show="store.loading">
        <div v-if="store.projects.length" class="project-grid">
          <NCard
            v-for="project in store.projects"
            :key="project.id"
            class="project-card"
            :bordered="false"
            hoverable
            @click="openProject(project.id)"
          >
            <div class="project-card-top">
              <span class="project-icon">{{ project.name.slice(0, 1).toUpperCase() }}</span>
              <NTag size="small" :bordered="false" :type="projectStatusType(project.status)">
                {{ projectStatusLabel(project.status) }}
              </NTag>
            </div>
            <h3>{{ project.name }}</h3>
            <div class="project-card-bottom">
              <span>{{ project.project_type.replace('_', ' ') }}</span>
              <span>{{ formatDate(project.updated_at) }}</span>
            </div>
          </NCard>
        </div>
        <div v-else-if="!store.loading" class="empty-projects">
          <div class="empty-mark">✳</div>
          <p>你的第一个项目，将从一个想法开始。</p>
        </div>
      </NSpin>
    </section>

    <footer class="home-footer">
      <span>AI 驱动的应用构建 Demo</span>
      <span>AI 生成需要配置服务端模型；生成源码不会在服务器执行</span>
    </footer>
  </main>
</template>
