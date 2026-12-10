import { defineStore } from 'pinia'
import { ref } from 'vue'
import { createProject, fetchProject, fetchProjects } from '../api/projects'
import type { CreateProjectRequest, ProjectDetail, ProjectSummary } from '../types/project'

export const useProjectsStore = defineStore('projects', () => {
  const projects = ref<ProjectSummary[]>([])
  const loading = ref(false)

  async function loadProjects(): Promise<void> {
    loading.value = true
    try {
      projects.value = await fetchProjects()
    } finally {
      loading.value = false
    }
  }

  async function loadProject(projectId: string): Promise<ProjectDetail> {
    return fetchProject(projectId)
  }

  async function addProject(input: CreateProjectRequest): Promise<ProjectDetail> {
    const project = await createProject(input)
    projects.value = [project, ...projects.value.filter((item) => item.id !== project.id)]
    return project
  }

  return { projects, loading, loadProjects, loadProject, addProject }
})
