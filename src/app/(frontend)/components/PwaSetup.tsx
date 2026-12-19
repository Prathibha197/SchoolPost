'use client'

import { useEffect } from 'react'

interface CapacitorBridge {
  isNativePlatform?: () => boolean
  Plugins?: {
    StatusBar?: {
      setStyle?: (opts: { style: 'DARK' | 'LIGHT' | 'DEFAULT' }) => Promise<void>
      setBackgroundColor?: (opts: { color: string }) => Promise<void>
      setOverlaysWebView?: (opts: { overlay: boolean }) => Promise<void>
    }
  }
}

export default function PwaSetup() {
  useEffect(() => {
    if (typeof window === 'undefined') return

    const cap = (window as unknown as { Capacitor?: CapacitorBridge }).Capacitor
    if (cap?.isNativePlatform?.()) {
      const statusBar = cap.Plugins?.StatusBar
      if (statusBar) {
        statusBar.setOverlaysWebView?.({ overlay: false }).catch(() => {})
        statusBar.setBackgroundColor?.({ color: '#ffffff' }).catch(() => {})
        statusBar.setStyle?.({ style: 'LIGHT' }).catch(() => {})
      }
      return
    }

    if (!('serviceWorker' in navigator)) return
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      // Service worker registration can fail on untrusted self-signed origins; ignore safely
    })
  }, [])

  return null
}
