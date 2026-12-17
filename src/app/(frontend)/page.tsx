'use client'

import { useEffect, useRef, useState, type FormEvent } from 'react'

const paths = {
  home: 'M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',
  chat: 'M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.4-4.2A8.5 8.5 0 1 1 21 11.5Z M8 11h8m-8 4h5',
  calendar: 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm-2 5h18M8 3v4m8-4v4',
  settings: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm-2-5h4l.6 2.2 2 .9 2-.9 2.2 2.8-1.3 1.8.4 2.2 2 1-.9 3.5-2.3.2-1.4 1.6.1 2.3-3.4 1.2-1.5-1.8h-2l-1.5 1.8-3.4-1.2.1-2.3-1.4-1.6-2.3-.2L2 13l2-1 .4-2.2-1.3-1.8L5.3 5.2l2 .9 2-.9z',
  mail: 'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm-2 2 10 7L22 7',
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  right: 'm9 5 7 7-7 7',
  left: 'm15 5-7 7 7 7',
  clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm0-15v5l3 2',
  alert: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm0-15v6m0 4h.01',
  sparkle: 'M12 2c1.2 6 3.8 8.8 10 10-6.2 1.2-8.8 4-10 10C10.8 16 8.2 13.2 2 12 8.2 10.8 10.8 8 12 2Z',
  book: 'M12 6v15m0-15C9 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-7-1-10 2Z',
  shield: 'M12 2 3 6v5c0 6 5 10 9 11 4-1 9-5 9-11V6l-9-4Zm-4 10 3 3 5-6',
  check: 'm5 12 4 4L19 6',
  close: 'm6 6 12 12M18 6 6 18',
  send: 'm3 3 18 9-18 9 3-9-3-9Zm3 9h15',
  star: 'm12 2 3 6 7 .9-5 5 1.1 7-6.1-3.3L5.9 21 7 14l-5-5L9 8z',
  bus: 'M5 17H3V6a3 3 0 0 1 3-3h10l5 7v7h-2m-10 0h6M3 10h18M8 3v7m6-7v7M7 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z',
} as const
type IconName = keyof typeof paths
function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" className="shrink-0"><path d={paths[name]} /></svg>
}

function HeroArt() {
  return <svg aria-hidden="true" viewBox="0 0 410 264" fill="none" className="pointer-events-none h-auto w-full max-w-[460px] justify-self-end max-sm:scale-[1.12]">
    <path d="M18 188c29 23 70 12 70-13 0-22-32-32-39-7-7 24 38 62 118 61 107-2 178-42 226-103" stroke="#cdbdff" strokeWidth="2.5" strokeLinecap="round" strokeDasharray="4 9"/>
    <circle cx="225" cy="132" r="98" fill="#9f87ff" fillOpacity=".48"/>
    <g transform="rotate(12 225 139)" stroke="#302366" strokeWidth="3.5" strokeLinejoin="round" strokeLinecap="round">
      <path d="M137 111h164a13 13 0 0 1 13 13v80a13 13 0 0 1-13 13H137a13 13 0 0 1-13-13v-80a13 13 0 0 1 13-13Z" fill="#392592" stroke="none" transform="translate(8 10)"/>
      <path d="m124 127 84-49a22 22 0 0 1 22 0l84 49v77a13 13 0 0 1-13 13H137a13 13 0 0 1-13-13Z" fill="#80dcbd"/>
      <rect x="151" y="52" width="136" height="124" rx="16" fill="#fffdf1"/>
      <path d="M152 84h134V68a15 15 0 0 0-15-15H167a15 15 0 0 0-15 15Z" fill="#ff9ab7"/>
      <path d="M181 44v19m76-19v19" strokeWidth="6"/>
      <path d="M174 105h91m-91 15h91" stroke="#cdc2f1" strokeWidth="2"/>
      <path d="m124 127 95 57 95-57v77a13 13 0 0 1-13 13H137a13 13 0 0 1-13-13Z" fill="#93ebd1"/>
      <path d="m129 211 73-52a29 29 0 0 1 34 0l73 52" fill="#aaf3df"/>
      <ellipse cx="188" cy="192" rx="8" ry="4" fill="#ff9fbb" stroke="none"/><ellipse cx="250" cy="192" rx="8" ry="4" fill="#ff9fbb" stroke="none"/>
      <path d="M197 185v-2m44 2v-2m-30 9q8 10 16 0" strokeWidth="4"/>
      <path d="m219 92 5 11 12 2-8 8 2 12-11-6-11 6 2-12-8-8 12-2Z" fill="#ffdf70" strokeWidth="2.5"/>
    </g>
    <path d="m110 55 7 14 16 2-12 11 3 16-14-8-14 8 3-16-12-11 16-2Z" fill="#ffde6d" stroke="#fff9e8" strokeWidth="4" strokeLinejoin="round" transform="rotate(-15 110 77)"/>
    <path d="m333 54 49-24-26 49-6-18-17-7Z" fill="#ffc7df" stroke="#fff" strokeWidth="3" strokeLinejoin="round"/><path d="m351 61 30-30" stroke="#9b548e" strokeWidth="2"/>
    <path d="M76 112c1 8 5 12 13 13-8 1-12 5-13 13-1-8-5-12-13-13 8-1 12-5 13-13Zm277 46c2 11 6 15 17 17-11 2-15 6-17 17-2-11-6-15-17-17 11-2 15-6 17-17Z" fill="#ffde6d"/>
    <circle cx="143" cy="39" r="4" fill="#ffb9d8"/><circle cx="383" cy="101" r="4" fill="#ffd879"/><circle cx="98" cy="210" r="4" fill="#ffb9d8"/>
  </svg>
}

