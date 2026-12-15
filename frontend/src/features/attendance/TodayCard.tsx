import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Clock, LogIn, LogOut, Wifi, WifiOff } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SectionIcon } from '@/components/brand'

import * as attApi from '@/api/attendance'
import type { AttendanceToday } from '@/api/types'
import { Button, Card, Skeleton } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { Flags, KIND, RequestDialog, StatusBadge, errText, hours } from './shared'

function useNow(enabled: boolean) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!enabled) return
    const t = setInterval(() => setNow(Date.now()), 30_000)
    return () => clearInterval(t)
  }, [enabled])
  return now
}

/** Check-in and check-out for today, with the network the request is coming from. */
export function TodayCard({ compact = false }: { compact?: boolean }) {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['attendance', 'today'], queryFn: attApi.today, refetchInterval: 5 * 60_000 })
  const [asking, setAsking] = useState(false)
  const t = q.data
  const working = t?.day.status === 'working' || (!!t?.day.check_in && !t?.day.check_out)
  const now = useNow(working)
  const onDone = (msg: string) => async (data: AttendanceToday) => {
    qc.setQueryData(['attendance', 'today'], data)
    await qc.invalidateQueries({ queryKey: ['attendance'], predicate: (x) => x.queryKey[1] !== 'today' })
    toast('good', msg)
  }
  const cin = useMutation({ mutationFn: attApi.checkIn, onSuccess: (d) => onDone(`Checked in at ${d.day.check_in}.`)(d), onError: (e) => { toast('bad', errText(e)); q.refetch() } })
  const cout = useMutation({ mutationFn: attApi.checkOut, onSuccess: (d) => onDone(`Checked out at ${d.day.check_out}.`)(d), onError: (e) => { toast('bad', errText(e)); q.refetch() } })

  if (q.isPending) return <Card className="p-6"><Skeleton className="h-28" /></Card>
  if (q.isError || !t) return null
  const d = t.day
  // Before the joining date: the same card, Check in switched off, and the bar says when it opens (20 Nov 2026).
  const opensOn = d.status === 'not_employed' && t.starts_on
    ? new Date(`${t.starts_on}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }) : null
  if (d.status === 'not_employed' && !opensOn) return null
  const shown = opensOn && t.first_day ? t.first_day : d
  const soFar = d.check_in_at && !d.check_out_at ? Math.max(0, Math.floor((now - new Date(d.check_in_at).getTime()) / 60000)) : d.worked_minutes

  return (
    <Card className="p-6">
      <div className="flex flex-col gap-5 md:flex-row md:items-center">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <SectionIcon icon={Clock} tone="indigo" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Today’s attendance</h2>
            {opensOn ? <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-[13px] font-semibold text-ink-2">Starts {opensOn}</span> : <StatusBadge day={d} />}
            {!opensOn && <Flags day={d} />}
          </div>
          <p className="mt-0.5 text-[13.5px] text-ink-3">
            {shown.shift ? `${shown.shift.name} shift, ${shown.shift.start}–${shown.shift.end}` : shown.day_type === 'holiday' ? `Holiday: ${shown.holiday_name}` : 'Weekly off'}
          </p>
          <div className="mt-4 flex flex-wrap items-end gap-x-8 gap-y-3">
            <div>
              <p className="text-[12.5px] font-semibold text-ink-3">Check-in</p>
              <p className="tabular text-[26px] leading-tight font-bold">{(!opensOn && d.check_in) || '—'}</p>
            </div>
            <div>
              <p className="text-[12.5px] font-semibold text-ink-3">Check-out</p>
              <p className="tabular text-[26px] leading-tight font-bold">{(!opensOn && d.check_out) || '—'}</p>
            </div>
            <div>
              <p className="text-[12.5px] font-semibold text-ink-3">{!opensOn && d.check_out ? 'Time in office' : 'So far'}</p>
              <p className="tabular text-[26px] leading-tight font-bold">{!opensOn && d.check_in ? hours(soFar) : '—'}</p>
            </div>
          </div>
        </div>
        <div className="flex flex-col gap-2 md:w-64">
          {opensOn && (
            <Button disabled className="h-12 w-full text-[15.5px]"><LogIn aria-hidden className="size-[18px]" /> Check in</Button>
          )}
          {t.can_check_in && (
            <Button disabled={!t.network.allowed} busy={cin.isPending} onClick={() => cin.mutate()} className="h-12 w-full text-[15.5px]">
              <LogIn aria-hidden className="size-[18px]" /> Check in
            </Button>
          )}
          {t.can_check_out && (
            <Button variant={d.check_out ? 'secondary' : 'primary'} disabled={!t.network.allowed} busy={cout.isPending}
              onClick={() => cout.mutate()} className="h-12 w-full text-[15.5px]">
              <LogOut aria-hidden className="size-[18px]" /> {d.check_out ? 'Update check-out' : 'Check out'}
            </Button>
          )}
          {!compact && <Link to="/me/attendance" className="text-center text-[13.5px] font-semibold text-brand hover:underline">My attendance</Link>}
        </div>
      </div>

      <div className={cx('mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl px-4 py-3 text-[13.5px]',
        opensOn ? 'bg-brand-soft' : t.network.allowed ? 'bg-good-soft/60' : 'bg-attention-soft/70')}>
        {opensOn ? (
          <><CalendarClock aria-hidden className="size-4 text-brand" /><span><span className="font-semibold">Check-in opens on {opensOn}, your joining date.</span> Check in from the office network when you arrive.</span></>
        ) : t.network.network ? (
          <><Wifi aria-hidden className="size-4 text-good" /><span><span className="font-semibold">On the office network</span> · {t.network.network}</span></>
        ) : d.remote === 'work_from_home' ? (
          <><Clock aria-hidden className="size-4 text-good" /><span><span className="font-semibold">{KIND[d.remote]} approved for today</span> · you can check in from here</span></>
        ) : d.remote ? (
          <><Clock aria-hidden className="size-4 text-good" /><span><span className="font-semibold">{KIND[d.remote]} approved for today</span> · counts as present</span></>
        ) : (
          <>
            <WifiOff aria-hidden className="size-4 text-attention" />
            <span className="min-w-[min(100%,13rem)] flex-1">
              <span className="font-semibold">Not on the office network</span>
              <span className="tabular text-ink-2"> · {t.network.ip ?? 'unknown address'}</span>. Check-in works only from the office.
            </span>
            <button type="button" onClick={() => setAsking(true)} className="font-semibold text-brand hover:underline">Ask to work remotely</button>
          </>
        )}
      </div>
      {asking && <RequestDialog initial={{ kind: 'work_from_home' }} onClose={() => setAsking(false)} />}
    </Card>
  )
}

