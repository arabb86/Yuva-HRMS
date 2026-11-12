import { useEffect, useState } from 'react'
import { motion, useReducedMotion } from 'motion/react'

/**
 * Types text out letter by letter with a blinking caret (adapted from a motion.dev example).
 * Adapted for the HRMS:
 * - It renders inside the caller's own heading, in the heading's own font (Outfit), not monospace.
 * - The caret is YUVA orange.
 * - Parts can carry their own class, so the name can stay in brand indigo.
 * - Screen readers and tests get the full text at once; only the visible copy is typed.
 * - The full text is laid out invisibly underneath, so the line never changes size while typing.
 * - With reduced motion, or when `animate` is false, the text simply appears.
 */
export type TypewriterPart = { text: string; className?: string }

export function Typewriter({ parts, speed = 55, animate = true }: { parts: TypewriterPart[]; speed?: number; animate?: boolean }) {
  const reduced = useReducedMotion()
  const total = parts.reduce((n, p) => n + p.text.length, 0)
  const typing = animate && !reduced
  const [count, setCount] = useState(typing ? 0 : total)

  useEffect(() => {
    if (count >= total) return
    const t = window.setTimeout(() => setCount((c) => c + 1), speed)
    return () => window.clearTimeout(t)
  }, [count, total, speed])

  const full = parts.map((p) => p.text).join('')
  let left = count
  const shown = parts.map((p, i) => {
    const take = Math.max(0, Math.min(p.text.length, left))
    left -= take
    return take > 0 ? <span key={i} className={p.className}>{p.text.slice(0, take)}</span> : null
  })
  const done = count >= total

  return (
    <span className="relative inline-block max-w-full align-top">
      <span className="sr-only">{full}</span>
      {/* The finished line, invisible: it holds the space so nothing below moves while typing. */}
      <span aria-hidden className="invisible">
        {parts.map((p, i) => <span key={i} className={p.className}>{p.text}</span>)}
      </span>
      <span aria-hidden className="absolute inset-0">
        {shown}
        <motion.span
          className="ml-0.5 inline-block h-[0.95em] w-[2px] translate-y-[0.12em] rounded-full bg-accent"
          initial={{ opacity: 1 }}
          animate={done ? { opacity: [1, 0, 1, 0, 0] } : { opacity: [1, 0, 1] }}
          transition={done ? { duration: 2.1, ease: 'linear' } : { duration: 0.7, repeat: Infinity, ease: 'linear' }}
        />
      </span>
    </span>
  )
}

export default Typewriter