function PostMark() {
  return <svg aria-hidden="true" viewBox="0 0 48 48" className="size-11 shrink-0" fill="none">
    <rect x="2" y="3" width="43" height="43" rx="13" fill="#4f36bf"/>
    <g transform="rotate(-9 23 26)" stroke="#302366" strokeWidth="1.7" strokeLinejoin="round">
      <rect x="10" y="17" width="27" height="20" rx="4" fill="#aaf3df"/>
      <path d="m11 20 13 9 12-9" />
      <path d="M20 31v.2m8-.2v.2m-6 2q2 2 4 0" strokeLinecap="round"/>
    </g>
    <path d="m35 5 2.1 4.1 4.6.7-3.3 3.2.8 4.6-4.2-2.2-4.2 2.2.8-4.6-3.3-3.2 4.6-.7Z" fill="#ffdb72" stroke="#fff8de" strokeWidth="1.3"/>
  </svg>
}

const banner = {
  Chat: { title: 'Ask SchoolPost', tag: 'School mail assistant', description: 'Get answers about deadlines, events, and school policies.', tone: 'bg-lavender', halo: '#ddd1ff' },
  Calendar: { title: 'School calendar', tag: 'Plan ahead', description: 'See your child’s due dates and school events together.', tone: 'bg-[#e2f7ee]', halo: '#c7efde' },
  Settings: { title: 'Settings', tag: 'Family preferences', description: 'Manage your child’s grade, reminder time, and Gmail setup.', tone: 'bg-[#fff3cf]', halo: '#ffe7a1' },
  'Connect Gmail': { title: 'Connect Gmail', tag: 'School email setup', description: 'Choose the school senders you want to follow in this demo.', tone: 'bg-[#ffe9f1]', halo: '#ffd3e4' },
} as const

function Sticker({ view }: { view: keyof typeof banner }) {
  return <svg aria-hidden="true" viewBox="0 0 176 126" fill="none" className="pointer-events-none w-full max-w-[170px] justify-self-end">
    <circle cx="88" cy="63" r="48" fill={banner[view].halo}/>
    <path d="M15 94c21 19 109 20 146-13" stroke="#7c64c7" strokeWidth="2" strokeDasharray="3 6" strokeLinecap="round"/>
    <path d="m21 35 3 6 7 1-5 4 1 7-6-4-6 4 1-7-5-4 7-1Zm131-12 3 6 7 1-5 4 1 7-6-4-6 4 1-7-5-4 7-1Z" fill="#ffdc71" stroke="#fff" strokeWidth="2" strokeLinejoin="round"/>
    <g transform="rotate(8 88 62)" stroke="#302366" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      {view === 'Chat' && <><path d="M49 43a12 12 0 0 1 12-12h63a12 12 0 0 1 12 12v37a12 12 0 0 1-12 12H81l-25 14 5-14a12 12 0 0 1-12-12Z" fill="#f0c4ff"/><path d="M74 51h30m-24 8h19" stroke="#7654af" strokeWidth="2"/></>}
      {view === 'Calendar' && <><rect x="50" y="30" width="84" height="70" rx="12" fill="#fffdf0"/><path d="M51 51h82V42a11 11 0 0 0-11-11H62a11 11 0 0 0-11 11Z" fill="#ff9ab7"/><path d="M70 25v13m44-13v13"/><path d="M72 60h40" stroke="#c7b9e7" strokeWidth="2"/></>}
      {view === 'Settings' && <><rect x="57" y="29" width="70" height="76" rx="10" fill="#fffdf0"/><rect x="76" y="23" width="32" height="14" rx="5" fill="#ff9ab7"/><path d="m69 52 4 4 7-8m9 5h22m-42 11 4 4 7-8m9 5h22" stroke="#4f36bf" strokeWidth="2.5"/></>}
      {view === 'Connect Gmail' && <><rect x="51" y="41" width="86" height="58" rx="11" fill="#97e6ce"/><path d="m53 47 32 21a14 14 0 0 0 18 0l32-21" fill="#b8f5e4"/><path d="m68 44-9-13 36 8-16 6-6 12Z" fill="#ffdc71"/></>}
      <ellipse cx="76" cy="83" rx="5" ry="2.8" fill="#ff9ab7" stroke="none"/><ellipse cx="109" cy="83" rx="5" ry="2.8" fill="#ff9ab7" stroke="none"/>
      <path d="M82 79v1m20-1v1m-14 4q4 5 8 0" />
    </g>
    <circle cx="139" cy="106" r="3.5" fill="#f6a9c6"/><circle cx="38" cy="61" r="3.5" fill="#9e83ed"/>
  </svg>
}

