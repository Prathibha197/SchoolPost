import type {
  EmailSource,
  HouseholdSettings,
  ItemType,
  ParentAccount,
  PriorityGroup,
  ReviewReason,
  SchoolItem,
} from './types'

export function toIsoDate(base: Date, offsetDays = 0): string {
  const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() + offsetDays)
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function parseIsoDate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function daysBetween(fromIso: string, toIso: string): number {
  const a = parseIsoDate(fromIso)
  const b = parseIsoDate(toIso)
  return Math.round((b.getTime() - a.getTime()) / 86_400_000)
}

/**
 * Priority is always calculated deterministically in code (never by the LLM):
 * - Overdue: due_date < today
 * - Due soon: due_date within 0..3 days from today
 * - Upcoming: due_date > 3 days from today
 */
export function calculatePriority(
  dueDate: string | null,
  todayIso: string,
): PriorityGroup | null {
  if (!dueDate) return null
  const diff = daysBetween(todayIso, dueDate)
  if (diff < 0) return 'Overdue'
  if (diff <= 3) return 'Due soon'
  return 'Upcoming'
}

export function itemMatchesGrade(item: SchoolItem, childGrade: string): boolean {
  if (item.grades.includes('All') || item.grades.includes(childGrade)) return true
  // Items with unclear grade are surfaced for review instead of being silently hidden
  if (item.grades.length === 0 && item.needs_review) return true
  return false
}

export function senderMatchesConfig(senderEmail: string, configured: string[]): boolean {
  if (!configured.length) return false
  const lower = senderEmail.toLowerCase()
  return configured.some(rule => {
    const clean = rule.trim().toLowerCase()
    return clean.includes('@') ? lower === clean : lower.endsWith(`@${clean}`)
  })
}

export function formatIsoShort(iso: string): string {
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' }).format(
    parseIsoDate(iso),
  )
}

export function formatIsoLong(iso: string): string {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  }).format(parseIsoDate(iso))
}

export function formatTime12h(time24: string | null): string | null {
  if (!time24) return null
  const [hStr, mStr] = time24.split(':')
  const h = Number(hStr)
  const m = Number(mStr)
  if (Number.isNaN(h) || Number.isNaN(m)) return time24
  const period = h >= 12 ? 'PM' : 'AM'
  const hour12 = h % 12 === 0 ? 12 : h % 12
  return `${hour12}:${String(m).padStart(2, '0')} ${period}`
}

export const ITEM_TYPE_META: Record<
  ItemType,
  { label: string; badge: string; iconBg: string }
> = {
  parent_action: {
    label: 'Parent action',
    badge: 'bg-[#def2ff] text-[#225878]',
    iconBg: 'bg-[#def2ff] text-[#225878]',
  },
  homework: {
    label: 'Homework',
    badge: 'bg-[#fff0bf] text-[#6d4c0b]',
    iconBg: 'bg-[#fff0bf] text-[#6d4c0b]',
  },
  test: {
    label: 'Test / Quiz',
    badge: 'bg-[#ffe6ec] text-[#862f53]',
    iconBg: 'bg-[#ffe6ec] text-[#862f53]',
  },
  project: {
    label: 'Project',
    badge: 'bg-lavender text-grape-dark',
    iconBg: 'bg-lavender text-grape-dark',
  },
  event: {
    label: 'School event',
    badge: 'bg-[#dff7ed] text-[#235944]',
    iconBg: 'bg-[#dff7ed] text-[#235944]',
  },
}

export const REVIEW_REASON_LABELS: Record<ReviewReason, { label: string; hint: string }> = {
  missing_date: {
    label: 'Date not specified',
    hint: 'The email did not include a firm due date. Add a date once announced or dismiss.',
  },
  unclear_grade: {
    label: 'Grade unclear',
    hint: 'No grade level was named in this email, so SchoolPost kept it visible for your review.',
  },
  image_or_link_only: {
    label: 'Details in image or link',
    hint: 'Important details live inside an attached flyer or linked page that could not be read automatically.',
  },
}

export const DEFAULT_SETTINGS: HouseholdSettings = {
  school_name: 'Maple Grove Elementary',
  child_grade: '2',
  school_timezone: 'America/Chicago',
  parent_timezone: 'America/Chicago',
  reminder_enabled: true,
  reminder_time: '18:00',
  senders: ['maplegrove-school.example', 'newsletter@maplegrove-school.example'],
}

