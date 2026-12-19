'use client'

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  ApiError,
  completeMockGoogleOAuth,
  disconnectParentGmail,
  fetchEmails,
  fetchHealth,
  fetchItems,
  fetchParents,
  fetchReminderDeliveries,
  fetchReminderPreview,
  fetchSettings,
  fetchSystemStatus,
  fetchVapidPublicKey,
  patchItem,
  saveSettings,
  seedDemoHousehold,
  sendChatQuestion,
  sendReminderNow,
  simulateExpiredSignIn,
  startGoogleOAuth,
  subscribePush,
  syncParentGmail,
  type SystemStatus,
} from '../api-client'
import {
  buildPolicySources,
  buildSampleItems,
  calculatePriority,
  DEFAULT_SETTINGS,
  formatIsoLong,
  formatIsoShort,
  formatTime12h,
  ITEM_TYPE_META,
  itemMatchesGrade,
  parseIsoDate,
  REVIEW_REASON_LABELS,
  SAMPLE_PARENTS,
  senderMatchesConfig,
  SUGGESTED_PROMPTS,
  TIMEZONE_OPTIONS,
  toIsoDate,
} from '../sample-data'
import type {
  BackendEmail,
  ChatTurn,
  EmailSource,
  HouseholdSettings,
  ParentAccount,
  PriorityGroup,
  ReminderDeliveryRecord,
  ReminderDigest,
  SchoolItem,
} from '../types'
import { HeroArt, Icon, PostMark, Sticker, type IconName } from './Icons'

const NAV_ITEMS = [
  { title: 'Home', icon: 'home' },
  { title: 'Needs review', icon: 'review' },
  { title: 'Chat', icon: 'chat' },
  { title: 'Calendar', icon: 'calendar' },
  { title: 'Settings', icon: 'settings' },
] as const

type View = (typeof NAV_ITEMS)[number]['title'] | 'Connect Gmail'

const PRIORITY_GROUPS: {
  name: PriorityGroup
  icon: IconName
  tone: string
  dot: string
}[] = [
  {
    name: 'Overdue',
    icon: 'alert',
    tone: 'bg-[#ffe6ec] text-[#862f53]',
    dot: 'bg-[#ac3e6a]',
  },
  {
    name: 'Due soon',
    icon: 'clock',
    tone: 'bg-[#fff1c8] text-[#6d4c0b]',
    dot: 'bg-[#a66b14]',
  },
  {
    name: 'Upcoming',
    icon: 'calendar',
    tone: 'bg-[#dff7ed] text-[#235944]',
    dot: 'bg-[#2c7d5e]',
  },
]

const TYPE_ICONS: Record<SchoolItem['type'], IconName> = {
  parent_action: 'bus',
  homework: 'book',
  test: 'star',
  project: 'sparkle',
  event: 'calendar',
}

const control = 'min-h-11 rounded-xl px-4 text-sm font-extrabold'
const primary = `${control} bg-grape text-white hover:bg-grape-dark`
const secondary = `${control} border border-line bg-white text-grape-dark hover:bg-lavender`
const card = 'overflow-hidden rounded-[20px] border border-line bg-white shadow-[0_2px_0_#eae5fa]'
const muted = 'text-quiet'
const label = 'text-sm font-extrabold tracking-wide'

function itemToSource(item: SchoolItem): EmailSource {
  return {
    id: item.id,
    source_message_id: item.source_message_id,
    subject: item.email_subject,
    sender: item.sender,
    email_sent_date: item.email_sent_date,
    summary: item.action_needed,
    source_quote: item.source_quote,
    link: item.link,
    due_date: item.due_date,
    due_time: item.due_time,
    event_end_date: item.event_end_date,
    history: item.history,
  }
}

function backendEmailToSource(email: BackendEmail): EmailSource {
  const firstLine =
    email.clean_text
      .split('\n')
      .map(l => l.trim())
      .find(Boolean) ?? email.subject
  return {
    id: email.id,
    source_message_id: email.source_message_id,
    subject: email.subject,
    sender: email.sender,
    email_sent_date: email.email_sent_date,
    summary: email.clean_text,
    source_quote: firstLine.slice(0, 240),
    link: email.links[0] ?? null,
  }
}

function itemOccursOnDate(item: SchoolItem, targetIso: string): boolean {
  if (!item.due_date) return false
  if (!item.event_end_date) return item.due_date === targetIso
  return targetIso >= item.due_date && targetIso <= item.event_end_date
}

