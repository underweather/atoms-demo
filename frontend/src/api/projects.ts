import api from './client'
import type {
  BuildTask,
  AgentModels,
  CreateProjectRequest,
  GeneratedFile,
  ProjectDetail,
  ProjectSummary,
  ProjectVersion,
  PublishedApp,
  ModelProfile,
  PreviewState,
} from '../types/project'

export async function fetchAvailableModels(): Promise<ModelProfile[]> {
  const { data } = await api.get<ModelProfile[]>('/models')
  return data
}

export async function fetchProjects(): Promise<ProjectSummary[]> {
  const { data } = await api.get<ProjectSummary[]>('/projects')
  return data
}

export async function fetchProject(projectId: string): Promise<ProjectDetail> {
  const { data } = await api.get<ProjectDetail>(`/projects/${projectId}`)
  return data
}

export async function createProject(input: CreateProjectRequest): Promise<ProjectDetail> {
  const { data } = await api.post<ProjectDetail>('/projects', input)
  return data
}

export async function startBuild(
  projectId: string,
  agentModels: AgentModels,
): Promise<BuildTask> {
  const { data } = await api.post<BuildTask>(`/projects/${projectId}/build`, {
    agent_models: agentModels,
  })
  return data
}

export async function sendProjectMessage(
  projectId: string,
  content: string,
  agentModels: AgentModels,
): Promise<BuildTask> {
  const { data } = await api.post<BuildTask>(`/projects/${projectId}/messages`, {
    content,
    agent_models: agentModels,
  })
  return data
}

export async function fetchProjectTasks(projectId: string): Promise<BuildTask[]> {
  const { data } = await api.get<BuildTask[]>(`/projects/${projectId}/tasks`)
  return data
}

export async function fetchTask(taskId: string): Promise<BuildTask> {
  const { data } = await api.get<BuildTask>(`/tasks/${taskId}`)
  return data
}

export async function retryTask(
  taskId: string,
  agentModels: AgentModels,
): Promise<BuildTask> {
  const { data } = await api.post<BuildTask>(`/tasks/${taskId}/retry`, {
    agent_models: agentModels,
  })
  return data
}

export async function fetchProjectVersions(projectId: string): Promise<ProjectVersion[]> {
  const { data } = await api.get<ProjectVersion[]>(`/projects/${projectId}/versions`)
  return data
}

export async function fetchGeneratedFiles(
  projectId: string,
  versionId?: string,
): Promise<GeneratedFile[]> {
  const { data } = await api.get<GeneratedFile[]>(`/projects/${projectId}/files`, {
    params: versionId ? { version_id: versionId } : undefined,
  })
  return data
}

export async function publishProject(
  projectId: string,
): Promise<{ status: string; version_id: string; version_number: number; url: string }> {
  const { data } = await api.post(`/projects/${projectId}/publish`)
  return data
}

export async function fetchPublishedApp(projectId: string): Promise<PublishedApp> {
  const { data } = await api.get<PublishedApp>(`/public/projects/${projectId}`)
  return data
}

export async function fetchPreviewState(
  projectId: string,
  versionId: string,
): Promise<PreviewState> {
  const { data } = await api.get<PreviewState>(`/projects/${projectId}/preview-state`, {
    params: { version_id: versionId },
  })
  return data
}

export async function updatePreviewState(
  projectId: string,
  versionId: string,
  state: PreviewState,
): Promise<PreviewState> {
  const { data } = await api.put<PreviewState>(
    `/projects/${projectId}/preview-state`,
    state,
    { params: { version_id: versionId } },
  )
  return data
}

export async function checkModelConfiguration(): Promise<{ llm_configured: boolean }> {
  const { data } = await api.get<{ llm_configured: boolean }>('/health')
  return data
}

export async function loginAdmin(password: string): Promise<void> {
  await api.post('/auth/login', { password })
}