export const SAMPLE_PARENTS: ParentAccount[] = [
  {
    id: 'parent-1',
    name: 'Maya Patel (You)',
    email: 'maya.patel@example.com',
    connected: false,
    last_synced_at: null,
  },
  {
    id: 'parent-2',
    name: 'Alex Patel (Co-parent)',
    email: 'alex.patel@example.com',
    connected: true,
    last_synced_at: 'Today, 7:45 AM',
  },
]

export const TIMEZONE_OPTIONS = [
  { value: 'America/Chicago', label: 'Central (America/Chicago)' },
  { value: 'America/New_York', label: 'Eastern (America/New_York)' },
  { value: 'America/Denver', label: 'Mountain (America/Denver)' },
  { value: 'America/Los_Angeles', label: 'Pacific (America/Los_Angeles)' },
  { value: 'UTC', label: 'UTC' },
]

export function buildSampleItems(today: Date): SchoolItem[] {
  const d = (offset: number) => toIsoDate(today, offset)
  return [
    {
      id: 'item-1',
      title: 'Science museum field trip permission slip',
      type: 'parent_action',
      due_date: d(-2),
      due_time: '08:15',
      event_end_date: null,
      grades: ['2'],
      action_needed:
        'Sign the green permission slip and return it in your child’s take-home folder.',
      link: null,
      status: 'open',
      needs_review: false,
      review_reason: null,
      source_message_id: 'msg-sample-001',
      source_quote:
        'Second graders visit the Science Museum next week. Please sign and return the permission slip to Ms. Rivera before morning bell.',
      email_sent_date: d(-8),
      email_subject: 'Second-grade field trip: permission forms due',
      sender: 'office@maplegrove-school.example',
    },
    {
      id: 'item-2',
      title: 'Unit 4 fractions practice packet',
      type: 'homework',
      due_date: d(1),
      due_time: '08:30',
      event_end_date: null,
      grades: ['2'],
      action_needed: 'Complete pages 12–14 in the math folder and pack for tomorrow morning.',
      link: null,
      status: 'open',
      needs_review: false,
      review_reason: null,
      source_message_id: 'msg-sample-002',
      source_quote:
        'Homework reminder: Grade 2 students should finish the Unit 4 fractions packet (pages 12–14) and turn it in at 8:30 AM.',
      email_sent_date: d(-2),
      email_subject: 'Grade 2 weekly classroom note',
      sender: 'ms.rivera@maplegrove-school.example',
    },
    {
      id: 'item-3',
      title: 'Weekly spelling & vocabulary quiz',
      type: 'test',
      due_date: d(2),
      due_time: '09:00',
      event_end_date: null,
      grades: ['2'],
      action_needed: 'Review List 9 spelling words and five vocabulary definitions at home.',
      link: null,
      status: 'open',
      needs_review: false,
      review_reason: null,
      source_message_id: 'msg-sample-002',
      source_quote:
        'Our List 9 spelling and vocabulary quiz will take place Thursday morning at 9:00 AM.',
      email_sent_date: d(-2),
      email_subject: 'Grade 2 weekly classroom note',
      sender: 'ms.rivera@maplegrove-school.example',
    },
    {
      id: 'item-4',
      title: 'Scholastic Book Fair wishlist & browsing',
      type: 'event',
      due_date: d(3),
      due_time: '08:00',
      event_end_date: d(6),
      grades: ['All'],
      action_needed:
        'Have your child bring their completed book fair wishlist to the school library during their class visit.',
      link: 'https://maplegrove-school.example/book-fair',
      status: 'open',
      needs_review: false,
      review_reason: null,
      source_message_id: 'msg-sample-003',
      source_quote:
        'The Book Fair runs four days in the library! Students preview books on day one and may bring wishlists or eWallet passes.',
      email_sent_date: d(-4),
      email_subject: 'Book Fair week in the library',
      sender: 'newsletter@maplegrove-school.example',
    },
    {
      id: 'item-5',
      title: 'School Spelling Bee',
      type: 'event',
      due_date: d(8),
      due_time: '18:00',
      event_end_date: null,
      grades: ['2', '3', '4', '5'],
      action_needed:
        'Students participating should check in at the library 15 minutes before the 6:00 PM start.',
      link: null,
      status: 'open',
      needs_review: false,
      review_reason: null,
      source_message_id: 'msg-sample-005',
      source_quote:
        'Update: Our School Spelling Bee has moved from TBD to next week at 6:00 PM in the main library.',
      email_sent_date: d(-1),
      email_subject: 'Update: Spelling Bee date confirmed',
      sender: 'office@maplegrove-school.example',
      history: [
        {
          changed_at: d(-1),
          note: 'Due date updated from TBD to firm evening date/time from newer office email.',
          source_message_id: 'msg-sample-004',
          source_subject: 'Save the date: Spelling Bee (Date TBD)',
        },
      ],
    },
    {
      id: 'item-6',
      title: 'Family STEM & Activity Night',
      type: 'event',
      due_date: d(11),
      due_time: '17:30',
      event_end_date: null,
      grades: ['All'],
      action_needed:
        'Join the school community in the gym for hands-on science stations and math games.',
      link: 'https://maplegrove-school.example/stem-night',
      status: 'open',
      needs_review: false,
      review_reason: null,
      source_message_id: 'msg-sample-006',
      source_quote:
        'All Maple Grove families are invited to STEM Night from 5:30 PM to 7:30 PM in the gymnasium.',
      email_sent_date: d(-5),
      email_subject: 'Save the date: Family STEM Night',
      sender: 'newsletter@maplegrove-school.example',
    },
    {
      id: 'item-7',
      title: 'Spring Picture Day retakes',
      type: 'event',
      due_date: null,
      due_time: null,
      event_end_date: null,
      grades: ['All'],
      action_needed: 'Watch for the exact retake date before sending your child in uniform.',
      link: null,
      status: 'open',
      needs_review: true,
      review_reason: 'missing_date',
      source_message_id: 'msg-sample-007',
      source_quote:
        'Spring Picture Day retakes are coming up later this month — exact date TBD once the photographer confirms.',
      email_sent_date: d(-3),
      email_subject: 'Picture retakes & lost-and-found reminder',
      sender: 'office@maplegrove-school.example',
    },
    {
      id: 'item-8',
      title: 'Music & choir instrument fitting',
      type: 'parent_action',
      due_date: d(5),
      due_time: '15:30',
      event_end_date: null,
      grades: [],
      action_needed:
        'Check if your child’s grade is included and confirm whether you plan to attend.',
      link: null,
      status: 'open',
      needs_review: true,
      review_reason: 'unclear_grade',
      source_message_id: 'msg-sample-008',
      source_quote:
        'After-school instrument fitting will be held in Room 104 at 3:30 PM. Interested students should stop by with a parent.',
      email_sent_date: d(-2),
      email_subject: 'Music program fitting session',
      sender: 'newsletter@maplegrove-school.example',
    },
    {
      id: 'item-9',
      title: 'Cafeteria allergen & hot lunch form',
      type: 'parent_action',
      due_date: d(4),
      due_time: null,
      event_end_date: null,
      grades: ['All'],
      action_needed:
        'Open the linked flyer to view full menu changes and submit any updated allergen preferences.',
      link: 'https://maplegrove-school.example/lunch-flyer',
      status: 'open',
      needs_review: true,
      review_reason: 'image_or_link_only',
      source_message_id: 'msg-sample-009',
      source_quote:
        'See the attached flyer image and online lunch portal for updated menu selections and deadline details.',
      email_sent_date: d(-1),
      email_subject: 'Updated cafeteria flyer & lunch menu',
      sender: 'office@maplegrove-school.example',
    },
  ]
}

