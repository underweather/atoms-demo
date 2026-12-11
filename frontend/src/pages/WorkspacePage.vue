<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NAlert,
  NButton,
  NInput,
  NSelect,
  NSpin,
  NTag,
  useMessage,
} from 'naive-ui'
import AppPreview from '../components/AppPreview.vue'
import { getApiErrorMessage } from '../api/client'
import {
  fetchAvailableModels,
  fetchGeneratedFiles,
  fetchProject,
  fetchProjectTasks,
  fetchProjectVersions,
  fetchTask,
  publishProject,
  retryTask,
  sendProjectMessage,
  startBuild,
} from '../api/projects'
import type {
  AgentKey,
  AgentModels,
  AppSpec,
  BuildTask,
  GeneratedFile,
  ModelProfile,
  ProjectDetail,
  ProjectVersion,
} from '../types/project'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const project = ref<ProjectDetail | null>(null)
const tasks = ref<BuildTask[]>([])
const versions = ref<ProjectVersion[]>([])
const generatedFiles = ref<GeneratedFile[]>([])
const appSpec = ref<AppSpec | null>(null)
const modelProfiles = ref<ModelProfile[]>([])
const agentModels = ref<AgentModels>({
  mike: '',
  emma: '',
  bob: '',
  alex: '',
})
const modelLoadError = ref('')
const selectedVersionId = ref('')
const prompt = ref('')
const loading = ref(true)
const sending = ref(false)
const publishing = ref(false)
const error = ref('')
const sourceError = ref('')
const publishedUrl = ref('')
const showSource = ref(false)
let pollTimer: number | undefined

const projectId = computed(() => String(route.params.projectId ?? ''))
const currentTask = computed(() => tasks.value[0] ?? null)
const taskActive = computed(
  () => currentTask.value?.status === 'queued' || currentTask.value?.status === 'running',
)
const versionOptions = computed(() =>
  versions.value.map((version) => ({
    label: `版本 ${version.version_number}${version.published_at ? ' · 已发布' : ''}`,
    value: version.id,
  })),
)
const agentOptions: { key: AgentKey; label: string }[] = [
  { key: 'mike', label: 'Mike · 团队负责人' },
  { key: 'emma', label: 'Emma · 产品经理' },
  { key: 'bob', label: 'Bob · 架构师' },
  { key: 'alex', label: 'Alex · 工程师' },
]
const modelOptions = computed(() =>
  modelProfiles.value.map((profile) => ({
    label: `${profile.name} · ${profile.provider}`,
    value: profile.id,
  })),
)
const canRunWithSelectedModels = computed(() =>
  agentOptions.every((agent) => Boolean(agentModels.value[agent.key])),
)

