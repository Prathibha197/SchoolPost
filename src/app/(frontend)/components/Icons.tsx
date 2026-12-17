const paths = {
  home: 'M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',
  chat: 'M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.4-4.2A8.5 8.5 0 1 1 21 11.5Z M8 11h8m-8 4h5',
  calendar:
    'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm-2 5h18M8 3v4m8-4v4',
  settings:
    'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Zm-2-5h4l.6 2.2 2 .9 2-.9 2.2 2.8-1.3 1.8.4 2.2 2 1-.9 3.5-2.3.2-1.4 1.6.1 2.3-3.4 1.2-1.5-1.8h-2l-1.5 1.8-3.4-1.2.1-2.3-1.4-1.6-2.3-.2L2 13l2-1 .4-2.2-1.3-1.8L5.3 5.2l2 .9 2-.9z',
  review:
    'M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2M9 5a2 2 0 0 0 2 2h2a2 2 0 0 0 2-2M9 5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2m-6 9 2 2 4-4',
  mail: 'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm-2 2 10 7L22 7',
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  right: 'm9 5 7 7-7 7',
  left: 'm15 5-7 7 7 7',
  clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm0-15v5l3 2',
  alert: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm0-15v6m0 4h.01',
  sparkle:
    'M12 2c1.2 6 3.8 8.8 10 10-6.2 1.2-8.8 4-10 10C10.8 16 8.2 13.2 2 12 8.2 10.8 10.8 8 12 2Z',
  book: 'M12 6v15m0-15C9 3 5 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-3-1-7-1-10 2Z',
  shield: 'M12 2 3 6v5c0 6 5 10 9 11 4-1 9-5 9-11V6l-9-4Zm-4 10 3 3 5-6',
  check: 'm5 12 4 4L19 6',
  close: 'm6 6 12 12M18 6 6 18',
  send: 'm3 3 18 9-18 9 3-9-3-9Zm3 9h15',
  star: 'm12 2 3 6 7 .9-5 5 1.1 7-6.1-3.3L5.9 21 7 14l-5-5L9 8z',
  bus: 'M5 17H3V6a3 3 0 0 1 3-3h10l5 7v7h-2m-10 0h6M3 10h18M8 3v7m6-7v7M7 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z',
  link: 'M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71',
  refresh:
    'M21 12a9 9 0 0 1-15.5 6.36M3 12a9 9 0 0 1 15.5-6.36M21 3v6h-6M3 21v-6h6',
  users:
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm13 10v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
} as const

export type IconName = keyof typeof paths

export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="shrink-0"
    >
      <path d={paths[name]} />
    </svg>
  )
}

