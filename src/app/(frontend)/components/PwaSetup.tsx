'use client'

import { useEffect } from 'react'

export default function PwaSetup() {
  useEffect(() => {
    if (typeof window === 'undefined' || !('serviceWorker' in navigator)) return
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      // Service worker registration can fail on untrusted self-signed origins; ignore safely
    })
  }, [])

  return null
}