watch(
  projectId,
  async (id) => {
    if (!id) return
    clearPoll()
    loading.value = true
    error.value = ''
    project.value = null
    tasks.value = []
    versions.value = []
    generatedFiles.value = []
    appSpec.value = null
    modelProfiles.value = []
    modelLoadError.value = ''
    selectedVersionId.value = ''
    publishedUrl.value = ''
    try {
      project.value = await fetchProject(id)
      const [modelsResult, tasksResult, versionsResult] = await Promise.allSettled([
        fetchAvailableModels(),
        fetchProjectTasks(id),
        fetchProjectVersions(id),
      ])
      if (modelsResult.status === 'fulfilled') {
        modelProfiles.value = modelsResult.value
      } else {
        modelLoadError.value = getApiErrorMessage(modelsResult.reason)
      }
      if (tasksResult.status === 'rejected') throw tasksResult.reason
      if (versionsResult.status === 'rejected') throw versionsResult.reason
      tasks.value = tasksResult.value
      versions.value = versionsResult.value
      initializeAgentModels()

      if (versions.value.length) {
        await selectVersion(versions.value[0].id)
      } else if (project.value.app_spec) {
        appSpec.value = project.value.app_spec
      }

      if (currentTask.value && isActive(currentTask.value)) {
        schedulePoll(currentTask.value.id)
      } else if (currentTask.value) {
        await refreshProjectData(id)
      }
    } catch (requestError) {
      error.value = getApiErrorMessage(requestError)
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)

onUnmounted(clearPoll)

function isActive(task: BuildTask): boolean {
  return task.status === 'queued' || task.status === 'running'
}

function initializeAgentModels(): void {
  const availableIds = new Set(modelProfiles.value.map((profile) => profile.id))
  const previous = tasks.value.find((task) =>
    agentOptions.every((agent) => task.agent_models[agent.key]),
  )
  const fallback = modelProfiles.value[0]?.id ?? ''
  agentModels.value = {
    mike: previous?.agent_models.mike && availableIds.has(previous.agent_models.mike)
      ? previous.agent_models.mike
      : fallback,
    emma: previous?.agent_models.emma && availableIds.has(previous.agent_models.emma)
      ? previous.agent_models.emma
      : fallback,
    bob: previous?.agent_models.bob && availableIds.has(previous.agent_models.bob)
      ? previous.agent_models.bob
      : fallback,
    alex: previous?.agent_models.alex && availableIds.has(previous.agent_models.alex)
      ? previous.agent_models.alex
      : fallback,
  }
}

function clearPoll(): void {
  if (pollTimer !== undefined) {
    window.clearTimeout(pollTimer)
    pollTimer = undefined
  }
}

function schedulePoll(taskId: string): void {
  clearPoll()
  pollTimer = window.setTimeout(async () => {
    try {
      const updated = await fetchTask(taskId)
      if (updated.project_id !== projectId.value) return
      tasks.value = [updated, ...tasks.value.filter((task) => task.id !== updated.id)]
      if (isActive(updated)) {
        schedulePoll(taskId)
      } else {
        await refreshProjectData(updated.project_id)
        if (updated.status === 'completed') {
          message.success('应用生成完成。')
        }
      }
    } catch (requestError) {
      error.value = getApiErrorMessage(requestError)
    }
  }, 1500)
}

async function refreshProjectData(id: string): Promise<void> {
  const [updatedProject, updatedVersions] = await Promise.all([
    fetchProject(id),
    fetchProjectVersions(id),
  ])
  project.value = updatedProject
  versions.value = updatedVersions
  if (updatedVersions.length) {
    await selectVersion(updatedVersions[0].id)
  } else if (updatedProject.app_spec) {
    appSpec.value = updatedProject.app_spec
  }
}

async function selectVersion(versionId: string): Promise<void> {
  selectedVersionId.value = versionId
  const selected = versions.value.find((version) => version.id === versionId)
  if (selected) appSpec.value = selected.app_spec
  try {
    generatedFiles.value = await fetchGeneratedFiles(projectId.value, versionId)
    sourceError.value = ''
  } catch (requestError) {
    sourceError.value = getApiErrorMessage(requestError)
  }
}

async function handleSend(): Promise<void> {
  const content = prompt.value.trim()
  if (!content || sending.value || taskActive.value || !canRunWithSelectedModels.value) return
  sending.value = true
  error.value = ''
  try {
    const task = await sendProjectMessage(projectId.value, content, agentModels.value)
    tasks.value = [task, ...tasks.value]
    project.value = await fetchProject(projectId.value)
    prompt.value = ''
    schedulePoll(task.id)
  } catch (requestError) {
    message.error(getApiErrorMessage(requestError))
  } finally {
    sending.value = false
  }
}

async function handleRetry(): Promise<void> {
  if (!currentTask.value || taskActive.value || !canRunWithSelectedModels.value) return
  sending.value = true
  error.value = ''
  try {
    const task = await retryTask(currentTask.value.id, agentModels.value)
    tasks.value = [task, ...tasks.value]
    schedulePoll(task.id)
  } catch (requestError) {
    message.error(getApiErrorMessage(requestError))
  } finally {
    sending.value = false
  }
}

async function handleStartBuild(): Promise<void> {
  if (sending.value || taskActive.value || !canRunWithSelectedModels.value) return
  sending.value = true
  error.value = ''
  try {
    const task = await startBuild(projectId.value, agentModels.value)
    tasks.value = [task, ...tasks.value]
    schedulePoll(task.id)
  } catch (requestError) {
    message.error(getApiErrorMessage(requestError))
  } finally {
    sending.value = false
  }
}

async function handlePublish(): Promise<void> {
  if (!appSpec.value || taskActive.value || publishing.value) return
  publishing.value = true
  try {
    const result = await publishProject(projectId.value)
    publishedUrl.value = window.location.origin + result.url
    message.success(`版本 ${result.version_number} 已发布。`)
    await refreshProjectData(projectId.value)
  } catch (requestError) {
    message.error(getApiErrorMessage(requestError))
  } finally {
    publishing.value = false
  }
}

function downloadSource(): void {
  if (!project.value) return
  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
  window.location.assign(`${baseUrl}/projects/${project.value.id}/export`)
}

function taskStatusLabel(status: string): string {
  return (
    { queued: '排队中', running: '生成中', completed: '已完成', failed: '失败' }[status] ??
    status
  )
}

function statusType(status: string): 'default' | 'info' | 'success' | 'error' | 'warning' {
  if (status === 'completed' || status === 'ready' || status === 'published') return 'success'
  if (status === 'running' || status === 'building') return 'info'
  if (status === 'failed') return 'error'
  return 'default'
}

function agentName(key: string): string {
  return (
    { mike: 'Mike · 团队负责人', emma: 'Emma · 产品经理', bob: 'Bob · 架构师', alex: 'Alex · 工程师' }[
      key
    ] ?? key
  )
}

</script>

<template>
  <main class="workspace-shell">
    <header class="workspace-topbar">
      <button class="brand brand-button" type="button" @click="router.push('/')">
        <span class="brand-mark">A</span>
        <span>atoms<span class="brand-muted"> demo</span></span>
      </button>
      <div v-if="project" class="workspace-title">
        <span>{{ project.name }}</span>
        <NTag size="small" :bordered="false" :type="statusType(project.status)">
          {{ project.status === 'published' ? '已发布' : project.status === 'ready' ? '已就绪' : '项目草稿' }}
        </NTag>
      </div>
      <NButton quaternary @click="router.push('/')">返回项目列表</NButton>
    </header>

    <NSpin :show="loading">
      <NAlert v-if="error && !project" class="workspace-alert" type="error" :title="error">
        请返回项目列表后重试。
      </NAlert>

      <section v-else-if="project" class="workspace-layout">
        <aside class="conversation-panel">
          <div class="panel-heading">
            <div class="section-kicker">PROJECT CHAT</div>
            <h1>构建对话</h1>
          </div>

          <NAlert
            v-if="!modelProfiles.length"
            class="workspace-inline-alert"
            type="warning"
            :show-icon="false"
          >
            {{ modelLoadError || '当前没有已配置模型。请按 backend/.env.example 配置至少一个模型档案并重启后端。' }}
          </NAlert>

          <section class="model-assignment">
            <div class="model-assignment-heading">
              <strong>Agent 模型分配</strong>
              <span>仅显示已配置模型</span>
            </div>
            <label v-for="agent in agentOptions" :key="agent.key" class="model-assignment-row">
              <span>{{ agent.label }}</span>
              <NSelect
                v-model:value="agentModels[agent.key]"
                size="small"
                :options="modelOptions"
                :disabled="taskActive || modelProfiles.length === 0"
                :placeholder="modelProfiles.length ? '选择模型' : '暂无可用模型'"
                :aria-label="`${agent.label}使用的模型`"
              />
            </label>
          </section>

          <NAlert
            v-if="error"
            class="workspace-inline-alert"
            type="error"
            :show-icon="false"
            closable
            @close="error = ''"
          >
            {{ error }}
          </NAlert>
          <NAlert
            v-if="currentTask?.status === 'failed'"
            class="workspace-inline-alert"
            type="error"
            title="本次构建未完成"
          >
            {{ currentTask.error_message || '请检查配置后重试。' }}
            <NButton
              size="small"
              :disabled="taskActive || !canRunWithSelectedModels"
              :loading="sending"
              @click="handleRetry"
            >
              重试本次构建
            </NButton>
          </NAlert>

          <div class="conversation-content">
            <div
              v-for="item in project.messages"
              :key="item.id"
              :class="item.role === 'user' ? 'message-user' : 'message-agent'"
            >
              <template v-if="item.role === 'user'">
                <p>{{ item.content }}</p>
              </template>
              <template v-else>
                <span class="agent-avatar">{{ item.role === 'system' ? '!' : 'A' }}</span>
                <div>
                  <strong>{{ item.role === 'system' ? '系统状态' : agentName(item.agent_key || '') }}</strong>
                  <p>{{ item.content }}</p>
                </div>
              </template>
            </div>

            <section v-if="currentTask" class="activity-panel">
              <div class="activity-heading">
                <strong>构建进度</strong>
                <NTag size="small" :bordered="false" :type="statusType(currentTask.status)">
                  {{ taskStatusLabel(currentTask.status) }}
                </NTag>
              </div>
              <article
                v-for="activity in currentTask.activities"
                :key="activity.id"
                class="activity-item"
                :class="`activity-${activity.status}`"
              >
                <span class="activity-marker">{{ activity.status === 'completed' ? '✓' : activity.status === 'failed' ? '!' : activity.sequence }}</span>
                <div>
                  <strong>{{ agentName(activity.agent_key) }}</strong>
                  <p>{{ activity.title }}<span v-if="activity.detail"> · {{ activity.detail }}</span></p>
                </div>
              </article>
            </section>
          </div>

          <div class="chat-composer">
            <NInput
              v-model:value="prompt"
              type="textarea"
              :autosize="{ minRows: 2, maxRows: 5 }"
              maxlength="3000"
              show-count
              :disabled="taskActive || sending"
              :placeholder="
                !currentTask && !project.app_spec
                  ? '可在这里补充需求，然后开始构建……'
                  : '继续描述你想修改的内容……'
              "
              aria-label="输入修改需求"
              @keydown.ctrl.enter="handleSend"
            />
            <NButton
              v-if="!currentTask && !project.app_spec"
              class="chat-send"
              type="primary"
              :disabled="!canRunWithSelectedModels || taskActive"
              :loading="sending"
              @click="handleStartBuild"
            >
              开始构建
            </NButton>
            <NButton
              v-else
              class="chat-send"
              type="primary"
              :disabled="!prompt.trim() || taskActive || !canRunWithSelectedModels"
              :loading="sending"
              @click="handleSend"
            >
              {{ taskActive ? '生成进行中' : '发送需求' }}
            </NButton>
          </div>
        </aside>

        <section class="preview-panel">
          <div class="preview-toolbar">
            <div>
              <div class="section-kicker">APP PREVIEW</div>
              <h2>应用预览</h2>
            </div>
            <div class="preview-actions">
              <NTag :bordered="false" :type="statusType(currentTask?.status ?? project.status)">
                {{ currentTask ? taskStatusLabel(currentTask.status) : project.status === 'ready' || project.status === 'published' ? '已就绪' : '等待生成' }}
              </NTag>
              <NButton
                type="primary"
                :disabled="!appSpec || taskActive"
                :loading="publishing"
                @click="handlePublish"
              >
                {{ project.published_version_id ? '更新发布' : '发布应用' }}
              </NButton>
            </div>
          </div>

          <div v-if="versions.length" class="version-toolbar">
            <NSelect
              v-model:value="selectedVersionId"
              class="version-select"
              :options="versionOptions"
              aria-label="选择应用版本"
              @update:value="selectVersion"
            />
            <NButton quaternary @click="showSource = !showSource">
              {{ showSource ? '查看预览' : '查看源码' }}
            </NButton>
            <NButton quaternary @click="downloadSource">导出源码 ZIP</NButton>
          </div>

          <div v-if="publishedUrl" class="published-link">
            已发布：<a :href="publishedUrl" target="_blank" rel="noopener noreferrer">{{ publishedUrl }}</a>
          </div>

          <div
            class="preview-canvas"
            :class="{
              'preview-code-canvas': showSource,
              'preview-app-canvas': appSpec && !showSource,
            }"
          >
            <AppPreview
              v-if="appSpec && !showSource"
              :spec="appSpec"
              :persistence-key="`${projectId}:${selectedVersionId}`"
              :project-id="projectId"
              :version-id="selectedVersionId"
            />
            <div v-else-if="showSource && generatedFiles.length" class="source-viewer">
              <div v-for="file in generatedFiles" :key="file.id" class="source-file">
                <div class="source-file-name">{{ file.path }}</div>
                <pre><code>{{ file.content }}</code></pre>
              </div>
            </div>
            <NAlert
              v-else-if="showSource && sourceError"
              type="error"
              :show-icon="false"
            >
              {{ sourceError }}
            </NAlert>
            <div v-else class="preview-empty">
              <div class="preview-orbit"><span>✳</span></div>
              <h3>{{ currentTask?.status === 'failed' ? '生成没有成功' : '应用预览将在这里呈现' }}</h3>
              <p>
                {{
                  currentTask?.status === 'failed'
                    ? currentTask.error_message
                    : taskActive
                      ? '工作流正在执行，进度会显示在左侧。'
                      : '提交需求后，系统会调用已配置的模型生成应用规格和可交互预览。'
                }}
              </p>
              <div class="preview-steps">
                <span><i>01</i>需求分析</span>
                <span><i>02</i>生成应用</span>
                <span><i>03</i>在线预览</span>
              </div>
            </div>
          </div>
          <div class="preview-footnote">
            {{ versions.find((version) => version.id === selectedVersionId)?.summary || '预览只渲染受控应用规格；生成源码仅供查看和导出，不会在服务器执行。' }}
          </div>
        </section>
      </section>
    </NSpin>
  </main>
</template>
