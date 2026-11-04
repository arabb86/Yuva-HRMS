import { useEffect, useState } from 'react'

/** Light / dark / follow the system. The choice is a per-browser convenience, so localStorage is fine. */
export type ThemeChoice = 'system' | 'light' | 'dark'
const KEY = 'yuva-theme'
const EVENT = 'yuva-theme-change'

export function getTheme(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'
  }
}

export function applyTheme(choice: ThemeChoice) {
  const root = document.documentElement
  if (choice === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', choice)
  try {
    if (choice === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, choice)
  } catch {
    /* storage unavailable: the choice lasts for this page only */
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: choice }))
}

/** Current theme choice, kept in sync wherever it's changed (switch, command search). */
export function useTheme(): [ThemeChoice, (choice: ThemeChoice) => void] {
  const [theme, setTheme] = useState<ThemeChoice>(getTheme)
  useEffect(() => {
    const onChange = (e: Event) => setTheme((e as CustomEvent<ThemeChoice>).detail)
    window.addEventListener(EVENT, onChange)
    return () => window.removeEventListener(EVENT, onChange)
  }, [])
  return [theme, applyTheme]
}