function itemOccursInMonth(item: SchoolItem, year: number, monthIndex: number): boolean {
  if (!item.due_date) return false
  const start = parseIsoDate(item.due_date)
  const end = item.event_end_date ? parseIsoDate(item.event_end_date) : start
  const monthStart = new Date(year, monthIndex, 1)
  const monthEnd = new Date(year, monthIndex + 1, 0)
  return start <= monthEnd && end >= monthStart
}

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const rawData = window.atob(base64)
  const buffer = new ArrayBuffer(rawData.length)
  const outputArray = new Uint8Array(buffer)
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i)
  }
  return outputArray
}

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export default function SchoolPostApp() {
  const [view, setView] = useState<View>('Home')
  const [today, setToday] = useState(() => new Date(2026, 9, 12, 12))
  const [backendOnline, setBackendOnline] = useState(false)
  const [initialLoading, setInitialLoading] = useState(true)
  const [wakingBackend, setWakingBackend] = useState(false)
  const [wakeSeconds, setWakeSeconds] = useState(0)
  const [systemStatus, setSystemStatus] = useState<SystemStatus>({
    ai_mode: 'Mock AI',
    llm_provider: 'mock',
    embedding_mode: 'mock_hash_embeddings (MOCK - no GEMINI_API_KEY)',
    vector_backend: 'sqlite_fallback',
  })
  const [apiError, setApiError] = useState<string | null>(null)
  const [syncing, setSyncing] = useState(false)
  const [sendingReminder, setSendingReminder] = useState(false)
  const [asking, setAsking] = useState(false)
  const [authExpired, setAuthExpired] = useState(false)
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null)
  const [installedPwa, setInstalledPwa] = useState(false)
  const [deliveries, setDeliveries] = useState<ReminderDeliveryRecord[]>([])
  const [pushStatus, setPushStatus] = useState<{
    supported: boolean
    reason: string
    subscribed: boolean
  }>({
    supported: false,
    reason: 'Checking browser push support…',
    subscribed: false,
  })
  const viewHistoryRef = useRef<View[]>(['Home'])
  const isPublicDemo = Boolean(
    systemStatus.public_demo_mode || process.env.NEXT_PUBLIC_PUBLIC_DEMO_MODE === 'true',
  )

  const [items, setItems] = useState<SchoolItem[]>(() =>
    buildSampleItems(new Date(2026, 9, 12, 12)),
  )
  const [backendEmails, setBackendEmails] = useState<BackendEmail[]>([])
  const [policySources, setPolicySources] = useState<EmailSource[]>(() =>
    buildPolicySources(new Date(2026, 9, 12, 12)),
  )
  const [reminderDigest, setReminderDigest] = useState<ReminderDigest | null>(null)

  const [filter, setFilter] = useState<'All' | PriorityGroup>('All')
  const [showCompleted, setShowCompleted] = useState(false)
  const [settings, setSettings] = useState<HouseholdSettings>(DEFAULT_SETTINGS)
  const [parents, setParents] = useState<ParentAccount[]>(SAMPLE_PARENTS)
  const [connected, setConnected] = useState(false)
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null)
  const [confirmDisconnect, setConfirmDisconnect] = useState(false)
  const [draftSender, setDraftSender] = useState('')
  const [notice, setNotice] = useState('')
  const [question, setQuestion] = useState('')
  const [conversation, setConversation] = useState<ChatTurn[]>([])
  const [monthOffset, setMonthOffset] = useState(0)
  const [selectedDay, setSelectedDay] = useState<string | null>(null)
  const [modalSource, setModalSource] = useState<EmailSource | null>(null)
  const [modalItemId, setModalItemId] = useState<string | null>(null)

  const [reviewDrafts, setReviewDrafts] = useState<
    Record<string, { due_date: string; due_time: string; grade: string }>
  >({})

  const dialog = useRef<HTMLDialogElement>(null)
  const header = useRef<HTMLHeadingElement>(null)
  const autoSeededRef = useRef(false)

  const refreshFromBackend = useCallback(async (allowAutoSeed = false) => {
    const [
      loadedSettings,
      loadedItems,
      loadedEmails,
      loadedParents,
      digest,
      sysStatus,
      loadedDeliveries,
    ] = await Promise.all([
      fetchSettings(),
      fetchItems(),
      fetchEmails(),
      fetchParents(),
      fetchReminderPreview(),
      fetchSystemStatus(),
      fetchReminderDeliveries(),
    ])
    setBackendOnline(true)
    setSystemStatus(sysStatus)
    setDeliveries(loadedDeliveries)

    if (
      allowAutoSeed &&
      !autoSeededRef.current &&
      loadedParents.length === 0 &&
      loadedItems.length === 0 &&
      loadedEmails.length === 0
    ) {
      autoSeededRef.current = true
      await seedDemoHousehold()
      return refreshFromBackend(false)
    }

    setSettings({
      ...DEFAULT_SETTINGS,
      ...loadedSettings,
      senders:
        loadedSettings.senders.length > 0
          ? loadedSettings.senders
          : DEFAULT_SETTINGS.senders,
    })
    setItems(loadedItems)
    setBackendEmails(loadedEmails)
    setParents(loadedParents)
    const activeParent = loadedParents.find(p => p.connected)
    setConnected(Boolean(activeParent))
    setAuthExpired(loadedParents.some(p => p.auth_expired))
    setLastSyncedAt(activeParent?.last_synced_at ?? null)
    setReminderDigest(digest)
  }, [])

  useEffect(() => {
    const now = new Date()
    setToday(now)
    setPolicySources(buildPolicySources(now))

    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search)
      const oauthState = params.get('oauth')
      if (oauthState === 'connected') {
        setNotice('Google account connected with read-only Gmail access.')
        window.history.replaceState({}, '', window.location.pathname)
      } else if (oauthState === 'error') {
        setAuthExpired(true)
        setNotice('Google sign-in could not be completed. Please try again.')
        window.history.replaceState({}, '', window.location.pathname)
      }
    }

    let cancelled = false
    const wakeStartedAt = Date.now()
    const wakeTimer = setTimeout(() => {
      if (!cancelled) setWakingBackend(true)
    }, 450)
    const tickInterval = setInterval(() => {
      if (!cancelled) {
        setWakeSeconds(Math.max(1, Math.floor((Date.now() - wakeStartedAt) / 1000)))
      }
    }, 1000)

    const bootWithWakeup = async () => {
      const deadline = Date.now() + 65000
      const isRemoteOrigin =
        typeof window !== 'undefined' &&
        !['localhost', '127.0.0.1'].includes(window.location.hostname)

      while (!cancelled) {
        const attemptStart = Date.now()
        try {
          await fetchHealth(8000)
          clearTimeout(wakeTimer)
          clearInterval(tickInterval)
          if (cancelled) return
          setWakingBackend(false)
          await refreshFromBackend(true)
          if (!cancelled) setApiError(null)
          return
        } catch (err) {
          const isColdStatus =
            err instanceof ApiError && [502, 503, 504].includes(err.status)
          const tookLong = Date.now() - attemptStart >= 450
          const isAbort = err instanceof Error && err.name === 'AbortError'
          const shouldRetry =
            Date.now() < deadline && (isColdStatus || isAbort || isRemoteOrigin || tookLong)
          if (!shouldRetry) {
            break
          }
          if (!cancelled) {
            setWakingBackend(true)
            setWakeSeconds(Math.max(1, Math.floor((Date.now() - wakeStartedAt) / 1000)))
          }
          await new Promise(resolve => setTimeout(resolve, 3000))
        }
      }

      clearTimeout(wakeTimer)
      clearInterval(tickInterval)
      if (!cancelled) {
        setWakingBackend(false)
        setBackendOnline(false)
        setItems(buildSampleItems(now))
      }
    }

    bootWithWakeup().finally(() => {
      if (!cancelled) setInitialLoading(false)
    })

    if (typeof window === 'undefined') return
    if (!window.isSecureContext) {
      setPushStatus({
        supported: false,
        reason:
          'Web Push is unavailable on plain HTTP (requires HTTPS or localhost). Email fallback will be used.',
        subscribed: false,
      })
    } else if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
      setPushStatus({
        supported: false,
        reason: 'This browser does not support Web Push notifications.',
        subscribed: false,
      })
    } else if (typeof Notification !== 'undefined' && Notification.permission === 'denied') {
      setPushStatus({
        supported: false,
        reason: 'Notification permission is blocked in your browser settings.',
        subscribed: false,
      })
    } else {
      navigator.serviceWorker.ready
        .then(reg => reg.pushManager.getSubscription())
        .then(sub => {
          setPushStatus({
            supported: true,
            reason: sub
              ? 'Push notifications are enabled on this device.'
              : 'Push is supported on this browser (permission required to enable).',
            subscribed: Boolean(sub),
          })
        })
        .catch(() => {
          setPushStatus({
            supported: true,
            reason: 'Push is supported on this browser.',
            subscribed: false,
          })
        })
    }
    if (window.matchMedia('(display-mode: standalone)').matches) {
      setInstalledPwa(true)
    }
    const handleInstallPrompt = (e: Event) => {
      e.preventDefault()
      setInstallPrompt(e as BeforeInstallPromptEvent)
    }
    const handleAppInstalled = () => {
      setInstallPrompt(null)
      setInstalledPwa(true)
    }
    window.addEventListener('beforeinstallprompt', handleInstallPrompt)
    window.addEventListener('appinstalled', handleAppInstalled)

    const capApp = (
      window as unknown as {
        Capacitor?: {
          isNativePlatform?: () => boolean
          Plugins?: {
            App?: {
              addListener?: (
                ev: 'backButton',
                cb: () => void,
              ) => Promise<{ remove: () => Promise<void> }>
              exitApp?: () => Promise<void>
            }
          }
        }
      }
    ).Capacitor
    let backListenerPromise: Promise<{ remove: () => Promise<void> }> | undefined
    if (capApp?.isNativePlatform?.() && capApp.Plugins?.App?.addListener) {
      backListenerPromise = capApp.Plugins.App.addListener('backButton', () => {
        if (dialog.current?.open) {
          dialog.current.close()
          return
        }
        if (viewHistoryRef.current.length > 1) {
          viewHistoryRef.current.pop()
          const previous = viewHistoryRef.current[viewHistoryRef.current.length - 1] ?? 'Home'
          setView(previous)
          setNotice('')
          setConfirmDisconnect(false)
          return
        }
        capApp.Plugins?.App?.exitApp?.()
      })
    }

    return () => {
      cancelled = true
      clearTimeout(wakeTimer)
      clearInterval(tickInterval)
      window.removeEventListener('beforeinstallprompt', handleInstallPrompt)
      window.removeEventListener('appinstalled', handleAppInstalled)
      backListenerPromise?.then(h => h.remove()).catch(() => {})
    }
  }, [refreshFromBackend])

  const todayIso = useMemo(() => toIsoDate(today), [today])

  const senderAllowed = (sender: string) =>
    !connected || senderMatchesConfig(sender, settings.senders)

  const gradeAndSenderItems = useMemo(
    () =>
      items.filter(
        item => itemMatchesGrade(item, settings.child_grade) && senderAllowed(item.sender),
      ),
    [items, settings.child_grade, connected, settings.senders],
  )

  const openItems = useMemo(
    () => gradeAndSenderItems.filter(item => item.status === 'open'),
    [gradeAndSenderItems],
  )

  const doneItems = useMemo(
    () => gradeAndSenderItems.filter(item => item.status === 'done'),
    [gradeAndSenderItems],
  )

  const prioritizedItems = useMemo(
    () =>
      openItems
        .filter(item => item.due_date !== null)
        .sort((a, b) => (a.due_date ?? '').localeCompare(b.due_date ?? '')),
    [openItems],
  )

  const reviewItems = useMemo(
    () => openItems.filter(item => item.needs_review),
    [openItems],
  )

  const recentMail = useMemo(() => {
    if (backendOnline && backendEmails.length > 0) {
      return backendEmails
        .filter(e => senderAllowed(e.sender))
        .slice(0, 4)
        .map(backendEmailToSource)
    }
    const byMsg = new Map<string, EmailSource>()
    for (const item of gradeAndSenderItems) {
      if (!byMsg.has(item.source_message_id)) {
        byMsg.set(item.source_message_id, itemToSource(item))
      }
    }
    for (const policy of policySources) {
      if (senderAllowed(policy.sender) && !byMsg.has(policy.source_message_id)) {
        byMsg.set(policy.source_message_id, policy)
      }
    }
    return [...byMsg.values()]
      .sort((a, b) => b.email_sent_date.localeCompare(a.email_sent_date))
      .slice(0, 4)
  }, [backendOnline, backendEmails, gradeAndSenderItems, policySources, connected, settings.senders])

  const go = (next: View) => {
    setView(next)
    setNotice('')
    setConfirmDisconnect(false)
    if (view !== next) {
      if (next === 'Home') {
        viewHistoryRef.current = ['Home']
      } else if (viewHistoryRef.current[viewHistoryRef.current.length - 1] !== next) {
        viewHistoryRef.current = [...viewHistoryRef.current.slice(-8), next]
      }
      requestAnimationFrame(() => {
        header.current?.focus({ preventScroll: true })
        window.scrollTo(0, 0)
      })
    }
  }

  const openItemModal = (item: SchoolItem) => {
    setModalSource(itemToSource(item))
    setModalItemId(item.id)
    dialog.current?.showModal()
  }

  const openSourceModal = (source: EmailSource) => {
    setModalSource(source)
    const matchingItem = items.find(i => i.id === source.id)
    setModalItemId(matchingItem ? matchingItem.id : null)
    dialog.current?.showModal()
  }

  const persistSettings = async (nextSettings: HouseholdSettings) => {
    setSettings(nextSettings)
    if (!backendOnline) return
    try {
      await saveSettings(nextSettings)
      await refreshFromBackend()
    } catch {
      setNotice('Unable to save settings to the backend right now.')
    }
  }

  const toggleItemDone = async (itemId: string) => {
    const target = items.find(i => i.id === itemId)
    if (!target) return
    const nextStatus = target.status === 'done' ? 'open' : 'done'

    setItems(prev =>
      prev.map(item => (item.id === itemId ? { ...item, status: nextStatus } : item)),
    )

    if (backendOnline) {
      try {
        await patchItem(itemId, { status: nextStatus })
        const digest = await fetchReminderPreview()
        setReminderDigest(digest)
      } catch {
        setItems(prev =>
          prev.map(item =>
            item.id === itemId ? { ...item, status: target.status } : item,
          ),
        )
        setNotice('Could not update item status on backend.')
      }
    }
  }

  const resolveReviewItem = async (item: SchoolItem) => {
    const draft = reviewDrafts[item.id]
    const nextDate = draft?.due_date ?? item.due_date ?? ''
    const nextTime = draft?.due_time ?? item.due_time ?? ''
    const nextGrade = draft?.grade ?? (item.grades[0] || settings.child_grade)

    if (!nextDate) {
      setNotice('Please select a due date before adding this item to Priorities.')
      return
    }

    if (backendOnline) {
      try {
        await patchItem(item.id, {
          due_date: nextDate,
          due_time: nextTime || null,
          grades: [nextGrade],
          needs_review: false,
          review_reason: null,
        })
        await refreshFromBackend()
        setNotice(`"${item.title}" confirmed and saved to School priorities.`)
        return
      } catch {
        setNotice('Failed to save review resolution to backend.')
        return
      }
    }

    setItems(prev =>
      prev.map(current =>
        current.id === item.id
          ? {
              ...current,
              due_date: nextDate,
              due_time: nextTime || null,
              grades: [nextGrade],
              needs_review: false,
              review_reason: null,
            }
          : current,
      ),
    )
    setNotice(`"${item.title}" confirmed and added to School priorities.`)
  }

  const handleLoadSampleBackendData = async () => {
    if (!backendOnline) return
    setSyncing(true)
    try {
      const res = await seedDemoHousehold()
      await refreshFromBackend()
      setNotice(
        res.ingested_emails > 0
          ? `Loaded ${res.ingested_emails} sample school emails through the extraction pipeline.`
          : 'Sample school emails are already loaded.',
      )
    } catch {
      setNotice('Could not load sample emails from backend.')
    } finally {
      setSyncing(false)
    }
  }

  const connectOrSyncGmail = async () => {
    setAuthExpired(false)
    if (!backendOnline) {
      const stamp = 'Just now'
      setConnected(true)
      setLastSyncedAt(stamp)
      setParents(prev =>
        prev.map(p =>
          p.id === 'parent-1' ? { ...p, connected: true, last_synced_at: stamp } : p,
        ),
      )
      setNotice(
        'Demo Gmail connected (gmail.readonly scope). Showing local sample messages.',
      )
      return
    }

    setSyncing(true)
    try {
      await saveSettings(settings)
      const activeParent = parents.find(p => p.connected)
      if (!activeParent || activeParent.auth_expired || authExpired) {
        const oauth = await startGoogleOAuth()
        if (oauth.auth_url.includes('accounts.google.com') && !oauth.auth_url.includes('client_id=')) {
          // Mock OAuth flow on local backend
          const parent = await completeMockGoogleOAuth('demo-code', oauth.state)
          await seedDemoHousehold()
          await syncParentGmail(parent.id)
          await refreshFromBackend()
          setNotice('Connected read-only Gmail (demo mode) and synced school mail.')
        } else {
          window.location.href = oauth.auth_url
        }
      } else {
        const result = await syncParentGmail(activeParent.id)
        await refreshFromBackend()
        setNotice(
          `Synced ${result.synced_emails} new email(s); skipped ${result.skipped_duplicates} duplicate(s).`,
        )
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setAuthExpired(true)
        setNotice('Your Google sign-in has expired. Please reconnect Gmail.')
      } else {
        setNotice('Sync failed. Please verify backend status and try again.')
      }
    } finally {
      setSyncing(false)
    }
  }

  const disconnectGmail = async () => {
    if (!backendOnline) {
      setConnected(false)
      setLastSyncedAt(null)
      setConfirmDisconnect(false)
      setParents(prev =>
        prev.map(p =>
          p.id === 'parent-1' ? { ...p, connected: false, last_synced_at: null } : p,
        ),
      )
      setNotice('Demo account disconnected and your sample session tokens were cleared.')
      return
    }

    const activeParent = parents.find(p => p.connected)
    if (!activeParent) {
      setConfirmDisconnect(false)
      return
    }

    try {
      await disconnectParentGmail(activeParent.id)
      setConfirmDisconnect(false)
      setAuthExpired(false)
      await refreshFromBackend()
      setNotice('Gmail disconnected, access revoked, and stored parent data deleted.')
    } catch {
      setNotice('Failed to disconnect Gmail account.')
    }
  }

  const ask = async (raw: string) => {
    const q = raw.trim()
    if (!q) return

    if (backendOnline) {
      setAsking(true)
      setQuestion('')
      go('Chat')
      try {
        const res = await sendChatQuestion(q)
        const sources: EmailSource[] = res.sources.map(s => ({
          id: s.source_message_id,
          source_message_id: s.source_message_id,
          subject: s.subject,
          sender: s.sender,
          email_sent_date: s.email_sent_date,
          summary: s.source_quote,
          source_quote: s.source_quote,
          due_date: s.due_date ?? null,
          due_time: s.due_time ?? null,
          link: s.link ?? null,
        }))
        setConversation(c => [
          ...c,
          {
            question: q,
            answer: res.answer,
            refused: res.refused,
            tools_used: res.tools_used ?? [],
            routing_mode: res.routing_mode,
            sources,
            history: res.history ?? [],
          },
        ])
        return
      } catch (err) {
        const msg =
          err instanceof ApiError && err.status === 429
            ? err.message
            : err instanceof ApiError && err.status === 503
              ? `SchoolPost MCP chat server is unavailable right now (${err.message}). Please try again in a moment.`
              : 'Could not reach the SchoolPost chat service. Check that the backend server is running and try again.'
        setConversation(c => [
          ...c,
          {
            question: q,
            answer: msg,
            refused: true,
            error: true,
            sources: [],
          },
        ])
        return
      } finally {
        setAsking(false)
      }
    }

    const lower = q.toLowerCase()
    let sources: EmailSource[] = []
    let answer =
      'I couldn’t find an answer to that in your school emails. Try checking with the school office directly.'
    let refused = true

    if (
      /\b(?:what|anything|everything|list)\b.*\bdue\b.*\b(?:this week|next 7 days|soon)\b/.test(
        lower,
      )
    ) {
      const remaining = lower.includes('next 7 days') ? 6 : (7 - today.getDay()) % 7
      const endIso = toIsoDate(today, Math.max(remaining, 3))
      const matches = prioritizedItems.filter(
        t => t.due_date && t.due_date >= todayIso && t.due_date <= endIso,
      )
      if (matches.length) {
        refused = false
        sources = matches.map(itemToSource)
        answer = matches
          .map(
            t =>
              `${formatIsoShort(t.due_date!)} — ${t.title} (from "${t.email_subject}", sent ${formatIsoShort(t.email_sent_date)}).`,
          )
          .join('\n')
      }
    } else if (/spelling bee/.test(lower)) {
      const bee = gradeAndSenderItems.find(t =>
        t.title.toLowerCase().includes('spelling bee'),
      )
      if (bee && bee.due_date) {
        refused = false
        sources = [itemToSource(bee)]
        answer = `The School Spelling Bee is scheduled for ${formatIsoLong(bee.due_date)} at ${formatTime12h(bee.due_time) ?? 'the posted time'}. ${bee.action_needed} (Updated from "${bee.email_subject}", sent ${formatIsoShort(bee.email_sent_date)}.)`
      }
    } else if (/dress code|spirit wear|\bwear\b/.test(lower) && /friday/.test(lower)) {
      const policy = policySources.find(p => p.id === 'policy-dress-code')
      if (policy && senderAllowed(policy.sender)) {
        refused = false
        sources = [policy]
        answer = `${policy.summary} (Source: "${policy.subject}", sent ${formatIsoShort(policy.email_sent_date)}.)`
      }
    } else if (/drop-?off|carline|tardy|bell|doors open/.test(lower)) {
      const policy = policySources.find(p => p.id === 'policy-carline')
      if (policy && senderAllowed(policy.sender)) {
        refused = false
        sources = [policy]
        answer = `${policy.summary} (Source: "${policy.subject}", sent ${formatIsoShort(policy.email_sent_date)}.)`
      }
    } else if (/book fair/.test(lower)) {
      const bf = gradeAndSenderItems.find(t =>
        t.title.toLowerCase().includes('book fair'),
      )
      if (bf && bf.due_date) {
        refused = false
        sources = [itemToSource(bf)]
        answer = `The Scholastic Book Fair starts ${formatIsoLong(bf.due_date)}${bf.event_end_date ? ` through ${formatIsoLong(bf.event_end_date)}` : ''}. ${bf.action_needed} (Source: "${bf.email_subject}", sent ${formatIsoShort(bf.email_sent_date)}.)`
      }
    }

    setConversation(c => [...c, { question: q, answer, refused, sources }])
    setQuestion('')
    go('Chat')
  }

  const addSender = async (e: FormEvent) => {
    e.preventDefault()
    const value = draftSender.trim().toLowerCase()
    if (!/^(?:[a-z0-9._%+-]+@)?[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(value)) {
      setNotice('Enter a valid email address or domain (for example, school.example).')
      return
    }
    if (settings.senders.includes(value)) {
      setNotice('That sender is already in your allowlist.')
      return
    }
    const updated = { ...settings, senders: [...settings.senders, value] }
    setDraftSender('')
    await persistSettings(updated)
    setNotice('School sender added.')
  }

  const sourceRow = (s: EmailSource) => (
    <button
      key={s.source_message_id}
      type="button"
      onClick={() => openSourceModal(s)}
      className="flex min-h-14 w-full items-center gap-3 rounded-lg py-2 text-left hover:bg-paper"
    >
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-lavender text-grape-dark">
        <Icon name="mail" size={17} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold leading-snug">{s.subject}</span>
        <span className={`mt-1 block text-sm ${muted}`}>
          {s.sender} · {formatIsoShort(s.email_sent_date)}
        </span>
      </span>
      <Icon name="right" size={15} />
    </button>
  )

  const taskRow = (t: SchoolItem) => {
    const meta = ITEM_TYPE_META[t.type]
    const priority = calculatePriority(t.due_date, todayIso)
    const tone =
      PRIORITY_GROUPS.find(g => g.name === priority)?.tone ??
      'bg-lavender text-grape-dark'
    const timeLabel = formatTime12h(t.due_time)
    const gradeText = t.grades.includes('All')
      ? 'All grades'
      : t.grades.length === 0
        ? 'Grade unclear'
        : t.grades.length === 1
          ? `Grade ${t.grades[0]}`
          : `Grades ${t.grades.join(', ')}`

    return (
      <div
        key={t.id}
        className="flex min-h-[72px] w-full items-center gap-2 border-t border-line px-3 py-2.5 hover:bg-paper sm:gap-3 sm:px-5"
      >
        <button
          type="button"
          onClick={() => toggleItemDone(t.id)}
          aria-label={
            t.status === 'done' ? `Reopen ${t.title}` : `Mark ${t.title} as done`
          }
          title={t.status === 'done' ? 'Reopen item' : 'Mark as done'}
          className={`grid size-8 shrink-0 place-items-center rounded-xl border transition ${
            t.status === 'done'
              ? 'border-grape bg-grape text-white'
              : 'border-line bg-white text-transparent hover:border-grape hover:text-grape'
          }`}
        >
          <Icon name="check" size={16} />
        </button>

        <button
          type="button"
          onClick={() => openItemModal(t)}
          className="flex min-w-0 flex-1 items-center gap-3 rounded-xl py-1 text-left focus-visible:outline-offset-2"
        >
          <span
            className={`grid size-10 shrink-0 place-items-center rounded-xl ${meta.iconBg}`}
          >
            <Icon name={TYPE_ICONS[t.type]} size={19} />
          </span>
          <span className="min-w-0 flex-1">
            <span
              className={`block text-base font-extrabold leading-snug ${
                t.status === 'done' ? 'line-through opacity-65' : ''
              }`}
            >
              {t.title}
            </span>
            <span className={`mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm ${muted}`}>
              <span>{gradeText}</span>
              <span aria-hidden="true">·</span>
              <span>{meta.label}</span>
              {timeLabel && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>{timeLabel}</span>
                </>
              )}
              {t.needs_review && (
                <span className="rounded-full bg-[#fff1c8] px-2 py-0.5 text-xs font-extrabold text-[#6d4c0b]">
                  Needs review
                </span>
              )}
              {t.history && t.history.length > 0 && (
                <span className="rounded-full bg-lavender px-2 py-0.5 text-xs font-extrabold text-grape-dark">
                  Updated
                </span>
              )}
            </span>
          </span>
          {t.due_date && (
            <span
              className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-extrabold ${tone}`}
            >
              {formatIsoShort(t.due_date)}
              {t.event_end_date ? ` – ${formatIsoShort(t.event_end_date)}` : ''}
            </span>
          )}
          <span className="hidden text-grape sm:block">
            <Icon name="right" size={16} />
          </span>
        </button>
      </div>
    )
  }

  const month = new Date(today.getFullYear(), today.getMonth() + monthOffset, 1)
  const lastDay = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  const monthTasks = prioritizedItems.filter(t =>
    selectedDay
      ? itemOccursOnDate(t, selectedDay)
      : itemOccursInMonth(t, month.getFullYear(), month.getMonth()),
  )

  const modalItem = modalItemId ? items.find(i => i.id === modalItemId) : null

  return (
    <div className="min-h-screen bg-paper font-sans text-ink lg:grid lg:grid-cols-[228px_minmax(0,1fr)]">
      <aside className="flex flex-col border-b border-line bg-white px-4 pb-2 pt-[max(2.25rem,calc(env(safe-area-inset-top,0px)+0.75rem))] sm:pt-4 lg:sticky lg:top-0 lg:h-screen lg:border-r lg:border-b-0 lg:pb-5 lg:pt-7">
        <button
          type="button"
          onClick={() => go('Home')}
          aria-label="School Post home"
          className="flex min-h-11 w-fit items-center gap-2.5 rounded-xl px-1 text-left lg:mb-10"
        >
          <PostMark />
          <span>
            <span className="block font-display text-[27px] leading-none font-extrabold tracking-tight">
              School <span className="text-grape">Post</span>
            </span>
            <span className={`mt-0.5 block text-sm ${muted}`}>Parent dashboard</span>
          </span>
        </button>

        <p className={`mb-2 hidden px-3 text-quiet lg:block ${label}`}>Explore</p>
        <nav
          aria-label="Workspace"
          className="mt-3 grid grid-cols-5 gap-1 lg:mt-0 lg:flex lg:flex-col"
        >
          {NAV_ITEMS.map(n => (
            <button
              key={n.title}
              type="button"
              aria-current={view === n.title ? 'page' : undefined}
              onClick={() => go(n.title)}
              className={`flex min-h-11 flex-col items-center justify-center gap-1 rounded-xl px-1 py-1.5 text-xs font-extrabold sm:flex-row sm:gap-2 sm:px-3 sm:text-sm lg:justify-start lg:gap-3 ${
                view === n.title
                  ? 'bg-lavender text-grape-dark'
                  : 'text-quiet hover:bg-paper'
              }`}
            >
              <Icon name={n.icon} size={19} />
              <span className="truncate">{n.title === 'Needs review' ? 'Review' : n.title}</span>
              {n.title === 'Needs review' && reviewItems.length > 0 && (
                <span className="rounded-full bg-[#fff1c8] px-1.5 py-0.5 text-[11px] font-extrabold text-[#6d4c0b] lg:ml-auto">
                  {reviewItems.length}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="mt-auto hidden lg:block">
          <div className="rounded-2xl border border-[#f1df9f] bg-[#fff5d5] p-3.5">
            <div className="flex items-center gap-2 text-sm font-extrabold text-[#6d4c0b]">
              <Icon name="shield" size={17} />
              {isPublicDemo ? 'Demo build' : connected ? 'Gmail connected' : 'Demo data'}
            </div>
            <p className={`mt-1 text-sm leading-5 ${muted}`}>
              {isPublicDemo
                ? 'Public demo build using 16 sample emails. Real Gmail login is disabled.'
                : connected
                  ? 'Synced with read-only Gmail access.'
                  : backendOnline
                    ? 'Using 16 made-up school emails. No Google account required.'
                    : 'Offline preview with sample school emails.'}
            </p>
          </div>
          <div className="mt-4 flex items-center gap-2.5 border-t border-line px-1 pt-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-[#def4eb] text-[#235944]">
              <Icon name="star" size={19} />
            </span>
            <div>
              <p className="text-sm font-extrabold">Your student</p>
              <p className={`text-sm ${muted}`}>
                {settings.child_grade === 'K'
                  ? 'Kindergarten'
                  : `Grade ${settings.child_grade}`}
              </p>
            </div>
          </div>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="border-b border-line bg-white">
          <div className="mx-auto flex min-h-[70px] max-w-[1440px] items-center justify-between gap-3 px-4 sm:px-7 lg:px-9">
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <p className="flex items-center gap-2 text-sm font-extrabold">
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-[#def2ff] text-[#225878]">
                  <Icon name="book" size={16} />
                </span>
                <span className="truncate">{settings.school_name}</span>
              </p>
              {(isPublicDemo || !connected) && (
                <span className="inline-flex items-center gap-1 rounded-full border border-[#f1df9f] bg-[#fff5d5] px-2.5 py-0.5 text-xs font-extrabold text-[#6d4c0b]">
                  {isPublicDemo ? 'Demo build' : 'Demo data'}
                </span>
              )}
            </div>
            <button
              type="button"
              className={`${secondary} inline-flex shrink-0 items-center gap-2 px-3 whitespace-nowrap sm:px-4`}
              onClick={() => go('Connect Gmail')}
            >
              <Icon name={isPublicDemo ? 'shield' : connected ? 'check' : 'mail'} size={17} />
              {isPublicDemo ? 'Demo build' : connected ? 'Gmail connected' : 'Connect Gmail'}
            </button>
          </div>
        </header>

        <main className="mx-auto max-w-[1440px] px-4 pt-6 pb-[max(2.5rem,calc(env(safe-area-inset-bottom,0px)+1.5rem))] sm:px-7 lg:px-9 lg:pt-8">
          {wakingBackend && (
            <div
              role="status"
              aria-live="polite"
              className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-[22px] border border-[#dad1fa] bg-white px-5 py-4 shadow-[0_3px_0_#eae5fa]"
            >
              <div className="flex items-center gap-3">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-lavender text-grape-dark">
                  <Icon name="sparkle" size={20} />
                </span>
                <div>
                  <p className="font-display text-lg font-bold text-grape-dark">
                    Waking up the server, this can take up to a minute
                  </p>
                  <p className={`text-sm ${muted}`}>
                    Free-tier hosting spins down after idle time — retrying automatically ({wakeSeconds}s).
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setWakingBackend(false)
                  setInitialLoading(false)
                }}
                className={secondary}
              >
                Use offline preview
              </button>
            </div>
          )}

          {authExpired && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-[#f2c6d4] bg-[#ffe6ec] px-4 py-3 text-sm text-[#862f53]">
              <p className="font-extrabold">
                Your Google sign-in expired. Already-synced items stay visible below — reconnect Gmail to resume syncing.
              </p>
              <button
                type="button"
                onClick={() => go('Connect Gmail')}
                className="min-h-10 rounded-xl bg-[#862f53] px-3.5 text-sm font-extrabold text-white"
              >
                Reconnect Gmail
              </button>
            </div>
          )}

          {initialLoading && !wakingBackend && (
            <div
              role="status"
              className="mb-5 rounded-[20px] border border-line bg-white px-5 py-4 text-sm font-bold text-grape-dark shadow-[0_2px_0_#eae5fa]"
            >
              Loading your school workspace…
            </div>
          )}

          {apiError && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-[#f0df9f] bg-[#fff5d5] px-4 py-3 text-sm text-[#6d4c0b]">
              <p className="font-extrabold">{apiError}</p>
              <button
                type="button"
                onClick={() =>
                  refreshFromBackend()
                    .then(() => setApiError(null))
                    .catch(() => setApiError('Still unable to reach backend API.'))
                }
                className={secondary}
              >
                Retry
              </button>
            </div>
          )}

          {view === 'Home' ? (
            <>
              <section className="grid grid-cols-[minmax(0,1fr)_minmax(0,0.65fr)] items-center gap-x-1 overflow-hidden rounded-[26px] bg-gradient-to-br from-[#5639ce] to-[#634bd2] p-4 text-white shadow-[0_4px_0_#3e2aab] sm:min-h-[244px] sm:gap-x-4 sm:px-8 sm:py-4">
                <p
                  className={`${label} col-span-2 mb-2 inline-flex w-fit items-center gap-2 self-end rounded-full bg-white px-3 py-1 text-grape-dark sm:col-span-1`}
                >
                  <Icon name="calendar" size={15} />
                  {formatIsoLong(todayIso)}
                </p>
                <div className="col-start-1 row-start-2 self-start">
                  <h1
                    ref={header}
                    tabIndex={-1}
                    className="font-display text-[34px] leading-[1.02] font-extrabold tracking-tight sm:text-[48px] xl:text-[58px]"
                  >
                    School week at a glance
                  </h1>
                  <p className="mt-1.5 max-w-[370px] text-sm leading-5 font-semibold sm:text-base sm:leading-6">
                    Keep up with your child’s deadlines, school events, and important notes.
                  </p>
                </div>
                <div className="col-start-2 row-start-2 grid self-center sm:row-span-3 sm:row-start-1">
                  <HeroArt />
                </div>
                <button
                  type="button"
                  onClick={() => go('Chat')}
                  className={`${control} col-span-2 mt-4 inline-flex w-fit items-center gap-2 self-start bg-[#ffdd70] text-[#342655] shadow-[0_3px_0_#3e2aab] hover:bg-[#ffe995] focus-visible:outline-white sm:col-span-1`}
                >
                  <Icon name="sparkle" size={18} /> Ask SchoolPost{' '}
                  <Icon name="arrow" size={16} />
                </button>
              </section>

              {backendOnline && items.length === 0 && (
                <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-line bg-white px-5 py-4 shadow-[0_2px_0_#eae5fa]">
                  <div>
                    <p className="font-display text-xl font-bold">
                      No school emails synced yet
                    </p>
                    <p className={`text-sm ${muted}`}>
                      Connect Gmail or load made-up sample school emails to test priorities and extraction.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={syncing}
                      onClick={handleLoadSampleBackendData}
                      className={primary}
                    >
                      {syncing ? 'Loading…' : 'Load sample school mail'}
                    </button>
                    <button
                      type="button"
                      onClick={() => go('Connect Gmail')}
                      className={secondary}
                    >
                      Connect Gmail
                    </button>
                  </div>
                </div>
              )}

              {reviewItems.length > 0 && (
                <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-[20px] border border-[#f0df9f] bg-[#fff5d5] px-4 py-3 sm:px-5">
                  <div className="flex items-center gap-3">
                    <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-[#ffdc72] text-[#604819]">
                      <Icon name="review" size={18} />
                    </span>
                    <div>
                      <p className="text-sm font-extrabold text-[#6d4c0b]">
                        {reviewItems.length}{' '}
                        {reviewItems.length === 1 ? 'item needs' : 'items need'} your quick review
                      </p>
                      <p className={`text-sm ${muted}`}>
                        Missing dates, unclear grades, or details inside images/links are held here so nothing is missed.
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => go('Needs review')}
                    className={secondary}
                  >
                    Review items
                  </button>
                </div>
              )}

              <div className="mt-7 grid items-start gap-6 min-[850px]:grid-cols-[minmax(0,1fr)_278px] xl:grid-cols-[minmax(0,1fr)_320px] 2xl:grid-cols-[minmax(0,1fr)_350px]">
                <section>
                  <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                    <div>
                      <h2 className="font-display text-[34px] leading-none font-extrabold tracking-tight">
                        School priorities
                      </h2>
                      <p className={`mt-1.5 text-sm ${muted}`}>
                        Sorted by due date ({settings.school_timezone}). Check items off when done.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => go('Calendar')}
                      className={`${secondary} inline-flex items-center gap-2`}
                    >
                      <Icon name="calendar" size={16} /> Calendar
                    </button>
                  </div>

                  <div
                    aria-label="Filter priorities"
                    className="mb-4 grid grid-cols-2 gap-2 min-[450px]:grid-cols-4"
                  >
                    {(['All', ...PRIORITY_GROUPS.map(g => g.name)] as const).map(name => {
                      const g = PRIORITY_GROUPS.find(x => x.name === name)
                      const count = g
                        ? prioritizedItems.filter(
                            t => calculatePriority(t.due_date, todayIso) === g.name,
                          ).length
                        : prioritizedItems.length
                      return (
                        <button
                          key={name}
                          type="button"
                          aria-pressed={filter === name}
                          onClick={() => setFilter(name)}
                          className={`flex min-h-11 items-center justify-center gap-1.5 rounded-xl border px-2 text-sm font-extrabold ${
                            filter === name
                              ? 'border-grape bg-lavender text-grape-dark'
                              : 'border-line bg-white text-quiet hover:bg-lavender'
                          }`}
                        >
                          {g && (
                            <span className={`size-1.5 shrink-0 rounded-full ${g.dot}`} />
                          )}{' '}
                          {name}
                          <span className="rounded-full bg-paper px-1.5 py-0.5 text-xs font-extrabold text-ink">
                            {count}
                          </span>
                        </button>
                      )
                    })}
                  </div>

                  <div className="space-y-3">
                    {PRIORITY_GROUPS.filter(
                      g => filter === 'All' || g.name === filter,
                    ).map(g => {
                      const groupItems = prioritizedItems.filter(
                        t => calculatePriority(t.due_date, todayIso) === g.name,
                      )
                      return (
                        <div key={g.name} className={card}>
                          <div
                            className={`flex items-center gap-2.5 px-4 py-2.5 sm:px-5 ${g.tone}`}
                          >
                            <span className="grid size-7 place-items-center rounded-lg bg-white">
                              <Icon name={g.icon} size={16} />
                            </span>
                            <h3 className="text-base font-extrabold">{g.name}</h3>
                            <span className="ml-auto text-sm font-bold">
                              {groupItems.length}{' '}
                              {groupItems.length === 1 ? 'item' : 'items'}
                            </span>
                          </div>
                          {groupItems.length ? (
                            groupItems.map(taskRow)
                          ) : (
                            <p className={`border-t border-line px-5 py-4 text-sm ${muted}`}>
                              Nothing on this list right now.
                            </p>
                          )}
                        </div>
                      )
                    })}
                  </div>

                  {doneItems.length > 0 && (
                    <div className="mt-4">
                      <button
                        type="button"
                        onClick={() => setShowCompleted(v => !v)}
                        className="text-sm font-extrabold text-grape-dark hover:underline"
                      >
                        {showCompleted
                          ? `Hide completed (${doneItems.length})`
                          : `Show completed (${doneItems.length})`}
                      </button>
                      {showCompleted && (
                        <div className={`${card} mt-2`}>
                          <div className="flex items-center gap-2.5 bg-paper px-4 py-2.5 text-quiet sm:px-5">
                            <Icon name="check" size={16} />
                            <h3 className="text-sm font-extrabold">Completed</h3>
                          </div>
                          {doneItems.map(taskRow)}
                        </div>
                      )}
                    </div>
                  )}
                </section>

                <aside className="grid gap-4 md:grid-cols-2 min-[850px]:grid-cols-1">
                  <section className="relative overflow-hidden rounded-[22px] border border-[#f0df9f] bg-[#fff5d5] p-5 shadow-[0_2px_0_#f4e7b5]">
                    <span
                      aria-hidden="true"
                      className="pointer-events-none absolute top-4 right-4 rotate-12 text-[#eac867]"
                    >
                      <Icon name="star" size={36} />
                    </span>
                    <span className="grid size-10 -rotate-6 place-items-center rounded-xl bg-[#ffdc72] text-[#604819]">
                      <Icon name="sparkle" size={22} />
                    </span>
                    <h2 className="mt-3 font-display text-[28px] leading-none font-extrabold tracking-tight">
                      Ask SchoolPost
                    </h2>
                    <p className={`mt-1.5 text-sm leading-5 ${muted}`}>
                      Get quick answers from school emails, with sources you can check.
                    </p>
                    <div className="mt-4 grid gap-2">
                      {[
                        SUGGESTED_PROMPTS[0],
                        SUGGESTED_PROMPTS[1],
                        SUGGESTED_PROMPTS[2],
                      ].map(p => (
                        <button
                          key={p}
                          type="button"
                          onClick={() => ask(p)}
                          className="flex min-h-11 items-center justify-between gap-2 rounded-xl border border-[#ebdca8] bg-[#fffdf5] px-3 py-2 text-left text-sm font-extrabold text-ink hover:border-grape"
                        >
                          <span>{p}</span>
                          <Icon name="arrow" size={16} />
                        </button>
                      ))}
                    </div>
                  </section>

                  <section className={`${card} p-5`}>
                    <h2 className="font-display text-[26px] leading-none font-extrabold tracking-tight">
                      School mail
                    </h2>
                    <p className={`mt-1.5 text-sm ${muted}`}>
                      Open a note from school.
                    </p>
                    <div className="mt-2 divide-y divide-line">
                      {recentMail.length ? (
                        recentMail.map(sourceRow)
                      ) : (
                        <p className={`py-3 text-sm ${muted}`}>
                          No matching school mail yet.
                        </p>
                      )}
                    </div>
                  </section>
                </aside>
              </div>
            </>
          ) : (
            <>
              <section
                className={`grid grid-cols-[minmax(0,1fr)_clamp(78px,27vw,165px)] items-center gap-2 rounded-[24px] border border-line px-4 py-3 sm:px-7 ${
                  view === 'Needs review'
                    ? 'bg-[#fff1c8]'
                    : view === 'Chat'
                      ? 'bg-lavender'
                      : view === 'Calendar'
                        ? 'bg-[#e2f7ee]'
                        : view === 'Settings'
                          ? 'bg-[#fff3cf]'
                          : 'bg-[#ffe9f1]'
                }`}
              >
                <div className="min-w-0">
                  <p className={`${label} mb-1 text-grape-dark`}>
                    {view === 'Needs review'
                      ? 'Quick parent check'
                      : view === 'Chat'
                        ? 'School mail assistant'
                        : view === 'Calendar'
                          ? 'Plan ahead'
                          : view === 'Settings'
                            ? 'Family preferences'
                            : 'School email setup'}
                  </p>
                  <h1
                    ref={header}
                    tabIndex={-1}
                    className="font-display text-[32px] leading-none font-extrabold tracking-tight sm:text-5xl"
                  >
                    {view === 'Chat'
                      ? 'Ask SchoolPost'
                      : view === 'Calendar'
                        ? 'School calendar'
                        : view}
                  </h1>
                  <p className={`mt-2 max-w-lg text-sm leading-5 ${muted}`}>
                    {view === 'Needs review'
                      ? 'Items with missing dates, unclear grades, or details inside images and links.'
                      : view === 'Chat'
                        ? 'Get answers about deadlines, events, and school policies.'
                        : view === 'Calendar'
                          ? 'See your child’s due dates and school events together.'
                          : view === 'Settings'
                            ? 'Manage your child’s grade, time zone, reminders, and Gmail setup.'
                            : 'Choose the school senders you want to follow with read-only access.'}
                  </p>
                </div>
                <Sticker view={view} />
              </section>

              {view === 'Needs review' && (
                <div className="mt-5 max-w-4xl space-y-4">
                  {reviewItems.length === 0 ? (
                    <section className={`${card} p-6`}>
                      <p className="flex items-center gap-2 font-display text-2xl font-bold">
                        <Icon name="check" size={20} /> All caught up!
                      </p>
                      <p className={`mt-1 text-sm ${muted}`}>
                        No school items currently need review. New items with unclear dates, grades, or flyer-only details will appear here automatically.
                      </p>
                      <button
                        type="button"
                        onClick={() => go('Home')}
                        className={`${secondary} mt-4`}
                      >
                        Back to Home
                      </button>
                    </section>
                  ) : (
                    reviewItems.map(item => {
                      const reasonInfo = item.review_reason
                        ? REVIEW_REASON_LABELS[item.review_reason]
                        : REVIEW_REASON_LABELS.missing_date
                      const draft = reviewDrafts[item.id] ?? {
                        due_date: item.due_date ?? '',
                        due_time: item.due_time ?? '',
                        grade: item.grades[0] || settings.child_grade,
                      }

                      return (
                        <article key={item.id} className={`${card} p-5 sm:p-6`}>
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="rounded-full bg-[#fff1c8] px-3 py-1 text-xs font-extrabold text-[#6d4c0b]">
                                  {reasonInfo.label}
                                </span>
                                <span
                                  className={`rounded-full px-2.5 py-1 text-xs font-extrabold ${ITEM_TYPE_META[item.type].badge}`}
                                >
                                  {ITEM_TYPE_META[item.type].label}
                                </span>
                              </div>
                              <h2 className="mt-2 font-display text-2xl font-bold">
                                {item.title}
                              </h2>
                              <p className={`mt-1 text-sm ${muted}`}>{reasonInfo.hint}</p>
                            </div>
                            <button
                              type="button"
                              onClick={() => openItemModal(item)}
                              className={secondary}
                            >
                              View source email
                            </button>
                          </div>

                          <blockquote className="mt-4 rounded-xl border border-line bg-paper px-4 py-3 text-sm leading-6">
                            <span className="block text-xs font-extrabold uppercase tracking-wide text-grape-dark">
                              Quoted from “{item.email_subject}” ·{' '}
                              {formatIsoShort(item.email_sent_date)}
                            </span>
                            <p className="mt-1 italic">“{item.source_quote}”</p>
                          </blockquote>

                          {item.link && (
                            <p className="mt-3 flex items-center gap-2 text-sm font-bold text-grape-dark">
                              <Icon name="link" size={16} />
                              <span>Linked detail: {item.link}</span>
                            </p>
                          )}

                          <div className="mt-4 grid gap-3 border-t border-line pt-4 sm:grid-cols-3">
                            <label className="grid gap-1 text-sm font-bold">
                              Due date
                              <input
                                type="date"
                                value={draft.due_date}
                                onChange={e =>
                                  setReviewDrafts(prev => ({
                                    ...prev,
                                    [item.id]: { ...draft, due_date: e.target.value },
                                  }))
                                }
                                className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                              />
                            </label>
                            <label className="grid gap-1 text-sm font-bold">
                              Time (optional)
                              <input
                                type="time"
                                value={draft.due_time}
                                onChange={e =>
                                  setReviewDrafts(prev => ({
                                    ...prev,
                                    [item.id]: { ...draft, due_time: e.target.value },
                                  }))
                                }
                                className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                              />
                            </label>
                            <label className="grid gap-1 text-sm font-bold">
                              Grade
                              <select
                                value={draft.grade}
                                onChange={e =>
                                  setReviewDrafts(prev => ({
                                    ...prev,
                                    [item.id]: { ...draft, grade: e.target.value },
                                  }))
                                }
                                className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                              >
                                <option value="All">All grades</option>
                                <option value="K">Kindergarten</option>
                                {Array.from({ length: 12 }, (_, idx) => (
                                  <option key={idx + 1} value={`${idx + 1}`}>
                                    Grade {idx + 1}
                                  </option>
                                ))}
                              </select>
                            </label>
                          </div>

                          <div className="mt-4 flex flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => resolveReviewItem(item)}
                              className={primary}
                            >
                              Confirm &amp; add to priorities
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                toggleItemDone(item.id)
                                setNotice(`"${item.title}" marked done.`)
                              }}
                              className={secondary}
                            >
                              Mark done / dismiss
                            </button>
                          </div>
                        </article>
                      )
                    })
                  )}
                </div>
              )}

              {view === 'Chat' && (
                <div className="mt-5 max-w-3xl">
                  <section
                    aria-label="Conversation"
                    className={`${card} space-y-5 p-4 sm:p-6`}
                  >
                    {!conversation.length && (
                      <div className="rounded-xl bg-[#fff5d5] p-4 text-sm">
                        <p className="flex items-center gap-2 text-base font-extrabold">
                          <Icon name="sparkle" size={19} /> What would you like to check?
                        </p>
                        <p className={`mt-1 ${muted}`}>
                          Every answer names the source email and date. If the emails don’t contain the answer, SchoolPost will tell you.
                        </p>
                      </div>
                    )}
                    <div aria-live="polite" className="space-y-5">
                      {conversation.map((turn, i) => (
                        <article key={i} className="space-y-3">
                          <p className="ml-auto w-fit max-w-full rounded-2xl rounded-br-sm bg-grape px-4 py-3 text-base font-bold text-white [overflow-wrap:anywhere]">
                            {turn.question}
                          </p>
                          <div
                            className={`rounded-2xl rounded-tl-sm p-4 ${
                              turn.error
                                ? 'border border-[#f2c6d4] bg-[#ffe6ec]'
                                : turn.refused
                                  ? 'border border-[#f0df9f] bg-[#fff5d5]'
                                  : 'bg-lavender'
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <p className="flex items-center gap-2 text-sm font-extrabold text-grape-dark">
                                <Icon
                                  name={turn.refused ? 'alert' : 'sparkle'}
                                  size={17}
                                />
                                {turn.error
                                  ? 'SchoolPost · MCP server unavailable'
                                  : turn.refused
                                    ? 'SchoolPost · Not found in school mail'
                                    : 'SchoolPost'}
                              </p>
                              {turn.tools_used && turn.tools_used.length > 0 && (
                                <span className="rounded-full bg-white/80 px-2.5 py-0.5 text-xs font-extrabold text-grape-dark">
                                  Tools used: {turn.tools_used.join(', ')}
                                  {turn.routing_mode ? ` · ${turn.routing_mode}` : ''}
                                </span>
                              )}
                            </div>
                            <p className="mt-2 text-base leading-6 whitespace-pre-line">
                              {turn.answer}
                            </p>
                            {turn.sources.length > 0 && (
                              <div className="mt-3 border-t border-line pt-2">
                                <p className={`mb-1 text-grape-dark ${label}`}>
                                  Where I found it
                                </p>
                                {turn.sources.map(sourceRow)}
                              </div>
                            )}
                            {turn.history && turn.history.length > 0 && (
                              <div className="mt-3 rounded-xl border border-line bg-white/80 p-3 text-xs">
                                <p className="font-extrabold text-grape-dark">
                                  Earlier note (kept as history)
                                </p>
                                {turn.history.map((h, idx) => (
                                  <p key={idx} className={`mt-1 ${muted}`}>
                                    “{h.subject}” ({h.email_sent_date}): {h.note}
                                  </p>
                                ))}
                              </div>
                            )}
                          </div>
                        </article>
                      ))}
                      {asking && (
                        <p className={`rounded-2xl bg-lavender p-4 text-sm font-bold text-grape-dark`}>
                          Checking your school emails…
                        </p>
                      )}
                    </div>
                    <div
                      className="flex flex-wrap gap-2"
                      aria-label="Suggested questions"
                    >
                      {SUGGESTED_PROMPTS.map(p => (
                        <button
                          key={p}
                          type="button"
                          className={secondary}
                          onClick={() => ask(p)}
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                    <form
                      className="flex items-center gap-2 border-t border-line pt-4"
                      onSubmit={e => {
                        e.preventDefault()
                        ask(question)
                      }}
                    >
                      <label htmlFor="question" className="sr-only">
                        Ask a question
                      </label>
                      <input
                        id="question"
                        maxLength={300}
                        value={question}
                        onChange={e => setQuestion(e.target.value)}
                        placeholder="Ask about deadlines, policies, or events…"
                        className="min-h-11 min-w-0 flex-1 rounded-xl border border-line px-3 text-base"
                      />
                      <button
                        type="submit"
                        aria-label="Send question"
                        disabled={!question.trim()}
                        className={`${primary} grid place-items-center disabled:cursor-not-allowed disabled:bg-lavender disabled:text-quiet`}
                      >
                        <Icon name="send" size={18} />
                      </button>
                    </form>
                  </section>
                </div>
              )}

              {view === 'Calendar' && (
                <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
                  <section className={`${card} p-3 sm:p-5`} aria-label="Calendar">
                    <div className="mb-4 flex items-center justify-between gap-2">
                      <button
                        type="button"
                        aria-label="Previous month"
                        onClick={() => {
                          setMonthOffset(monthOffset - 1)
                          setSelectedDay(null)
                        }}
                        className={`${secondary} !px-3`}
                      >
                        <Icon name="left" size={17} />
                      </button>
                      <h2 className="text-center font-display text-xl font-bold sm:text-2xl">
                        {new Intl.DateTimeFormat('en-US', {
                          month: 'long',
                          year: 'numeric',
                        }).format(month)}
                      </h2>
                      <button
                        type="button"
                        aria-label="Next month"
                        onClick={() => {
                          setMonthOffset(monthOffset + 1)
                          setSelectedDay(null)
                        }}
                        className={`${secondary} !px-3`}
                      >
                        <Icon name="right" size={17} />
                      </button>
                    </div>
                    <div className="grid grid-cols-7 text-center">
                      {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map(d => (
                        <span key={d} className={`py-2 text-xs font-bold ${muted}`}>
                          {d}
                        </span>
                      ))}
                      {Array.from({ length: month.getDay() }, (_, i) => (
                        <div key={`empty-${i}`} />
                      ))}
                      {Array.from({ length: lastDay }, (_, i) => {
                        const d = new Date(
                          month.getFullYear(),
                          month.getMonth(),
                          i + 1,
                        )
                        const key = toIsoDate(d)
                        const matches = prioritizedItems.filter(t =>
                          itemOccursOnDate(t, key),
                        )
                        return (
                          <button
                            type="button"
                            key={key}
                            aria-pressed={selectedDay === key}
                            aria-current={key === todayIso ? 'date' : undefined}
                            aria-label={`${formatIsoLong(key)}, ${matches.length} items`}
                            onClick={() =>
                              setSelectedDay(selectedDay === key ? null : key)
                            }
                            className={`relative min-h-12 rounded-lg border border-line p-1 text-base font-extrabold sm:min-h-16 ${
                              selectedDay === key
                                ? 'bg-grape text-white'
                                : key === todayIso
                                  ? 'bg-[#fff1c8] text-[#6d4c0b]'
                                  : 'hover:bg-lavender'
                            }`}
                          >
                            {i + 1}
                            {matches.length > 0 && (
                              <span
                                className={`mx-auto mt-1 block size-1.5 rounded-full ${
                                  selectedDay === key ? 'bg-white' : 'bg-grape'
                                }`}
                              />
                            )}
                          </button>
                        )
                      })}
                    </div>
                  </section>

                  <section className={`${card} self-start`}>
                    <div className="flex items-center justify-between px-4 py-3">
                      <h2 className="font-display text-xl font-bold">
                        {selectedDay ? formatIsoShort(selectedDay) : 'This month'}
                      </h2>
                      {selectedDay && (
                        <button
                          type="button"
                          onClick={() => setSelectedDay(null)}
                          className="text-xs font-extrabold text-grape-dark hover:underline"
                        >
                          Show month
                        </button>
                      )}
                    </div>
                    {monthTasks.length ? (
                      monthTasks.map(taskRow)
                    ) : (
                      <p className={`px-4 pb-4 text-sm ${muted}`}>
                        No open school items to show.
                      </p>
                    )}
                  </section>
                </div>
              )}

              {view === 'Settings' && (
                <div className="mt-5 max-w-2xl space-y-5">
                  <section className={`${card} p-5 sm:p-6`}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h2 className="font-display text-xl font-bold">
                          AI &amp; Search engine
                        </h2>
                        <p className={`mt-1 text-sm ${muted}`}>
                          {systemStatus.ai_mode === 'Live AI'
                            ? 'Using Gemini API (GEMINI_API_KEY active) for extraction, embeddings, and chat.'
                            : 'Using deterministic Mock AI because GEMINI_API_KEY is not set in backend/.env.'}
                        </p>
                      </div>
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-extrabold ${
                          systemStatus.ai_mode === 'Live AI'
                            ? 'bg-[#dff7ed] text-[#235944]'
                            : 'border border-[#f1df9f] bg-[#fff5d5] text-[#6d4c0b]'
                        }`}
                      >
                        {systemStatus.ai_mode}
                      </span>
                    </div>
                    <p className={`mt-2 text-xs font-semibold ${muted}`}>
                      Vector store: <span className="font-mono">{systemStatus.vector_backend}</span>
                      {systemStatus.embedding_mode ? (
                        <>
                          {' '}
                          · Embeddings:{' '}
                          <span className="font-mono">{systemStatus.embedding_mode}</span>
                        </>
                      ) : null}
                    </p>
                  </section>

                  <section className={`${card} p-5 sm:p-6`}>
                    <h2 className="font-display text-2xl font-bold">
                      Family preferences
                    </h2>
                    <p className={`mt-1 text-sm ${muted}`}>
                      {backendOnline
                        ? 'Saved automatically to SQLite for your household.'
                        : 'Preview mode — changes apply to this browser session.'}
                    </p>
                    <div className="mt-5 grid gap-4 sm:grid-cols-2">
                      <label className="grid gap-2 text-sm font-bold sm:col-span-2">
                        School name
                        <input
                          value={settings.school_name}
                          onChange={e =>
                            persistSettings({
                              ...settings,
                              school_name: e.target.value,
                            })
                          }
                          className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                        />
                      </label>
                      <label className="grid gap-2 text-sm font-bold">
                        Child’s grade
                        <select
                          value={settings.child_grade}
                          onChange={e =>
                            persistSettings({
                              ...settings,
                              child_grade: e.target.value,
                            })
                          }
                          className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                        >
                          <option value="K">Kindergarten</option>
                          {Array.from({ length: 12 }, (_, i) => (
                            <option key={i + 1} value={`${i + 1}`}>
                              Grade {i + 1}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="grid gap-2 text-sm font-bold">
                        Daily reminder time
                        <input
                          type="time"
                          value={settings.reminder_time}
                          onChange={e =>
                            persistSettings({
                              ...settings,
                              reminder_time: e.target.value,
                            })
                          }
                          className="min-h-11 min-w-0 rounded-xl border border-line px-3 text-sm font-normal"
                        />
                      </label>
                      <label className="grid gap-2 text-sm font-bold">
                        School time zone
                        <select
                          value={settings.school_timezone}
                          onChange={e =>
                            persistSettings({
                              ...settings,
                              school_timezone: e.target.value,
                            })
                          }
                          className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                        >
                          {TIMEZONE_OPTIONS.map(tz => (
                            <option key={tz.value} value={tz.value}>
                              {tz.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="grid gap-2 text-sm font-bold">
                        Your display time zone
                        <select
                          value={settings.parent_timezone}
                          onChange={e =>
                            persistSettings({
                              ...settings,
                              parent_timezone: e.target.value,
                            })
                          }
                          className="min-h-11 rounded-xl border border-line px-3 text-sm font-normal"
                        >
                          {TIMEZONE_OPTIONS.map(tz => (
                            <option key={tz.value} value={tz.value}>
                              {tz.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>

                    <label className="mt-4 flex items-center gap-3 rounded-xl bg-paper px-3.5 py-3 text-sm font-bold">
                      <input
                        type="checkbox"
                        checked={settings.reminder_enabled}
                        onChange={e =>
                          persistSettings({
                            ...settings,
                            reminder_enabled: e.target.checked,
                          })
                        }
                        className="size-4 accent-grape"
                      />
                      Send daily summary reminder at{' '}
                      {formatTime12h(settings.reminder_time) ?? settings.reminder_time}
                    </label>
                  </section>

                  <section className={`${card} p-5 sm:p-6`}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h2 className="font-display text-xl font-bold">
                        Daily reminder preview
                      </h2>
                      <span className="rounded-full bg-[#fff1c8] px-3 py-1 text-xs font-extrabold text-[#6d4c0b]">
                        {settings.reminder_enabled
                          ? `Scheduled ${formatTime12h(settings.reminder_time)} (${settings.school_timezone})`
                          : 'Paused'}
                      </span>
                    </div>
                    <p className={`mt-1 text-xs leading-5 ${muted}`}>
                      Scheduled daily reminders need an always-on server and do not fire on the Render free tier while it sleeps.
                    </p>

                    <div className="mt-3 rounded-xl border border-line bg-paper p-3.5 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-extrabold">Web Push status</span>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-xs font-extrabold ${
                            pushStatus.supported && pushStatus.subscribed
                              ? 'bg-[#dff7ed] text-[#235944]'
                              : pushStatus.supported
                                ? 'bg-[#fff1c8] text-[#6d4c0b]'
                                : 'border border-[#f2c6d4] bg-[#ffe6ec] text-[#862f53]'
                          }`}
                        >
                          {pushStatus.supported
                            ? pushStatus.subscribed
                              ? 'Push enabled'
                              : 'Push available'
                            : 'Push unavailable'}
                        </span>
                      </div>
                      <p className={`mt-1 text-sm ${muted}`}>{pushStatus.reason}</p>
                      {backendOnline && (
                        <div className="mt-3 flex flex-wrap gap-2">
                          {pushStatus.supported && !pushStatus.subscribed && (
                            <button
                              type="button"
                              className={secondary}
                              onClick={async () => {
                                try {
                                  const vapid = await fetchVapidPublicKey()
                                  if (!vapid.configured || !vapid.public_key) {
                                    setNotice(
                                      'VAPID keys are not configured on the backend yet. Email fallback will be used.',
                                    )
                                    return
                                  }
                                  const perm = await Notification.requestPermission()
                                  if (perm !== 'granted') {
                                    setPushStatus({
                                      supported: false,
                                      reason:
                                        'Notification permission was denied in your browser.',
                                      subscribed: false,
                                    })
                                    return
                                  }
                                  const reg = await navigator.serviceWorker.ready
                                  const sub = await reg.pushManager.subscribe({
                                    userVisibleOnly: true,
                                    applicationServerKey: urlBase64ToUint8Array(
                                      vapid.public_key,
                                    ),
                                  })
                                  const raw = sub.toJSON()
                                  await subscribePush({
                                    endpoint: sub.endpoint,
                                    p256dh: raw.keys?.p256dh ?? '',
                                    auth: raw.keys?.auth ?? '',
                                  })
                                  setPushStatus({
                                    supported: true,
                                    reason: 'Push notifications are enabled on this device.',
                                    subscribed: true,
                                  })
                                  setNotice('Push notifications enabled for daily reminders.')
                                } catch {
                                  setNotice(
                                    'Could not enable Web Push in this browser context. Using email fallback.',
                                  )
                                }
                              }}
                            >
                              Enable push notifications
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={sendingReminder}
                            className={secondary}
                            onClick={async () => {
                              setSendingReminder(true)
                              try {
                                const res = await sendReminderNow()
                                await refreshFromBackend()
                                if (!res.sent) {
                                  setNotice(
                                    'Skipped reminder: nothing is overdue, due soon, or needing review.',
                                  )
                                } else {
                                  const first = res.deliveries[0]
                                  setNotice(
                                    first
                                      ? `Reminder processed (${first.channel}): ${first.status}`
                                      : 'Reminder processed.',
                                  )
                                }
                              } catch {
                                setNotice('Failed to send reminder.')
                              } finally {
                                setSendingReminder(false)
                              }
                            }}
                          >
                            {sendingReminder ? 'Sending…' : 'Send test reminder'}
                          </button>
                        </div>
                      )}
                    </div>

                    {reminderDigest ? (
                      <>
                        <div className="mt-3 flex flex-wrap gap-2 text-xs font-extrabold">
                          <span className="rounded-full bg-[#ffe6ec] px-2.5 py-1 text-[#862f53]">
                            {reminderDigest.overdue_count} Overdue
                          </span>
                          <span className="rounded-full bg-[#fff1c8] px-2.5 py-1 text-[#6d4c0b]">
                            {reminderDigest.due_soon_count} Due soon
                          </span>
                          <span className="rounded-full bg-lavender px-2.5 py-1 text-grape-dark">
                            {reminderDigest.needs_review_count} Needs review
                          </span>
                        </div>
                        <pre className="mt-3 rounded-xl border border-line bg-paper p-3.5 font-sans text-sm leading-6 whitespace-pre-wrap text-ink">
                          {reminderDigest.summary_text}
                        </pre>
                      </>
                    ) : (
                      <p className={`mt-2 text-sm ${muted}`}>
                        Start the FastAPI backend to preview the live SQLite daily digest.
                      </p>
                    )}

                    {deliveries.length > 0 && (
                      <div className="mt-4 border-t border-line pt-3">
                        <p className="text-sm font-extrabold">Recent reminder log</p>
                        <ul className="mt-2 space-y-2 text-xs">
                          {deliveries.slice(0, 4).map(d => (
                            <li
                              key={d.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-paper px-3 py-2"
                            >
                              <span className="font-bold">
                                {d.local_date} · {d.channel}
                              </span>
                              <span
                                className={`rounded-full px-2.5 py-0.5 font-extrabold ${
                                  d.status === 'saved locally, not sent'
                                    ? 'border border-[#f1df9f] bg-[#fff5d5] text-[#6d4c0b]'
                                    : d.status === 'sent' || d.status === 'sent_via_smtp'
                                      ? 'bg-[#dff7ed] text-[#235944]'
                                      : 'bg-[#ffe6ec] text-[#862f53]'
                                }`}
                              >
                                {d.status}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </section>

                  <section className={`${card} p-5 sm:p-6`}>
                    <div className="flex items-center gap-2">
                      <Icon name="users" size={20} />
                      <h2 className="font-display text-xl font-bold">
                        Household parents
                      </h2>
                    </div>
                    <p className={`mt-1 text-sm ${muted}`}>
                      Multiple parents in the same household share priorities while staying isolated from every other household.
                    </p>
                    <ul className="mt-4 space-y-2">
                      {parents.length === 0 ? (
                        <li className={`rounded-xl bg-paper px-3.5 py-3 text-sm ${muted}`}>
                          No Gmail accounts connected to this household yet.
                        </li>
                      ) : (
                        parents.map(p => (
                          <li
                            key={p.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-paper px-3.5 py-3 text-sm"
                          >
                            <div>
                              <p className="font-extrabold">{p.name}</p>
                              <p className={muted}>{p.email}</p>
                            </div>
                            <span
                              className={`rounded-full px-2.5 py-1 text-xs font-extrabold ${
                                p.connected
                                  ? 'bg-[#dff7ed] text-[#235944]'
                                  : 'border border-line bg-white text-quiet'
                              }`}
                            >
                              {p.connected
                                ? `Gmail synced${p.last_synced_at ? ` · ${p.last_synced_at}` : ''}`
                                : 'Not connected'}
                            </span>
                          </li>
                        ))
                      )}
                    </ul>
                  </section>

                  <section className={`${card} p-5 sm:p-6`}>
                    <h2 className="font-display text-xl font-bold">
                      Gmail connection
                    </h2>
                    <p className={`mt-1 text-sm ${muted}`}>
                      {connected
                        ? `Gmail connected${lastSyncedAt ? ` (last synced: ${lastSyncedAt})` : ''}.`
                        : 'No account is connected.'}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        type="button"
                        className={secondary}
                        onClick={() => go('Connect Gmail')}
                      >
                        {connected ? 'Manage school senders' : 'Set up Gmail'}
                      </button>
                      {connected && !confirmDisconnect && (
                        <button
                          type="button"
                          className={secondary}
                          onClick={() => setConfirmDisconnect(true)}
                        >
                          Disconnect account
                        </button>
                      )}
                    </div>
                    {confirmDisconnect && (
                      <div className="mt-3 rounded-xl border border-[#f2c6d4] bg-[#ffe6ec] p-3.5 text-sm">
                        <p className="font-extrabold text-[#862f53]">
                          Revoke access and delete your stored data?
                        </p>
                        <p className="mt-1 text-[#862f53]">
                          Disconnecting revokes the Gmail token and removes this parent’s synced data.
                        </p>
                        <div className="mt-3 flex gap-2">
                          <button
                            type="button"
                            onClick={disconnectGmail}
                            className="min-h-10 rounded-xl bg-[#862f53] px-3.5 text-sm font-extrabold text-white"
                          >
                            Yes, disconnect
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDisconnect(false)}
                            className={secondary}
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  </section>

                  <section className={`${card} p-5 sm:p-6`}>
                    <h2 className="font-display text-xl font-bold">
                      Phone app (PWA)
                    </h2>
                    <p className={`mt-1 text-sm ${muted}`}>
                      {installedPwa
                        ? 'School Post is installed as an app on this device.'
                        : 'Install School Post on your phone home screen for an app-like experience.'}
                    </p>
                    {installPrompt ? (
                      <button
                        type="button"
                        onClick={async () => {
                          await installPrompt.prompt()
                          const choice = await installPrompt.userChoice
                          if (choice.outcome === 'accepted') setInstallPrompt(null)
                        }}
                        className={`${primary} mt-3`}
                      >
                        Install School Post app
                      </button>
                    ) : !installedPwa ? (
                      <p className={`mt-2 text-sm ${muted}`}>
                        On Android Chrome: open browser menu &rarr; <strong>Install app</strong>. On iPhone Safari: tap <strong>Share</strong> &rarr; <strong>Add to Home Screen</strong>.
                      </p>
                    ) : null}
                  </section>
                </div>
              )}

              {view === 'Connect Gmail' && (
                <section className={`${card} mt-5 max-w-2xl p-5 sm:p-6`}>
                  <div className="flex items-start justify-between gap-3">
                    <span className="grid size-11 place-items-center rounded-xl bg-lavender text-grape-dark">
                      <Icon name="mail" />
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#dff7ed] px-3 py-1 text-xs font-extrabold text-[#235944]">
                      <Icon name="shield" size={14} /> Read-only (`gmail.readonly`)
                    </span>
                  </div>
                  <h2 className="mt-3 font-display text-2xl font-bold">
                    {isPublicDemo ? 'Demo build · School senders' : 'Choose your school senders'}
                  </h2>
                  {isPublicDemo && (
                    <div className="mt-3 rounded-xl border border-[#f1df9f] bg-[#fff5d5] p-3.5 text-sm text-[#6d4c0b]">
                      <p className="font-extrabold">Demo build (public deployment)</p>
                      <p className="mt-1 leading-5">
                        Real Google sign-in and personal email storage are disabled here so no real accounts or messages are saved. Explore the 16 sample emails in demo mode or run the app locally to connect Gmail.
                      </p>
                    </div>
                  )}
                  <p className={`mt-1 text-sm leading-6 ${muted}`}>
                    SchoolPost only fetches mail from the school addresses or domains you list below, and never sends, edits, or deletes email.
                  </p>
                  <ul className="mt-4 space-y-2">
                    {settings.senders.length === 0 ? (
                      <li className="rounded-xl border border-[#f0df9f] bg-[#fff5d5] px-3.5 py-3 text-sm font-semibold text-[#6d4c0b]">
                        No school senders configured yet. Add at least one school email or domain before connecting Gmail.
                      </li>
                    ) : (
                      settings.senders.map(s => (
                        <li
                          key={s}
                          className="flex items-center gap-2 rounded-xl bg-paper pl-3 text-sm"
                        >
                          <Icon name="mail" size={17} />
                          <span className="min-w-0 flex-1 break-all font-semibold">{s}</span>
                          <button
                            type="button"
                            disabled={isPublicDemo}
                            aria-label={`Remove ${s}`}
                            onClick={() =>
                              persistSettings({
                                ...settings,
                                senders: settings.senders.filter(x => x !== s),
                              })
                            }
                            className="grid size-11 shrink-0 place-items-center rounded-xl text-grape-dark hover:bg-lavender disabled:opacity-40"
                          >
                            <Icon name="close" size={17} />
                          </button>
                        </li>
                      ))
                    )}
                  </ul>
                  <form
                    className="mt-4 flex flex-wrap items-end gap-2"
                    onSubmit={addSender}
                  >
                    <label className="grid min-w-[160px] flex-1 gap-2 text-sm font-bold">
                      Email or domain
                      <input
                        disabled={isPublicDemo}
                        value={draftSender}
                        onChange={e => setDraftSender(e.target.value)}
                        placeholder="office@school.example"
                        className="min-h-11 w-full rounded-xl border border-line px-3 text-sm font-normal disabled:bg-paper disabled:text-quiet"
                      />
                    </label>
                    <button disabled={isPublicDemo} className={secondary} type="submit">
                      Add sender
                    </button>
                  </form>

                  <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-5">
                    <button
                      type="button"
                      className={`${primary} inline-flex items-center gap-2 disabled:bg-lavender disabled:text-quiet`}
                      disabled={isPublicDemo || !settings.senders.length || syncing}
                      onClick={connectOrSyncGmail}
                    >
                      <span
                        aria-hidden="true"
                        className="grid size-5 place-items-center rounded-full bg-white text-xs font-bold text-grape-dark"
                      >
                        G
                      </span>
                      {isPublicDemo
                        ? 'Demo build (Gmail disabled)'
                        : syncing
                          ? 'Syncing…'
                          : authExpired
                            ? 'Reconnect Gmail'
                            : connected
                              ? 'Sync school mail now'
                              : 'Sign in with Google'}
                    </button>
                    {backendOnline && (
                      <button
                        type="button"
                        disabled={syncing}
                        onClick={handleLoadSampleBackendData}
                        className={secondary}
                      >
                        Load sample school mail
                      </button>
                    )}
                    {connected && (
                      <>
                        <button
                          type="button"
                          className={secondary}
                          onClick={disconnectGmail}
                        >
                          Disconnect
                        </button>
                        {backendOnline && (
                          <button
                            type="button"
                            className={secondary}
                            onClick={async () => {
                              const active = parents.find(p => p.connected)
                              if (!active) return
                              await simulateExpiredSignIn(active.id)
                              await refreshFromBackend()
                              setNotice(
                                'Simulated 401 expired Google sign-in. Synced items remain visible.',
                              )
                            }}
                          >
                            Simulate 401 expired sign-in
                          </button>
                        )}
                      </>
                    )}
                    {lastSyncedAt && (
                      <span className={`inline-flex items-center gap-1.5 text-sm ${muted}`}>
                        <Icon name="refresh" size={15} /> Last synced: {lastSyncedAt}
                      </span>
                    )}
                  </div>
                </section>
              )}

              {notice && (
                <p role="status" className="mt-4 text-sm font-semibold text-grape-dark">
                  {notice}
                </p>
              )}
            </>
          )}
        </main>
      </div>

      <dialog
        ref={dialog}
        aria-labelledby="source-title"
        className="fixed inset-0 m-auto w-[min(36rem,calc(100%-2rem))] rounded-[22px] border border-line bg-white p-5 text-ink shadow-xl backdrop:bg-ink/55 sm:p-6"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className={`${label} text-grape-dark`}>School mail source</p>
            <h2 id="source-title" className="mt-2 font-display text-2xl font-bold">
              {modalSource?.subject}
            </h2>
          </div>
          <form method="dialog">
            <button
              type="submit"
              aria-label="Close source email"
              className="grid size-11 place-items-center rounded-xl bg-lavender text-grape-dark"
            >
              <Icon name="close" />
            </button>
          </form>
        </div>

        {modalSource && (
          <>
            <p className={`mt-2 break-all text-sm ${muted}`}>
              From {modalSource.sender} · Sent {formatIsoLong(modalSource.email_sent_date)} ·{' '}
              <span className="font-mono text-xs">{modalSource.source_message_id}</span>
            </p>

            <blockquote className="mt-4 rounded-xl border border-line bg-paper p-3.5 text-sm leading-6">
              <span className="block text-xs font-extrabold uppercase tracking-wide text-grape-dark">
                Source quote
              </span>
              <p className="mt-1 italic">“{modalSource.source_quote}”</p>
            </blockquote>

            <div className="mt-4 space-y-2 border-t border-line pt-4 text-base leading-6">
              <p className="whitespace-pre-line">{modalSource.summary}</p>
              {modalSource.due_date && (
                <p className="font-extrabold">
                  Due: {formatIsoLong(modalSource.due_date)}
                  {modalSource.due_time ? ` at ${formatTime12h(modalSource.due_time)}` : ''}
                  {modalSource.event_end_date
                    ? ` – ${formatIsoLong(modalSource.event_end_date)}`
                    : ''}
                </p>
              )}
              {modalSource.link && (
                <p className="flex items-center gap-2 text-sm font-bold text-grape-dark">
                  <Icon name="link" size={16} />
                  <span>{modalSource.link}</span>
                </p>
              )}
            </div>

            {modalSource.history && modalSource.history.length > 0 && (
              <div className="mt-4 rounded-xl bg-lavender/60 p-3.5 text-sm">
                <p className="font-extrabold text-grape-dark">Update history</p>
                <ul className="mt-1.5 space-y-1">
                  {modalSource.history.map((h, idx) => (
                    <li key={idx}>
                      <span className="font-bold">
                        {h.changed_at.slice(0, 10)}:
                      </span>{' '}
                      {h.note}{' '}
                      <span className={muted}>(Source: “{h.source_subject}”)</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {modalItem && (
              <div className="mt-5 flex flex-wrap justify-end gap-2 border-t border-line pt-4">
                <button
                  type="button"
                  onClick={() => toggleItemDone(modalItem.id)}
                  className={modalItem.status === 'done' ? secondary : primary}
                >
                  {modalItem.status === 'done' ? 'Reopen item' : 'Mark as done'}
                </button>
              </div>
            )}
          </>
        )}
      </dialog>
    </div>
  )
}
