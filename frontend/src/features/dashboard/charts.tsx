import { useState, type ReactNode } from 'react'

import { cx } from '@/lib/cx'

/*
 * Small, dependency-free charts for the dashboard. Thin columns with rounded tops on a baseline,
 * a hover/focus tooltip on every column, a legend when there is more than one series, and a
 * screen-reader table. Colours are the validated chart tokens --viz-1 and --viz-2.
 */

export type Column = { label: string; values: number[]; tip: ReactNode }
export type Series = { name: string; color: string }

export function Columns({ data, series, title, format, height = 150 }: {
  data: Column[]; series: Series[]; title: string; format: (v: number) => string; height?: number
}) {
  const [hover, setHover] = useState<number | null>(null)
  const max = Math.max(1, ...data.flatMap((d) => d.values))
  const lastWithData = data.reduce((acc, d, i) => (d.values.some((v) => v > 0) ? i : acc), -1)
  return (
    <figure className="m-0">
      {series.length > 1 && (
        <figcaption className="mb-3 flex flex-wrap gap-4 text-[12.5px] text-ink-2">
          {series.map((s) => (
            <span key={s.name} className="inline-flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[3px]" style={{ background: s.color }} />{s.name}</span>
          ))}
        </figcaption>
      )}
      <div className="relative" style={{ height: height + 22 }} onMouseLeave={() => setHover(null)}>
        <div className="absolute inset-x-0 top-0 flex items-end gap-2 border-b border-line" style={{ height }} aria-hidden>
          {data.map((d, i) => (
            <div key={d.label} className="relative flex h-full min-w-0 flex-1 cursor-default items-end justify-center gap-[2px] rounded-t-md"
              onMouseEnter={() => setHover(i)}>
              {hover === i && <div className="absolute inset-0 rounded-t-md bg-surface-2" />}
              {d.values.map((v, j) => {
                // One series: indigo bars fading upward, the latest month in YUVA orange; empty months keep a small stub (16 Nov 2026).
                const single = series.length === 1
                const bg = single
                  ? i === lastWithData ? 'linear-gradient(to top, var(--accent), color-mix(in oklab, var(--accent) 70%, white))'
                    : `linear-gradient(to top, ${series[j].color}, color-mix(in oklab, ${series[j].color} 55%, white))`
                  : series[j].color
                return v > 0
                  ? <div key={j} className="relative w-full max-w-7 rounded-t-[4px]" style={{ height: `${Math.max(2, (v / max) * (height - 22))}px`, background: bg }} />
                  : <div key={j} className="relative h-[3px] w-full max-w-7 rounded-full bg-line" />
              })}
              {i === lastWithData && hover === null && series.length === 1 && (
                <span className="tabular absolute text-[11.5px] font-semibold text-ink-2"
                  style={{ bottom: Math.max(2, (d.values[0] / max) * (height - 22)) + 4 }}>{format(d.values[0])}</span>
              )}
            </div>
          ))}
        </div>
        <div className="absolute inset-x-0 bottom-0 flex gap-2" aria-hidden>
          {data.map((d) => <span key={d.label} className="min-w-0 flex-1 truncate text-center text-[11.5px] text-ink-3">{d.label}</span>)}
        </div>
        {hover !== null && (
          <div role="tooltip" className={cx('pointer-events-none absolute z-10 rounded-lg border border-line bg-surface px-3 py-2 text-[12.5px] whitespace-nowrap shadow-card',
            // keep it inside the chart: anchor left near the start, right near the end
            hover < data.length / 3 ? '' : hover >= (data.length * 2) / 3 ? '-translate-x-full' : '-translate-x-1/2')}
            style={{ left: `${((hover + (hover < data.length / 3 ? 0 : hover >= (data.length * 2) / 3 ? 1 : 0.5)) / data.length) * 100}%`, top: 0 }}>
            {data[hover].tip}
          </div>
        )}
        {/* Keyboard users reach each column and get the same tooltip. */}
        <div className="absolute inset-x-0 top-0 flex gap-2" style={{ height }}>
          {data.map((d, i) => (
            <button key={d.label} type="button" className="min-w-0 flex-1 rounded-t-md focus-visible:outline-2 focus-visible:outline-brand"
              aria-label={`${d.label}: ${series.map((s, j) => `${series.length > 1 ? `${s.name} ` : ''}${format(d.values[j])}`).join(', ')}`}
              onFocus={() => setHover(i)} onBlur={() => setHover(null)} onMouseEnter={() => setHover(i)} />
          ))}
        </div>
      </div>
      <table className="sr-only">
        <caption>{title}</caption>
        <thead><tr><th scope="col">Month</th>{series.map((s) => <th key={s.name} scope="col">{s.name}</th>)}</tr></thead>
        <tbody>{data.map((d) => <tr key={d.label}><th scope="row">{d.label}</th>{d.values.map((v, j) => <td key={j}>{format(v)}</td>)}</tr>)}</tbody>
      </table>
    </figure>
  )
}

/** A ranked list with proportional bars, for a breakdown such as people per department. */
export function BarList({ items, total, className }: { items: { label: string; count: number }[]; total: number; className?: string }) {
  const max = Math.max(1, ...items.map((i) => i.count))
  return (
    <ul className={cx('flex flex-col gap-2.5', className)}>
      {items.map((i) => (
        <li key={i.label} className="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)_3.5rem] items-center gap-3 text-[13.5px]"
          title={`${i.label}: ${i.count} (${total ? Math.round((i.count / total) * 100) : 0}%)`}>
          <span className={cx('truncate', i.label.startsWith('No ') || i.label === 'Not set' ? 'text-ink-3' : 'font-medium')}>{i.label}</span>
          <span className="h-2.5 overflow-hidden rounded-r-[4px] bg-surface-2" aria-hidden>
            <span className="block h-full rounded-r-[4px]" style={{ width: `${(i.count / max) * 100}%`, background: 'var(--viz-1)' }} />
          </span>
          <span className="tabular text-right font-semibold">{i.count}<span className="ml-1 text-[11.5px] font-normal text-ink-3">{total ? Math.round((i.count / total) * 100) : 0}%</span></span>
        </li>
      ))}
    </ul>
  )
}
