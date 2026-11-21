import { useEffect, useState } from 'react'
import { useReducedMotion } from 'motion/react'
import { Link } from 'react-router-dom'

import { cx } from '@/lib/cx'

/**
 * The fine node-and-line network from the YUVA logo's "Y", drawn faintly as decoration (16 Nov 2026).
 * Purely decorative: hidden from screen readers and never under text that must be read.
 */
export function NetworkMotif({ className, color = 'var(--brand)', opacity = 0.14 }: { className?: string; color?: string; opacity?: number }) {
  const nodes: [number, number][] = [[8, 10], [34, 6], [62, 12], [20, 34], [48, 30], [74, 38], [12, 60], [38, 56], [64, 66], [28, 84], [56, 90]]
  const links: [number, number][] = [[0, 1], [1, 2], [0, 3], [1, 4], [2, 5], [3, 4], [4, 5], [3, 6], [4, 7], [5, 8], [6, 7], [7, 8], [6, 9], [7, 9], [8, 10], [9, 10], [1, 3], [2, 4], [4, 8]]
  return (
    <svg aria-hidden viewBox="0 0 84 100" fill="none" className={cx('pointer-events-none', className)} style={{ opacity }}>
      {links.map(([a, b]) => (
        <line key={`${a}-${b}`} x1={nodes[a][0]} y1={nodes[a][1]} x2={nodes[b][0]} y2={nodes[b][1]} stroke={color} strokeWidth="1.6" strokeLinecap="round" />
      ))}
      {nodes.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="3" fill={color} />)}
    </svg>
  )
}

/** A whole number that counts up briefly when it first appears. Shows the final value at once with reduced motion. */
export function CountUp({ value, ms = 600 }: { value: number; ms?: number }) {
  const reduced = useReducedMotion()
  const [shown, setShown] = useState(reduced || value === 0 ? value : 0)
  useEffect(() => {
    if (reduced || value === 0) { setShown(value); return }
    let raf = 0
    const start = performance.now()
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / ms)
      setShown(Math.round(value * (1 - (1 - p) ** 3)))
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [value, ms, reduced])
  // Screen readers (and the accessible name of a link around it) get the real value, never a number mid-count.
  return <><span aria-hidden>{shown}</span><span className="sr-only">{value}</span></>
}

const ICON_TONES = { indigo: 'bg-brand-tint text-[var(--viz-1)]', orange: 'bg-accent-soft text-accent-ink', teal: 'bg-teal-soft text-teal' } as const

/** The tinted icon tile beside a Home card's title, so each section has its own colour. */
export function SectionIcon({ icon: Icon, tone = 'indigo' }: { icon: import('lucide-react').LucideIcon; tone?: keyof typeof ICON_TONES }) {
  return (
    <span aria-hidden className={cx('flex size-10 flex-none items-center justify-center rounded-xl', ICON_TONES[tone])}>
      <Icon className="size-5" />
    </span>
  )
}

/**
 * The one header every Home card uses (20 Nov 2026): icon tile, title, and at most one link on the right.
 * A short note under the title only where it adds something.
 */
export function CardHead({ icon, tone, title, note, to, link }: {
  icon: import('lucide-react').LucideIcon; tone?: keyof typeof ICON_TONES; title: string; note?: React.ReactNode; to?: string; link?: string
}) {
  return (
    <div className="mb-4 flex items-center gap-3">
      <SectionIcon icon={icon} tone={tone} />
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-[17px] font-bold tracking-[-0.01em]">{title}</h2>
        {note && <p className="truncate text-[13px] text-ink-3">{note}</p>}
      </div>
      {to && link && <Link to={to} className="flex-none text-[14px] font-semibold text-brand hover:underline">{link}</Link>}
    </div>
  )
}

/** A card's empty state: one quiet line, not a padded box (20 Nov 2026). */
export function EmptyLine({ children }: { children: React.ReactNode }) {
  return <p className="text-[14px] leading-relaxed text-ink-3">{children}</p>
}
