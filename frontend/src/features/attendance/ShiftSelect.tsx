import { useQuery } from '@tanstack/react-query'

import * as attApi from '@/api/attendance'
import { cx } from '@/lib/cx'

/** Choose someone's shift. Empty means "the default shift", which follows whatever is default. */
export function ShiftSelect({ value, onChange, error }: { value: string; onChange: (e: { target: { value: string } }) => void; error?: string }) {
  const q = useQuery({ queryKey: ['attendance', 'shifts'], queryFn: attApi.shifts, staleTime: 60_000 })
  const def = q.data?.find((s) => s.is_default)
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor="sel-shift" className="text-[13.5px] font-semibold">Shift</label>
      <select id="sel-shift" value={value} onChange={onChange} aria-invalid={!!error || undefined}
        className={cx('h-11 w-full cursor-pointer rounded-[10px] border bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15', error ? 'border-bad' : 'border-line-2 hover:border-ink-3')}>
        <option value="">Default shift{def ? ` (${def.name})` : ''}</option>
        {q.data?.filter((s) => s.is_active && !s.is_default).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        {q.data?.filter((s) => s.is_default && s.id === value).map((s) => <option key={s.id} value={s.id}>{s.name} (always)</option>)}
      </select>
      {error && <p className="text-[13px] font-medium text-bad">{error}</p>}
    </div>
  )
}
