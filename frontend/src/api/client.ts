import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
  timeout: 15_000,
  withCredentials: import.meta.env.VITE_ADMIN_AUTH_ENABLED === 'true',
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (
      import.meta.env.VITE_ADMIN_AUTH_ENABLED === 'true' &&
      axios.isAxiosError(error) &&
      error.response?.status === 401 &&
      !window.location.pathname.startsWith('/login')
    ) {
      sessionStorage.removeItem('atoms-admin-authenticated')
      window.location.assign('/login')
    }
    return Promise.reject(error)
  },
)

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'object' && detail !== null && 'message' in detail) {
      return String(detail.message)
    }
    if (typeof detail === 'string') return detail
    if (!error.response) return '无法连接后端服务，请确认 FastAPI 已启动。'
    return `请求失败（${error.response.status}）`
  }
  return error instanceof Error ? error.message : '发生未知错误'
}

export default api