export function buildPolicySources(today: Date): EmailSource[] {
  const d = (offset: number) => toIsoDate(today, offset)
  return [
    {
      id: 'policy-dress-code',
      source_message_id: 'msg-sample-010',
      subject: 'Friday spirit wear guidelines',
      sender: 'newsletter@maplegrove-school.example',
      email_sent_date: d(-6),
      summary:
        'On Fridays, students may wear a Maple Grove spirit shirt with blue or black jeans without rips or holes. Closed-toe shoes are still required for PE and recess.',
      source_quote:
        'Fridays are Spirit Wear Days: students may wear a Maple Grove shirt with neat, hole-free jeans and closed-toe sneakers.',
    },
    {
      id: 'policy-carline',
      source_message_id: 'msg-sample-011',
      subject: 'Morning drop-off & carline reminders',
      sender: 'office@maplegrove-school.example',
      email_sent_date: d(-7),
      summary:
        'Doors open at 7:40 AM and the tardy bell rings at 8:05 AM. Please pull all the way forward in the East Carline before letting students exit.',
      source_quote:
        'Morning drop-off begins at 7:40 AM in the East Carline; students must be in their classrooms by 8:05 AM.',
    },
  ]
}

export const SUGGESTED_PROMPTS = [
  'What’s due this week?',
  'When is the Spelling Bee?',
  'What can my child wear on Fridays?',
  'What time does morning drop-off open?',
  'What is the summer camp bus fee?',
]
