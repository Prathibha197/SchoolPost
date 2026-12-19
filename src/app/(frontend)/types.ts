export type ItemType = 'homework' | 'test' | 'project' | 'event' | 'parent_action'

export type ItemStatus = 'open' | 'done'

export type PriorityGroup = 'Overdue' | 'Due soon' | 'Upcoming'

export type ReviewReason =
  | 'missing_date'
  | 'unclear_grade'
  | 'image_or_link_only'

export interface ItemHistoryEntry {
  changed_at: string
  note: string
  previous_due_date?: string | null
  new_due_date?: string | null
  source_message_id: string
  source_subject: string
}

export interface SchoolItem {
  id: string
  title: string
  type: ItemType
  due_date: string | null
  due_time: string | null
  event_end_date: string | null
  grades: string[]
  action_needed: string
  link: string | null
  status: ItemStatus
  needs_review: boolean
  review_reason: ReviewReason | null
  source_message_id: string
  source_quote: string
  email_sent_date: string
  email_subject: string
  sender: string
  history?: ItemHistoryEntry[]
}

export interface EmailSource {
  id: string
  source_message_id: string
  subject: string
  sender: string
  email_sent_date: string
  summary: string
  source_quote: string
  link?: string | null
  due_date?: string | null
  due_time?: string | null
  event_end_date?: string | null
  history?: ItemHistoryEntry[]
}

export interface ChatHistoryNote {
  source_message_id: string
  subject: string
  email_sent_date: string
  note: string
}

export interface ChatTurn {
  question: string
  answer: string
  refused?: boolean
  error?: boolean
  tools_used?: string[]
  routing_mode?: string
  sources: EmailSource[]
  history?: ChatHistoryNote[]
}

export interface ParentAccount {
  id: string
  name: string
  email: string
  connected: boolean
  auth_expired?: boolean
  last_synced_at: string | null
}

export interface HouseholdSettings {
  household_id?: string
  school_name: string
  child_grade: string
  school_timezone: string
  parent_timezone: string
  reminder_enabled: boolean
  reminder_time: string
  senders: string[]
}

export interface ReminderDigest {
  household_id: string
  enabled: boolean
  scheduled_time: string
  timezone: string
  overdue_count: number
  due_soon_count: number
  needs_review_count: number
  summary_text: string
}

export interface ReminderDeliveryRecord {
  id: string
  household_id: string
  local_date: string
  channel: 'web_push' | 'email_smtp' | 'email_outbox_local'
  status: string
  push_title?: string | null
  push_body?: string | null
  summary_text: string
  created_at: string
}

export interface BackendEmail {
  id: string
  source_message_id: string
  sender: string
  subject: string
  email_sent_date: string
  clean_text: string
  links: string[]
}