const tasks = [
  { id: 1, title: 'Field trip permission slip', grade: '2', offset: -2, sent: -8, subject: 'Second-grade field trip: forms due', sender: 'office@harmonytx.org', action: 'Sign the permission slip and have your child return it to their teacher.' },
  { id: 2, title: 'Math Kangaroo registration', grade: 'All', offset: 1, sent: -3, subject: 'Math Kangaroo registration is open', sender: 'newsletter@harmonytx.org', action: 'Open the Math Kangaroo registration page, select your Harmony campus, and fill out the form for your child.' },
  { id: 3, title: 'Book fair wishlist', grade: 'All', offset: 3, sent: -4, subject: 'Scholastic Book Fair week', sender: 'newsletter@harmonytx.org', action: 'Have your child bring their completed wishlist to the school library.' },
  { id: 4, title: 'School Spelling Bee', grade: '2', offset: 8, sent: -1, subject: 'Update: Spelling Bee date changed', sender: 'office@harmonytx.org', action: 'The Spelling Bee has a new date. Students should check in at the library when they arrive.' },
  { id: 5, title: 'Family activity night', grade: 'All', offset: 11, sent: -5, subject: 'Save the date: family night', sender: 'newsletter@harmonytx.org', action: 'Join the school community in the gym for games and activities.' },
]
type Source = { id: number; subject: string; sender: string; sent: number; action: string; offset?: number }
const dressCode: Source = { id: 6, subject: 'Friday spirit wear guidelines', sender: 'newsletter@harmonytx.org', sent: -6, action: 'On Fridays, students may wear a Harmony spirit shirt with jeans without rips or holes. Closed-toe shoes are still required.' }
const groups = [
  { name: 'Past due', icon: 'alert', tone: 'bg-[#ffe6ec] text-[#862f53]', dot: 'bg-[#ac3e6a]', match: (n: number) => n < 0 },
  { name: 'Due soon', icon: 'clock', tone: 'bg-[#fff1c8] text-[#6d4c0b]', dot: 'bg-[#a66b14]', match: (n: number) => n >= 0 && n <= 3 },
  { name: 'Coming up', icon: 'calendar', tone: 'bg-[#dff7ed] text-[#235944]', dot: 'bg-[#2c7d5e]', match: (n: number) => n > 3 },
] as const
const prompts = ["What’s due this week?", 'When is the Spelling Bee?', 'What can my child wear on Fridays?', 'How do I sign up for Math Kangaroo?']
const nav = [{ title: 'Home', icon: 'home' }, { title: 'Chat', icon: 'chat' }, { title: 'Calendar', icon: 'calendar' }, { title: 'Settings', icon: 'settings' }] as const
type View = typeof nav[number]['title'] | 'Connect Gmail'
const control = 'min-h-11 rounded-xl px-4 text-sm font-extrabold'
const primary = `${control} bg-grape text-white hover:bg-grape-dark`
const secondary = `${control} border border-line bg-white text-grape-dark hover:bg-lavender`
const card = 'overflow-hidden rounded-[20px] border border-line bg-white shadow-[0_2px_0_#eae5fa]'
const muted = 'text-quiet'
const label = 'text-sm font-extrabold tracking-wide'
const dateAfter = (base: Date, days: number) => { const d = new Date(base); d.setDate(d.getDate() + days); return d }
const fmt = (d: Date, options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-US', options).format(d)
const shortDate = (d: Date) => fmt(d, { month: 'short', day: 'numeric' })
const longDate = (d: Date) => fmt(d, { weekday: 'long', month: 'long', day: 'numeric' })
const dateKey = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`

export default function HomePage() {
  const [view, setView] = useState<View>('Home')
  const [today, setToday] = useState(() => new Date(Date.UTC(2026, 9, 12, 12)))
  useEffect(() => { setToday(new Date()) }, [])
  const [filter, setFilter] = useState('All')
  const [grade, setGrade] = useState('2')
  const [reminder, setReminder] = useState('18:00')
  const [connected, setConnected] = useState(false)
  const [senders, setSenders] = useState(['harmonytx.org', 'newsletter@harmonytx.org'])
  const [draftSender, setDraftSender] = useState('')
  const [notice, setNotice] = useState('')
  const [question, setQuestion] = useState('')
  const [conversation, setConversation] = useState<{ question: string; answer: string; sources: Source[] }[]>([])
  const [monthOffset, setMonthOffset] = useState(0)
  const [selectedDay, setSelectedDay] = useState<string | null>(null)
  const [source, setSource] = useState<Source | null>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const header = useRef<HTMLHeadingElement>(null)
  const eligible = (s: Source) => !connected || senders.some(sender => sender.includes('@') ? s.sender === sender : s.sender.endsWith(`@${sender}`))
  const visible = tasks.filter(t => (t.grade === 'All' || t.grade === grade) && eligible(t))
  const recent = [...visible, ...(eligible(dressCode) ? [dressCode] : [])].sort((a, b) => b.sent - a.sent).slice(0, 3)
  const go = (next: View) => {
    setView(next); setNotice('')
    if (view !== next) requestAnimationFrame(() => { header.current?.focus({ preventScroll: true }); window.scrollTo(0, 0) })
  }
  const open = (s: Source) => { setSource(s); dialog.current?.showModal() }
  const ask = (raw: string) => {
    const q = raw.trim()
    if (!q) return
    const lower = q.toLowerCase()
    let sources: Source[] = []
    let answer = "I couldn’t find that in the sample school mail."
    if (/\b(?:what|anything|everything|list)\b.*\bdue\b.*\b(?:this week|next 7 days)\b/.test(lower)) {
      const remaining = lower.includes('next 7 days') ? 6 : (7 - today.getDay()) % 7
      sources = visible.filter(t => t.offset >= 0 && t.offset <= remaining)
      if (sources.length) answer = visible.filter(t => sources.includes(t)).map(t => `${shortDate(dateAfter(today, t.offset))} — ${t.title}.`).join('\n')
    } else if (/spelling bee/.test(lower) && /date|when|change/.test(lower)) {
      const t = visible.find(t => t.id === 4)
      if (t) { sources = [t]; answer = `The Spelling Bee moved to ${longDate(dateAfter(today, t.offset))}. Students should check in at the library when they arrive.` }
    } else if (/dress code|spirit wear|\bwear\b/.test(lower) && /friday/.test(lower) && eligible(dressCode)) {
      sources = [dressCode]; answer = dressCode.action
    } else if (/math kangaroo/.test(lower) && /register|registration|sign up|when|deadline/.test(lower)) {
      const t = visible.find(t => t.id === 2)
      if (t) { sources = [t]; answer = `Sign up by ${longDate(dateAfter(today, t.offset))}. ${t.action}` }
    }
    setConversation(c => [...c, { question: q, answer, sources }]); setQuestion(''); go('Chat')
  }
  const addSender = (e: FormEvent) => {
    e.preventDefault()
    const value = draftSender.trim().toLowerCase()
    if (!/^(?:[a-z0-9._%+-]+@)?[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(value)) { setNotice('Enter a valid email address or domain.'); return }
    if (senders.includes(value)) { setNotice('That sender is already in your list.'); return }
    setSenders([...senders, value]); setDraftSender(''); setNotice('Sample sender added.')
  }
  const sourceRow = (s: Source) => <button key={s.id} type="button" onClick={() => open(s)} className="flex min-h-14 w-full items-center gap-3 rounded-lg py-2 text-left hover:bg-paper">
    <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-lavender text-grape-dark"><Icon name="mail" size={17}/></span>
    <span className="min-w-0 flex-1"><span className="block text-sm font-semibold leading-snug">{s.subject}</span><span className={`mt-1 block text-sm ${muted}`}>{shortDate(dateAfter(today, s.sent))}</span></span><Icon name="right" size={15}/>
  </button>
  const taskRow = (t: typeof tasks[number]) => <button key={t.id} type="button" onClick={() => open(t)} className="flex min-h-[70px] w-full items-center gap-3 border-t border-line px-4 py-3 text-left hover:bg-paper focus-visible:outline-offset-[-3px] sm:px-5">
    <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${['bg-[#def2ff] text-[#225878]', 'bg-[#fff0bf] text-[#6d4c0b]', 'bg-lavender text-grape-dark', 'bg-[#ffe6ec] text-[#862f53]', 'bg-[#dff7ed] text-[#235944]'][t.id - 1]}`}><Icon name={(['bus', 'star', 'book', 'sparkle', 'calendar'] as const)[t.id - 1]} size={19}/></span>
    <span className="min-w-0 flex-1"><span className="block text-base font-extrabold leading-snug">{t.title}</span><span className={`mt-0.5 block text-sm ${muted}`}>{t.grade === 'All' ? 'All grades' : `Grade ${t.grade}`} <span aria-hidden="true">·</span> {t.offset > 3 ? 'School event' : t.id < 3 ? 'Parent action' : 'Bring to school'}</span></span>
    <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-extrabold ${groups.find(g => g.match(t.offset))?.tone}`}>{shortDate(dateAfter(today, t.offset))}</span><span className="hidden text-grape sm:block"><Icon name="right" size={16}/></span>
  </button>
  const month = new Date(today.getFullYear(), today.getMonth() + monthOffset, 1)
  const lastDay = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  const monthTasks = visible.filter(t => {
    const d = dateAfter(today, t.offset)
    return selectedDay ? selectedDay === dateKey(d) : d.getMonth() === month.getMonth() && d.getFullYear() === month.getFullYear()
  })

  return <div className="min-h-screen bg-paper font-sans text-ink lg:grid lg:grid-cols-[228px_minmax(0,1fr)]">
    <aside className="flex flex-col border-b border-line bg-white px-4 pb-2 pt-[max(2.25rem,calc(env(safe-area-inset-top,0px)+0.75rem))] sm:pt-4 lg:sticky lg:top-0 lg:h-screen lg:border-r lg:border-b-0 lg:pb-5 lg:pt-7">
      <button type="button" onClick={() => go('Home')} aria-label="School Post home" className="flex min-h-11 w-fit items-center gap-2.5 rounded-xl px-1 text-left lg:mb-10"><PostMark/><span><span className="block font-display text-[27px] leading-none font-extrabold tracking-tight">School <span className="text-grape">Post</span></span><span className={`mt-0.5 block text-sm ${muted}`}>Parent dashboard</span></span></button>
      <p className={`mb-2 hidden px-3 text-quiet lg:block ${label}`}>Explore</p>
      <nav aria-label="Workspace" className="mt-3 grid grid-cols-4 gap-1 lg:mt-0 lg:flex lg:flex-col">
        {nav.map(n => <button key={n.title} type="button" aria-current={view === n.title ? 'page' : undefined} onClick={() => go(n.title)} className={`flex min-h-11 flex-col items-center justify-center gap-1 rounded-xl px-1 py-1.5 text-sm font-extrabold sm:flex-row sm:gap-2 sm:px-3 lg:justify-start lg:gap-3 ${view === n.title ? 'bg-lavender text-grape-dark' : 'text-quiet hover:bg-paper'}`}><Icon name={n.icon} size={19}/>{n.title}</button>)}
      </nav>
      <div className="mt-auto hidden lg:block">
        <div className="rounded-2xl border border-[#f1df9f] bg-[#fff5d5] p-3.5">
          <div className="flex items-center gap-2 text-sm font-extrabold text-[#6d4c0b]"><Icon name="shield" size={17}/> Demo mode</div>
          <p className={`mt-1 text-sm leading-5 ${muted}`}>Sample mail only. No inbox access.</p>
        </div>
        <div className="mt-4 flex items-center gap-2.5 border-t border-line px-1 pt-4"><span className="grid size-9 shrink-0 place-items-center rounded-full bg-[#def4eb] text-[#235944]"><Icon name="star" size={19}/></span><div><p className="text-sm font-extrabold">Your student</p><p className={`text-sm ${muted}`}>{grade === 'K' ? 'Kindergarten' : `Grade ${grade}`}</p></div></div>
      </div>
    </aside>

    <div className="min-w-0">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex min-h-[70px] max-w-[1440px] items-center justify-between gap-3 px-4 sm:px-7 lg:px-9">
          <p className="flex items-center gap-2 text-sm font-extrabold"><span className="grid size-8 shrink-0 place-items-center rounded-lg bg-[#def2ff] text-[#225878]"><Icon name="book" size={16}/></span> Harmony Public Schools</p>
          <button type="button" className={`${secondary} inline-flex shrink-0 items-center gap-2 px-3 whitespace-nowrap sm:px-4`} onClick={() => go('Connect Gmail')}><Icon name={connected ? 'check' : 'mail'} size={17}/>{connected ? 'Demo Gmail' : 'Connect Gmail'}</button>
        </div>
      </header>
      <main className="mx-auto max-w-[1440px] px-4 pt-6 pb-10 sm:px-7 lg:px-9 lg:pt-8">
        {view === 'Home' ? <>
          <section className="grid grid-cols-[minmax(0,1fr)_minmax(0,0.65fr)] items-center gap-x-1 overflow-hidden rounded-[26px] bg-gradient-to-br from-[#5639ce] to-[#634bd2] p-4 text-white shadow-[0_4px_0_#3e2aab] sm:min-h-[244px] sm:gap-x-4 sm:px-8 sm:py-4">
            <p className={`${label} col-span-2 mb-2 inline-flex w-fit items-center gap-2 self-end rounded-full bg-white px-3 py-1 text-grape-dark sm:col-span-1`}><Icon name="calendar" size={15}/>{longDate(today)}</p>
            <div className="col-start-1 row-start-2 self-start">
              <h1 ref={header} tabIndex={-1} className="font-display text-[34px] leading-[1.02] font-extrabold tracking-tight sm:text-[48px] xl:text-[58px]">School week at a glance</h1>
              <p className="mt-1.5 max-w-[370px] text-sm leading-5 font-semibold sm:text-base sm:leading-6">Keep up with your child’s deadlines, school events, and important notes.</p>
            </div>
            <div className="col-start-2 row-start-2 grid self-center sm:row-span-3 sm:row-start-1"><HeroArt/></div>
            <button type="button" onClick={() => go('Chat')} className={`${control} col-span-2 mt-4 inline-flex w-fit items-center gap-2 self-start bg-[#ffdd70] text-[#342655] shadow-[0_3px_0_#3e2aab] hover:bg-[#ffe995] focus-visible:outline-white sm:col-span-1`}><Icon name="sparkle" size={18}/> Ask SchoolPost <Icon name="arrow" size={16}/></button>
          </section>

          <div className="mt-7 grid items-start gap-6 min-[850px]:grid-cols-[minmax(0,1fr)_278px] xl:grid-cols-[minmax(0,1fr)_320px] 2xl:grid-cols-[minmax(0,1fr)_350px]">
            <section>
              <div className="mb-4 flex flex-wrap items-end justify-between gap-3"><div><h2 className="font-display text-[34px] leading-none font-extrabold tracking-tight">School priorities</h2><p className={`mt-1.5 text-sm ${muted}`}>What needs your attention, in date order.</p></div><button type="button" onClick={() => go('Calendar')} className={`${secondary} inline-flex items-center gap-2`}><Icon name="calendar" size={16}/> Calendar</button></div>
              <div aria-label="Filter priorities" className="mb-4 grid grid-cols-2 gap-2 min-[450px]:grid-cols-4">
                {['All', ...groups.map(g => g.name)].map(name => {
                  const g = groups.find(x => x.name === name)
                  return <button key={name} type="button" aria-pressed={filter === name} onClick={() => setFilter(name)} className={`flex min-h-11 items-center justify-center gap-1.5 rounded-xl border px-2 text-sm font-extrabold ${filter === name ? 'border-grape bg-lavender text-grape-dark' : 'border-line bg-white text-quiet hover:bg-lavender'}`}>{g && <span className={`size-1.5 shrink-0 rounded-full ${g.dot}`}/>} {name}<span className="rounded-full bg-paper px-1.5 py-0.5 text-xs font-extrabold text-ink">{g ? visible.filter(t => g.match(t.offset)).length : visible.length}</span></button>
                })}
              </div>
              <div className="space-y-3">
                {groups.filter(g => filter === 'All' || g.name === filter).map(g => {
                  const items = visible.filter(t => g.match(t.offset))
                  return <div key={g.name} className={card}>
                    <div className={`flex items-center gap-2.5 px-4 py-2.5 sm:px-5 ${g.tone}`}><span className="grid size-7 place-items-center rounded-lg bg-white"><Icon name={g.icon} size={16}/></span><h3 className="text-base font-extrabold">{g.name}</h3><span className="ml-auto text-sm font-bold">{items.length} {items.length === 1 ? 'item' : 'items'}</span></div>
                    {items.length ? items.map(taskRow) : <p className={`border-t border-line px-5 py-4 text-sm ${muted}`}>Nothing on this list yet.</p>}
                  </div>
                })}
              </div>
            </section>
            <aside className="grid gap-4 md:grid-cols-2 min-[850px]:grid-cols-1">
              <section className="relative overflow-hidden rounded-[22px] border border-[#f0df9f] bg-[#fff5d5] p-5 shadow-[0_2px_0_#f4e7b5]">
                <span aria-hidden="true" className="pointer-events-none absolute top-4 right-4 rotate-12 text-[#eac867]"><Icon name="star" size={36}/></span>
                <span className="grid size-10 -rotate-6 place-items-center rounded-xl bg-[#ffdc72] text-[#604819]"><Icon name="sparkle" size={22}/></span>
                <h2 className="mt-3 font-display text-[28px] leading-none font-extrabold tracking-tight">Ask SchoolPost</h2>
                <p className={`mt-1.5 text-sm leading-5 ${muted}`}>Get quick answers from sample school emails, with sources you can check.</p>
                <div className="mt-4 grid gap-2">{[prompts[0], prompts[2], prompts[3]].map(p => <button key={p} type="button" onClick={() => ask(p)} className="flex min-h-11 items-center justify-between gap-2 rounded-xl border border-[#ebdca8] bg-[#fffdf5] px-3 py-2 text-left text-sm font-extrabold text-ink hover:border-grape"><span>{p}</span><Icon name="arrow" size={16}/></button>)}</div>
              </section>
              <section className={`${card} p-5`}><h2 className="font-display text-[26px] leading-none font-extrabold tracking-tight">School mail</h2><p className={`mt-1.5 text-sm ${muted}`}>Open a sample note from school.</p><div className="mt-2 divide-y divide-line">{recent.length ? recent.map(sourceRow) : <p className={`py-3 text-sm ${muted}`}>No matching sample mail.</p>}</div></section>
            </aside>
          </div>
        </> : <>
          <section className={`grid grid-cols-[minmax(0,1fr)_clamp(78px,27vw,165px)] items-center gap-2 rounded-[24px] border border-line px-4 py-3 sm:px-7 ${banner[view].tone}`}>
            <div className="min-w-0"><p className={`${label} mb-1 text-grape-dark`}>{banner[view].tag}</p><h1 ref={header} tabIndex={-1} className="font-display text-[32px] leading-none font-extrabold tracking-tight sm:text-5xl">{banner[view].title}</h1><p className={`mt-2 max-w-lg text-sm leading-5 ${muted}`}>{banner[view].description}</p></div>
            <Sticker view={view}/>
          </section>
          {view === 'Chat' && <div className="mt-5 max-w-3xl">
            <section aria-label="Conversation" className={`${card} space-y-5 p-4 sm:p-6`}>
              {!conversation.length && <div className="rounded-xl bg-[#fff5d5] p-4 text-sm"><p className="flex items-center gap-2 text-base font-extrabold"><Icon name="sparkle" size={19}/> What would you like to check?</p><p className={`mt-1 ${muted}`}>Choose a suggested question or ask about the sample school mail.</p></div>}
              <div aria-live="polite" className="space-y-5">{conversation.map((turn, i) => <article key={i} className="space-y-3">
                <p className="ml-auto w-fit max-w-full rounded-2xl rounded-br-sm bg-grape px-4 py-3 text-base font-bold text-white [overflow-wrap:anywhere]">{turn.question}</p>
                <div className="rounded-2xl rounded-tl-sm bg-lavender p-4"><p className="flex items-center gap-2 text-sm font-extrabold text-grape-dark"><Icon name="sparkle" size={17}/>SchoolPost</p><p className="mt-2 text-base leading-6 whitespace-pre-line">{turn.answer}</p>{turn.sources.length > 0 && <div className="mt-3 border-t border-line pt-2"><p className={`mb-1 text-grape-dark ${label}`}>Where I found it</p>{turn.sources.map(sourceRow)}</div>}</div>
              </article>)}</div>
              <div className="flex flex-wrap gap-2" aria-label="Suggested questions">{prompts.map(p => <button key={p} type="button" className={secondary} onClick={() => ask(p)}>{p}</button>)}</div>
              <form className="flex items-center gap-2 border-t border-line pt-4" onSubmit={e => { e.preventDefault(); ask(question) }}>
                <label htmlFor="question" className="sr-only">Ask a question</label><input id="question" maxLength={300} value={question} onChange={e => setQuestion(e.target.value)} placeholder="Ask about school…" className="min-h-11 min-w-0 flex-1 rounded-xl border border-line px-3 text-base"/><button type="submit" aria-label="Send question" disabled={!question.trim()} className={`${primary} grid place-items-center disabled:cursor-not-allowed disabled:bg-lavender disabled:text-quiet`}><Icon name="send" size={18}/></button>
              </form>
            </section>
          </div>}
          {view === 'Calendar' && <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
            <section className={`${card} p-3 sm:p-5`} aria-label="Calendar">
              <div className="mb-4 flex items-center justify-between gap-2"><button type="button" aria-label="Previous month" onClick={() => { setMonthOffset(monthOffset - 1); setSelectedDay(null) }} className={`${secondary} !px-3`}><Icon name="left" size={17}/></button><h2 className="text-center font-display text-xl font-bold sm:text-2xl">{fmt(month, { month: 'long', year: 'numeric' })}</h2><button type="button" aria-label="Next month" onClick={() => { setMonthOffset(monthOffset + 1); setSelectedDay(null) }} className={`${secondary} !px-3`}><Icon name="right" size={17}/></button></div>
              <div className="grid grid-cols-7 text-center">{['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map(d => <span key={d} className={`py-2 text-xs font-bold ${muted}`}>{d}</span>)}
                {Array.from({ length: month.getDay() }, (_, i) => <div key={`empty-${i}`} />)}
                {Array.from({ length: lastDay }, (_, i) => {
                  const d = new Date(month.getFullYear(), month.getMonth(), i+1)
                  const key = dateKey(d)
                  const matches = visible.filter(t => dateKey(dateAfter(today, t.offset)) === key)
                  return <button type="button" key={key} aria-pressed={selectedDay === key} aria-current={key === dateKey(today) ? 'date' : undefined} aria-label={`${longDate(d)}, ${matches.length} items`} onClick={() => setSelectedDay(selectedDay === key ? null : key)} className={`relative min-h-12 rounded-lg border border-line p-1 text-base font-extrabold sm:min-h-16 ${selectedDay === key ? 'bg-grape text-white' : key === dateKey(today) ? 'bg-[#fff1c8] text-[#6d4c0b]' : 'hover:bg-lavender'}`}>{i+1}{matches.length > 0 && <span className={`mx-auto mt-1 block size-1.5 rounded-full ${selectedDay === key ? 'bg-white' : 'bg-grape'}`}/>}</button>
                })}
              </div>
            </section>
            <section className={`${card} self-start`}><h2 className="px-4 py-3 font-display text-xl font-bold">{selectedDay ? 'Selected day' : 'This month'}</h2>{monthTasks.length ? monthTasks.map(taskRow) : <p className={`px-4 pb-4 text-sm ${muted}`}>No school items to show.</p>}</section>
          </div>}
          {view === 'Settings' && <section className={`${card} mt-5 max-w-2xl p-5 sm:p-6`}>
            <h2 className="font-display text-2xl font-bold">Family preferences</h2><p className={`mt-1 text-sm ${muted}`}>Changes apply to this demo session. No reminders are sent.</p>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <label className="grid gap-2 text-sm font-bold">Child’s grade<select value={grade} onChange={e => setGrade(e.target.value)} className="min-h-11 rounded-xl border border-line px-3 text-sm"><option value="K">Kindergarten</option>{Array.from({ length: 12 }, (_, i) => <option key={i+1} value={`${i+1}`}>Grade {i+1}</option>)}</select></label>
              <label className="grid gap-2 text-sm font-bold">Reminder time<input type="time" value={reminder} onChange={e => setReminder(e.target.value)} className="min-h-11 min-w-0 rounded-xl border border-line px-3 text-sm"/></label>
            </div>
            <div className="mt-6 border-t border-line pt-5"><h2 className="font-display text-xl font-bold">Gmail connection</h2><p className={`mt-1 text-sm ${muted}`}>{connected ? 'A sample account is connected in this preview.' : 'No sample account is connected.'}</p><div className="mt-3 flex flex-wrap gap-2"><button type="button" className={secondary} onClick={() => go('Connect Gmail')}>{connected ? 'Manage school senders' : 'Preview Gmail setup'}</button>{connected && <button type="button" className={secondary} onClick={() => { setConnected(false); setNotice('Sample account disconnected.') }}>Disconnect demo account</button>}</div></div>
          </section>}
          {view === 'Connect Gmail' && <section className={`${card} mt-5 max-w-2xl p-5 sm:p-6`}>
            <span className="grid size-11 place-items-center rounded-xl bg-lavender text-grape-dark"><Icon name="mail"/></span>
            <h2 className="mt-3 font-display text-2xl font-bold">Choose your school senders</h2><p className={`mt-1 text-sm leading-6 ${muted}`}>Try the read-only setup using a sample account. This prototype never opens, sends, or deletes real email.</p>
            <ul className="mt-4 space-y-2">{senders.map(s => <li key={s} className="flex items-center gap-2 rounded-xl bg-paper pl-3 text-sm"><Icon name="mail" size={17}/><span className="min-w-0 flex-1 break-all font-semibold">{s}</span><button type="button" aria-label={`Remove ${s}`} onClick={() => setSenders(senders.filter(x => x !== s))} className="grid size-11 shrink-0 place-items-center rounded-xl text-grape-dark hover:bg-lavender"><Icon name="close" size={17}/></button></li>)}</ul>
            <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={addSender}><label className="grid min-w-[160px] flex-1 gap-2 text-sm font-bold">Email or domain<input value={draftSender} onChange={e => setDraftSender(e.target.value)} placeholder="school.example.org" className="min-h-11 w-full rounded-xl border border-line px-3 text-sm font-normal"/></label><button className={secondary} type="submit">Add sender</button></form>
            <button type="button" className={`${primary} mt-5 inline-flex items-center gap-2 disabled:bg-lavender disabled:text-quiet`} disabled={!senders.length} onClick={() => { setConnected(true); setNotice('Sample account connected. No real Gmail account was accessed.') }}><span aria-hidden="true" className="grid size-5 place-items-center rounded-full bg-white text-xs font-bold text-grape-dark">G</span>{connected ? 'Demo account connected' : 'Sign in with Google (demo)'}</button>
          </section>}
          {notice && <p role="status" className="mt-4 text-sm font-semibold text-grape-dark">{notice}</p>}
        </>}
      </main>
    </div>
    <dialog ref={dialog} aria-labelledby="source-title" className="fixed inset-0 m-auto w-[min(34rem,calc(100%-2rem))] rounded-[22px] border border-line bg-white p-5 text-ink shadow-xl backdrop:bg-ink/55 sm:p-6">
      <div className="flex items-start justify-between gap-3"><div><p className={`${label} text-grape-dark`}>Sample school mail</p><h2 id="source-title" className="mt-2 font-display text-2xl font-bold">{source?.subject}</h2></div><form method="dialog"><button type="submit" aria-label="Close source email" className="grid size-11 place-items-center rounded-xl bg-lavender text-grape-dark"><Icon name="close"/></button></form></div>
      {source && <><p className={`mt-3 break-all text-sm ${muted}`}>{source.sender} · {longDate(dateAfter(today, source.sent))}</p><div className="mt-4 border-t border-line pt-4 text-base leading-6"><p>{source.action}</p>{source.offset !== undefined && <p className="mt-2 font-extrabold">Mark your calendar: {longDate(dateAfter(today, source.offset))}</p>}</div></>}
    </dialog>
  </div>
}