export function HeroArt() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 410 264"
      fill="none"
      className="pointer-events-none h-auto w-full max-w-[460px] justify-self-end max-sm:scale-[1.12]"
    >
      <path
        d="M18 188c29 23 70 12 70-13 0-22-32-32-39-7-7 24 38 62 118 61 107-2 178-42 226-103"
        stroke="#cdbdff"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeDasharray="4 9"
      />
      <circle cx="225" cy="132" r="98" fill="#9f87ff" fillOpacity=".48" />
      <g
        transform="rotate(12 225 139)"
        stroke="#302366"
        strokeWidth="3.5"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path
          d="M137 111h164a13 13 0 0 1 13 13v80a13 13 0 0 1-13 13H137a13 13 0 0 1-13-13v-80a13 13 0 0 1 13-13Z"
          fill="#392592"
          stroke="none"
          transform="translate(8 10)"
        />
        <path
          d="m124 127 84-49a22 22 0 0 1 22 0l84 49v77a13 13 0 0 1-13 13H137a13 13 0 0 1-13-13Z"
          fill="#80dcbd"
        />
        <rect x="151" y="52" width="136" height="124" rx="16" fill="#fffdf1" />
        <path d="M152 84h134V68a15 15 0 0 0-15-15H167a15 15 0 0 0-15 15Z" fill="#ff9ab7" />
        <path d="M181 44v19m76-19v19" strokeWidth="6" />
        <path d="M174 105h91m-91 15h91" stroke="#cdc2f1" strokeWidth="2" />
        <path
          d="m124 127 95 57 95-57v77a13 13 0 0 1-13 13H137a13 13 0 0 1-13-13Z"
          fill="#93ebd1"
        />
        <path d="m129 211 73-52a29 29 0 0 1 34 0l73 52" fill="#aaf3df" />
        <ellipse cx="188" cy="192" rx="8" ry="4" fill="#ff9fbb" stroke="none" />
        <ellipse cx="250" cy="192" rx="8" ry="4" fill="#ff9fbb" stroke="none" />
        <path d="M197 185v-2m44 2v-2m-30 9q8 10 16 0" strokeWidth="4" />
        <path
          d="m219 92 5 11 12 2-8 8 2 12-11-6-11 6 2-12-8-8 12-2Z"
          fill="#ffdf70"
          strokeWidth="2.5"
        />
      </g>
      <path
        d="m110 55 7 14 16 2-12 11 3 16-14-8-14 8 3-16-12-11 16-2Z"
        fill="#ffde6d"
        stroke="#fff9e8"
        strokeWidth="4"
        strokeLinejoin="round"
        transform="rotate(-15 110 77)"
      />
      <path
        d="m333 54 49-24-26 49-6-18-17-7Z"
        fill="#ffc7df"
        stroke="#fff"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      <path d="m351 61 30-30" stroke="#9b548e" strokeWidth="2" />
      <path
        d="M76 112c1 8 5 12 13 13-8 1-12 5-13 13-1-8-5-12-13-13 8-1 12-5 13-13Zm277 46c2 11 6 15 17 17-11 2-15 6-17 17-2-11-6-15-17-17 11-2 15-6 17-17Z"
        fill="#ffde6d"
      />
      <circle cx="143" cy="39" r="4" fill="#ffb9d8" />
      <circle cx="383" cy="101" r="4" fill="#ffd879" />
      <circle cx="98" cy="210" r="4" fill="#ffb9d8" />
    </svg>
  )
}

export function PostMark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 48 48" className="size-11 shrink-0" fill="none">
      <rect x="2" y="3" width="43" height="43" rx="13" fill="#4f36bf" />
      <g transform="rotate(-9 23 26)" stroke="#302366" strokeWidth="1.7" strokeLinejoin="round">
        <rect x="10" y="17" width="27" height="20" rx="4" fill="#aaf3df" />
        <path d="m11 20 13 9 12-9" />
        <path d="M20 31v.2m8-.2v.2m-6 2q2 2 4 0" strokeLinecap="round" />
      </g>
      <path
        d="m35 5 2.1 4.1 4.6.7-3.3 3.2.8 4.6-4.2-2.2-4.2 2.2.8-4.6-3.3-3.2 4.6-.7Z"
        fill="#ffdb72"
        stroke="#fff8de"
        strokeWidth="1.3"
      />
    </svg>
  )
}

export const BANNER_CONFIG = {
  'Needs review': {
    title: 'Needs review',
    tag: 'Quick parent check',
    description:
      'Items with missing dates, unclear grades, or details inside images and links.',
    tone: 'bg-[#fff1c8]',
    halo: '#ffe296',
  },
  Chat: {
    title: 'Ask SchoolPost',
    tag: 'School mail assistant',
    description: 'Get answers about deadlines, events, and school policies.',
    tone: 'bg-lavender',
    halo: '#ddd1ff',
  },
  Calendar: {
    title: 'School calendar',
    tag: 'Plan ahead',
    description: 'See your child’s due dates and school events together.',
    tone: 'bg-[#e2f7ee]',
    halo: '#c7efde',
  },
  Settings: {
    title: 'Settings',
    tag: 'Family preferences',
    description: 'Manage your child’s grade, time zone, reminders, and Gmail setup.',
    tone: 'bg-[#fff3cf]',
    halo: '#ffe7a1',
  },
  'Connect Gmail': {
    title: 'Connect Gmail',
    tag: 'School email setup',
    description: 'Choose the school senders you want to follow with read-only access.',
    tone: 'bg-[#ffe9f1]',
    halo: '#ffd3e4',
  },
} as const

