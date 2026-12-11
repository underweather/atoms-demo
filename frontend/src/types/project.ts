export type ProjectType = 'website' | 'saas' | 'dashboard' | 'internal_tool' | 'other'
export type AgentKey = 'mike' | 'emma' | 'bob' | 'alex'

export interface ModelProfile {
  id: string
  name: string
  provider: string
}

export type AgentModels = Record<AgentKey, string>

export interface ProjectSummary {
  id: string
  name: string
  project_type: ProjectType
  status: string
  created_at: string
  updated_at: string
}

export interface ProjectMessage {
  id: string
  role: 'user' | 'agent' | 'system'
  agent_key: string | null
  content: string
  created_at: string
}

export interface ProjectDetail extends ProjectSummary {
  preview_config: Record<string, unknown> | null
  app_spec: AppSpec | null
  published_version_id: string | null
  messages: ProjectMessage[]
}

export interface AppSpec {
  title: string
  description: string
  navigation: string[]
  theme: { primary_color: string }
  sections: AppSection[]
}

export interface AppSection {
  kind: 'hero' | 'metrics' | 'cards' | 'table' | 'form' | 'tabs' | 'callout'
  title: string
  description: string | null
  items: AppItem[]
  columns: string[]
  rows: string[][]
  fields: AppField[]
  tabs: AppTab[]
}

export interface AppItem {
  title: string
  description: string | null
  value: string | null
  label: string | null
}

export interface AppField {
  name: string
  label: string
  field_type: 'text' | 'email' | 'select'
  placeholder: string | null
  options: string[]
}

export interface AppTab {
  title: string
  content: string
}

export interface TaskActivity {
  id: string
  agent_key: string
  title: string
  detail: string | null
  status: 'queued' | 'running' | 'completed' | 'failed'
  sequence: number
  created_at: string
  completed_at: string | null
}

export interface BuildTask {
  id: string
  project_id: string
  prompt: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  agent_models: Partial<Record<AgentKey, string>>
  activities: TaskActivity[]
}

export interface ProjectVersion {
  id: string
  project_id: string
  version_number: number
  summary: string
  app_spec: AppSpec
  published_at: string | null
  created_at: string
}

export interface GeneratedFile {
  id: string
  version_id: string
  path: string
  content: string
  created_at: string
}

export interface PublishedApp {
  project_id: string
  project_name: string
  version_id: string
  version_number: number
  app_spec: AppSpec
  preview_state: PreviewState
}

export interface TodoItem {
  id: string
  text: string
  completed: boolean
}

export interface PreviewState {
  todo_items: TodoItem[]
}

export interface CreateProjectRequest {
  name?: string
  project_type: ProjectType
  prompt: string
}
