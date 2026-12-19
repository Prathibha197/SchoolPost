import type {
  BackendEmail,
  HouseholdSettings,
  ParentAccount,
  ReminderDeliveryRecord,
  ReminderDigest,
  SchoolItem,
} from './types'

export const DEFAULT_HOUSEHOLD_ID = 'household-demo'
const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, '') || '/backend-api'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) detail = String(data.detail)
    } catch {
      // ignore
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

export interface HealthStatus {
  status: string
  public_demo_mode?: boolean
  seeded_emails?: number
  vector_count?: number
  startup_ms?: number
}

export async function fetchHealth(timeoutMs = 8000): Promise<HealthStatus> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    return await request<HealthStatus>('/health', { signal: controller.signal })
  } finally {
    clearTimeout(timer)
  }
}

export interface SystemStatus {
  ai_mode: 'Live AI' | 'Mock AI'
  llm_provider: string
  embedding_mode?: string
  vector_backend: string
  public_demo_mode?: boolean
  chat_rate_limit_per_hour?: number
}

export function fetchSystemStatus(): Promise<SystemStatus> {
  return request('/api/status')
}

export function fetchSettings(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<HouseholdSettings> {
  return request(`/api/households/${householdId}/settings`)
}

export function saveSettings(
  settings: HouseholdSettings,
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<HouseholdSettings> {
  return request(`/api/households/${householdId}/settings`, {
    method: 'PUT',
    body: JSON.stringify({ ...settings, household_id: householdId }),
  })
}

export function fetchItems(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<SchoolItem[]> {
  return request(`/api/households/${householdId}/items`)
}

export function patchItem(
  itemId: string,
  patch: Partial<
    Pick<
      SchoolItem,
      'status' | 'due_date' | 'due_time' | 'grades' | 'needs_review' | 'review_reason'
    >
  >,
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<SchoolItem> {
  return request(`/api/households/${householdId}/items/${itemId}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  })
}

export function fetchEmails(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<BackendEmail[]> {
  return request(`/api/households/${householdId}/emails`)
}

export function fetchParents(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<ParentAccount[]> {
  return request(`/api/households/${householdId}/parents`)
}

export function startGoogleOAuth(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{ auth_url: string; state: string; scope: string }> {
  return request(`/auth/google/start?household_id=${encodeURIComponent(householdId)}`)
}

export function completeMockGoogleOAuth(
  code: string,
  state: string,
): Promise<ParentAccount> {
  return request(
    `/auth/google/callback?code=${encodeURIComponent(code)}&state=${encodeURIComponent(state)}`,
  )
}

export function syncParentGmail(
  parentId: string,
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{
  synced_emails: number
  skipped_duplicates: number
  items_affected: number
  last_synced_at: string
}> {
  return request(
    `/api/households/${householdId}/parents/${parentId}/sync`,
    { method: 'POST' },
  )
}

export function disconnectParentGmail(
  parentId: string,
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{ disconnected: boolean }> {
  return request(
    `/api/households/${householdId}/parents/${parentId}/disconnect`,
    { method: 'POST' },
  )
}

export function fetchReminderPreview(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<ReminderDigest> {
  return request(`/api/households/${householdId}/reminders/preview`)
}

export function fetchVapidPublicKey(): Promise<{
  public_key: string
  configured: boolean
}> {
  return request('/api/reminders/vapid-public-key')
}

export function subscribePush(
  sub: { endpoint: string; p256dh: string; auth: string },
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{ subscribed: boolean }> {
  return request(`/api/households/${householdId}/reminders/push-subscribe`, {
    method: 'POST',
    body: JSON.stringify(sub),
  })
}

export function sendReminderNow(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{
  sent: boolean
  skipped_reason?: string | null
  local_date: string
  deliveries: ReminderDeliveryRecord[]
}> {
  return request(`/api/households/${householdId}/reminders/send`, {
    method: 'POST',
  })
}

export function fetchReminderDeliveries(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<ReminderDeliveryRecord[]> {
  return request(`/api/households/${householdId}/reminders/deliveries`)
}

export function simulateExpiredSignIn(
  parentId: string,
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{ auth_expired: boolean }> {
  return request(
    `/api/households/${householdId}/parents/${parentId}/simulate-expired`,
    { method: 'POST' },
  )
}

export function seedDemoHousehold(
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<{ ingested_emails: number }> {
  return request(`/api/households/${householdId}/demo/seed`, {
    method: 'POST',
  })
}

export interface BackendChatSource {
  source_message_id: string
  subject: string
  sender: string
  email_sent_date: string
  source_quote: string
  due_date?: string | null
  due_time?: string | null
  link?: string | null
}

export interface BackendChatHistoryNote {
  source_message_id: string
  subject: string
  email_sent_date: string
  note: string
}

export interface BackendChatResponse {
  answer: string
  refused: boolean
  route: 'database' | 'retrieval' | 'both'
  tools_used?: string[]
  routing_mode?: string
  embedding_warning?: string | null
  sources: BackendChatSource[]
  history?: BackendChatHistoryNote[]
}

export function sendChatQuestion(
  question: string,
  householdId = DEFAULT_HOUSEHOLD_ID,
): Promise<BackendChatResponse> {
  return request(`/api/households/${householdId}/chat`, {
    method: 'POST',
    body: JSON.stringify({ question }),
  })
}