export type BannerView = keyof typeof BANNER_CONFIG

export function Sticker({ view }: { view: BannerView }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 176 126"
      fill="none"
      className="pointer-events-none w-full max-w-[170px] justify-self-end"
    >
      <circle cx="88" cy="63" r="48" fill={BANNER_CONFIG[view].halo} />
      <path
        d="M15 94c21 19 109 20 146-13"
        stroke="#7c64c7"
        strokeWidth="2"
        strokeDasharray="3 6"
        strokeLinecap="round"
      />
      <path
        d="m21 35 3 6 7 1-5 4 1 7-6-4-6 4 1-7-5-4 7-1Zm131-12 3 6 7 1-5 4 1 7-6-4-6 4 1-7-5-4 7-1Z"
        fill="#ffdc71"
        stroke="#fff"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <g
        transform="rotate(8 88 62)"
        stroke="#302366"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {view === 'Needs review' && (
          <>
            <rect x="52" y="29" width="76" height="74" rx="12" fill="#fffdf0" />
            <path d="M68 47h42m-42 13h28" stroke="#7654af" strokeWidth="2.5" />
            <circle cx="116" cy="40" r="14" fill="#ff9ab7" />
            <path d="M116 34v6m0 4h.01" stroke="#302366" strokeWidth="2.5" />
          </>
        )}
        {view === 'Chat' && (
          <>
            <path
              d="M49 43a12 12 0 0 1 12-12h63a12 12 0 0 1 12 12v37a12 12 0 0 1-12 12H81l-25 14 5-14a12 12 0 0 1-12-12Z"
              fill="#f0c4ff"
            />
            <path d="M74 51h30m-24 8h19" stroke="#7654af" strokeWidth="2" />
          </>
        )}
        {view === 'Calendar' && (
          <>
            <rect x="50" y="30" width="84" height="70" rx="12" fill="#fffdf0" />
            <path d="M51 51h82V42a11 11 0 0 0-11-11H62a11 11 0 0 0-11 11Z" fill="#ff9ab7" />
            <path d="M70 25v13m44-13v13" />
            <path d="M72 60h40" stroke="#c7b9e7" strokeWidth="2" />
          </>
        )}
        {view === 'Settings' && (
          <>
            <rect x="57" y="29" width="70" height="76" rx="10" fill="#fffdf0" />
            <rect x="76" y="23" width="32" height="14" rx="5" fill="#ff9ab7" />
            <path
              d="m69 52 4 4 7-8m9 5h22m-42 11 4 4 7-8m9 5h22"
              stroke="#4f36bf"
              strokeWidth="2.5"
            />
          </>
        )}
        {view === 'Connect Gmail' && (
          <>
            <rect x="51" y="41" width="86" height="58" rx="11" fill="#97e6ce" />
            <path d="m53 47 32 21a14 14 0 0 0 18 0l32-21" fill="#b8f5e4" />
            <path d="m68 44-9-13 36 8-16 6-6 12Z" fill="#ffdc71" />
          </>
        )}
        <ellipse cx="76" cy="83" rx="5" ry="2.8" fill="#ff9ab7" stroke="none" />
        <ellipse cx="109" cy="83" rx="5" ry="2.8" fill="#ff9ab7" stroke="none" />
        <path d="M82 79v1m20-1v1m-14 4q4 5 8 0" />
      </g>
      <circle cx="139" cy="106" r="3.5" fill="#f6a9c6" />
      <circle cx="38" cy="61" r="3.5" fill="#9e83ed" />
    </svg>
  )
}
