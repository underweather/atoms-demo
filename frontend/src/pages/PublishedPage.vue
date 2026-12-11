<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { NAlert, NSpin } from 'naive-ui'
import AppPreview from '../components/AppPreview.vue'
import { getApiErrorMessage } from '../api/client'
import { fetchPublishedApp } from '../api/projects'
import type { PublishedApp } from '../types/project'

const route = useRoute()
const app = ref<PublishedApp | null>(null)
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    app.value = await fetchPublishedApp(String(route.params.projectId))
  } catch (requestError) {
    error.value = getApiErrorMessage(requestError)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="published-shell">
    <header class="published-topbar">
      <a class="brand" href="/">
        <span class="brand-mark">A</span>
        <span>atoms<span class="brand-muted"> demo</span></span>
      </a>
      <span v-if="app" class="published-project-name">{{ app.project_name }} · 已发布版本 {{ app.version_number }}</span>
    </header>
    <NSpin :show="loading">
      <NAlert v-if="error" class="published-error" type="warning" title="应用暂不可用">
        {{ error }}
      </NAlert>
      <AppPreview
        v-else-if="app"
        :spec="app.app_spec"
        :persistence-key="`${app.project_id}:${app.version_number}`"
        :project-id="app.project_id"
        :version-id="app.version_id"
        :initial-todo-items="app.preview_state?.todo_items"
      />
    </NSpin>
  </main>
</template>
