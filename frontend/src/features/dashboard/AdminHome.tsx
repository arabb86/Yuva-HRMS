import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight, Check, Inbox, KeyRound, Lock, LogIn, MailWarning, ShieldAlert, ShieldCheck, UserMinus, UserRoundX, type LucideIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import type { AccessReview, AdminSummary, ReviewPerson } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Skeleton, StatusPill } from '@/components/ui'
import { CountUp } from '@/components/brand'
import { useToast } from '@/components/toast'
import { useHrRequests } from '@/features/approvals/HrRequestsCard'
import { timeAgo } from '@/lib/format'
import { cx } from '@/lib/cx'
import { BarList } from './charts'
import { Head, Num } from './HrDashboard'

/**
 * The System Admin's Home (18 Nov 2026): who can get in, and with what powers.
 * Access data only — accounts, roles and sign-ins. Nothing about employees' work or pay.
 */
export function AdminHome() {
  const summary = useQuery({ queryKey: ['summary'], queryFn: adminApi.getSummary })
  const review = useQuery({ queryKey: ['access-review'], queryFn: adminApi.getAccessReview })
  const [switchOff, setSwitchOff] = useState<ReviewPerson | null>(null)

  if (summary.isPending || review.isPending) {
    return <div className="flex flex-col gap-6"><Skeleton className="h-24" /><Skeleton className="h-80" /></div>
  }
  if (!summary.data || !review.data) return <Banner kind="bad">Couldn’t load the access review. Refresh to try again.</Banner>
  const s = summary.data
  const r = review.data

  return (
    <>
      <NeedsAttention s={s} r={r} />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-2">
        <AccessCard r={r} onSwitchOff={setSwitchOff} />
        <SignInCard s={s} r={r} />
      </div>
      <SwitchOffDialog person={switchOff} onClose={() => setSwitchOff(null)} />
    </>
  )
}

/* ---------------------------------------------------------------- needs attention */

function NeedsAttention({ s, r }: { s: AdminSummary; r: AccessReview }) {
  // HR's own requests sit here as a tile, not as a card further down (18 Nov 2026).
  const hr = useHrRequests()
  const items: { n: number; one: string; many: string; to: string; icon: LucideIcon; bad?: boolean }[] = [
    { n: r.leavers_active.length, one: 'leaver can still sign in', many: 'leavers can still sign in', to: '#access-review', icon: UserRoundX, bad: true },
    // Shown only when there's something to check, so the usual row of tiles stays as it was (23 Nov 2026).
    ...(r.hr_grants.length ? [{ n: r.hr_grants.length, one: 'strong role given by HR to check', many: 'strong roles given by HR to check', to: '#access-review', icon: ShieldAlert }] : []),
    ...(hr.on ? [{ n: hr.total, one: 'request from HR to approve', many: 'requests from HR to approve', to: '/approvals', icon: Inbox }] : []),
    { n: s.locked_accounts, one: 'locked account', many: 'locked accounts', to: '/admin/users?status=locked', icon: Lock },
    { n: s.failed_invite_emails, one: 'invite email failed', many: 'invite emails failed', to: '/admin/users?status=pending', icon: MailWarning },
    { n: s.pending_invites, one: 'person not signed in yet', many: 'people not signed in yet', to: '/admin/users?status=pending', icon: LogIn },
  ]
  const total = items.reduce((a, i) => a + i.n, 0)
  return (
    <section aria-labelledby="admin-waiting-h">
      <h2 id="admin-waiting-h" className="mb-3 text-[15px] font-bold">{total ? 'Needs your attention' : 'Nothing needs your attention'}</h2>
      <ul className={cx('grid grid-cols-2 gap-3', items.length > 5 ? 'md:grid-cols-3' : items.length > 4 ? 'md:grid-cols-3 xl:grid-cols-5' : 'xl:grid-cols-4')}>
        {items.map(({ n, one, many, to, icon: Icon, bad }) => {
          const tile = cx('group relative flex h-full items-center gap-3 overflow-hidden rounded-2xl border p-4 transition motion-safe:hover:-translate-y-0.5 hover:shadow-card',
            !n ? 'border-line bg-surface hover:bg-surface-2' : bad ? 'border-bad/40 bg-bad-soft/60 hover:bg-bad-soft' : 'border-attention/40 bg-attention-soft/50 hover:bg-attention-soft')
          const body = (
            <>
              {n > 0 && <span aria-hidden className={cx('absolute inset-x-0 top-0 h-[3px]', bad ? 'bg-bad' : 'bg-accent')} />}
              <span className={cx('flex size-9 flex-none items-center justify-center rounded-xl',
                !n ? 'bg-surface-2 text-ink-3' : bad ? 'bg-bad-soft text-bad' : 'bg-accent-soft text-accent-ink')}>
                <Icon aria-hidden className="size-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className={cx('tabular block text-[22px] leading-tight font-bold', !n ? 'text-ink-3' : bad && 'text-bad')}><CountUp value={n} /></span>
                <span className="block text-[13px] text-ink-2">{n === 1 ? one : many}</span>
              </span>
              <ArrowRight aria-hidden className="size-4 flex-none text-ink-3 transition-transform group-hover:translate-x-0.5" />
            </>
          )
          return <li key={one}>{to.startsWith('#') ? <a href={to} className={tile}>{body}</a> : <Link to={to} className={tile}>{body}</Link>}</li>
        })}
      </ul>
    </section>
  )
}

/* ---------------------------------------------------------------- access review */

function PersonRow({ p, right }: { p: Pick<ReviewPerson, 'name' | 'employee_id'>; right?: React.ReactNode }) {
  return (
    <li className="flex items-center gap-3 py-2.5">
      <Avatar name={p.name} seed={p.employee_id} size={32} />
      <Link to={`/admin/users?q=${encodeURIComponent(p.employee_id)}`} className="min-w-0 flex-1 hover:underline">
        <span className="block truncate text-[14px] font-semibold">{p.name}</span>
        <span className="block text-[12.5px] text-ink-3">{p.employee_id}</span>
      </Link>
      {right}
    </li>
  )
}

const POWER_TONE: Record<string, string> = {
  'Manages users and roles': 'bg-brand-tint text-brand-ink',
  'Sees pay': 'bg-accent-soft text-accent-ink',
  'Sees all employee records': 'bg-teal-soft text-teal',
}

function AccessCard({ r, onSwitchOff }: { r: AccessReview; onSwitchOff: (p: ReviewPerson) => void }) {
  return (
    <Card className="p-6">
      <div id="access-review" className="scroll-mt-24" />
      <Head icon={ShieldCheck} title="Access review" sub="Who can get in, and with what powers" to="/admin/roles" link="Roles" />

      {r.leavers_active.length > 0 && (
        <div className="mb-5 rounded-xl border border-bad/30 bg-bad-soft/60 p-4">
          <p className="flex items-center gap-2 text-[14px] font-semibold text-bad"><ShieldAlert aria-hidden className="size-4" />
            {r.leavers_active.length === 1 ? 'This person has left but can still sign in' : 'These people have left but can still sign in'}</p>
          <ul className="mt-1 divide-y divide-bad/15">
            {r.leavers_active.map((p) => (
              <PersonRow key={p.user_id} p={p} right={
                <>
                  <span className="hidden text-[12.5px] text-ink-2 sm:block">{p.note}</span>
                  <Button variant="danger" onClick={() => onSwitchOff(p)}><UserMinus aria-hidden className="size-4" />Switch off</Button>
                </>
              } />
            ))}
          </ul>
        </div>
      )}

      {r.hr_grants.length > 0 && <HrGrants people={r.hr_grants} />}

      <h3 className="mb-3 text-[13.5px] font-semibold text-ink-2">Who has which role <span className="font-normal text-ink-3">· {r.accounts} active accounts</span></h3>
      <BarList items={r.roles.map((x) => ({ label: x.name, count: x.count }))} total={r.accounts} />
      <p className="mt-2 text-[12.5px] text-ink-3">Someone can hold more than one role, so these can add up to more than {r.accounts}.</p>

      <h3 className="mt-6 text-[13.5px] font-semibold text-ink-2">Strong powers <span className="font-normal text-ink-3">· check each name should be here</span></h3>
      <ul className="divide-y divide-line">
        {r.powers.map((p) => (
          <PersonRow key={p.user_id} p={p} right={
            <span className="flex flex-wrap justify-end gap-1.5">
              {(p.note ?? '').split(' · ').map((label) => (
                <span key={label} className={cx('rounded-full px-2.5 py-0.5 text-[12px] font-semibold', POWER_TONE[label] ?? 'bg-surface-2 text-ink-2')}>{label}</span>
              ))}
            </span>
          } />
        ))}
      </ul>
    </Card>
  )
}

/** Strong powers HR gave a new hire during onboarding (23 Nov 2026): the System Admin checks each one. */
function HrGrants({ people }: { people: ReviewPerson[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const ok = useMutation({
    mutationFn: (p: ReviewPerson) => adminApi.reviewHrGrant(p.user_id),
    onSuccess: (data, p) => { qc.setQueryData(['access-review'], data); toast('good', `Marked as checked: ${p.name}.`) },
    onError: () => toast('bad', 'That didn’t work. Try again.'),
  })
  return (
    <div className="mb-5 rounded-xl border border-attention/40 bg-attention-soft/50 p-4">
      <p className="flex items-center gap-2 text-[14px] font-semibold"><ShieldAlert aria-hidden className="size-4 text-accent-ink" />
        {people.length === 1 ? 'HR gave this person a strong role during onboarding' : 'HR gave these people strong roles during onboarding'}</p>
      <p className="mt-0.5 text-[13px] text-ink-2">Check each one is expected. To take a role away, use Change roles on Users.</p>
      <ul className="mt-1 divide-y divide-attention/20">
        {people.map((p) => (
          <li key={p.user_id} className="flex items-start gap-3 py-2.5">
            <Avatar name={p.name} seed={p.employee_id} size={32} />
            <div className="min-w-0 flex-1">
              <Link to={`/admin/users?q=${encodeURIComponent(p.employee_id)}`} className="text-[14px] font-semibold hover:underline">{p.name}</Link>
              <span className="text-[12.5px] text-ink-3"> · {p.employee_id}</span>
              <p className="text-[12.5px] text-ink-2">{p.note} · <span className="text-ink-3">{timeAgo(p.at)}</span></p>
            </div>
            <Button size="sm" variant="secondary" busy={ok.isPending && ok.variables?.user_id === p.user_id} onClick={() => ok.mutate(p)}>
              <Check aria-hidden className="size-3.5" />Looks right
            </Button>
          </li>
        ))}
      </ul>
    </div>
  )
}

/* ---------------------------------------------------------------- sign-ins */

function Shortlist({ title, empty, people, max = 4 }: { title: React.ReactNode; empty: string; people: ReviewPerson[]; max?: number }) {
  return (
    <div className="min-w-0">
      <h3 className="text-[13.5px] font-semibold text-ink-2">{title}</h3>
      {people.length === 0 ? <p className="py-2.5 text-[13.5px] text-ink-3">{empty}</p> : (
        <ul className="divide-y divide-line">
          {people.slice(0, max).map((p) => (
            <PersonRow key={p.user_id} p={p} right={<span className="flex-none text-right text-[12.5px] text-ink-3">{p.note}<br />{timeAgo(p.at)}</span>} />
          ))}
        </ul>
      )}
      {people.length > max && <p className="pt-1 text-[12.5px] text-ink-3">and {people.length - max} more</p>}
    </div>
  )
}

function SignInCard({ s, r }: { s: AdminSummary; r: AccessReview }) {
  return (
    <Card className="p-6">
      <Head icon={KeyRound} tone="orange" title="Sign-ins" sub="The last 24 hours, and accounts to look at" to="/admin/users" link="Users" />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Num label="Active users" value={s.active_users} />
        <Num label="Signed in" value={s.sign_ins_24h} />
        <Num label="Failed" value={s.failed_sign_ins_24h} tone="bad" />
        <Num label="Locked" value={s.locked_accounts} tone="bad" />
      </div>

      <h3 className="mt-6 text-[13.5px] font-semibold text-ink-2">Wrong passwords, last {r.failed_days} days</h3>
      {r.failed_by_account.length === 0 ? <p className="py-2.5 text-[13.5px] text-ink-3">None. Nobody is guessing passwords.</p> : (
        <ul className="divide-y divide-line">
          {r.failed_by_account.map((f) => (
            <PersonRow key={f.user_id} p={f} right={
              <span className="flex flex-none items-center gap-2">
                {f.locked && <StatusPill tone="bad">Locked</StatusPill>}
                <span className="text-right text-[12.5px] text-ink-3"><b className={cx('tabular text-[14px]', f.count >= 3 ? 'text-bad' : 'text-ink')}>{f.count}</b> {f.count === 1 ? 'try' : 'tries'}<br />{timeAgo(f.last_at)}</span>
              </span>
            } />
          ))}
        </ul>
      )}
      {r.failed_unknown_ids > 0 && (
        <p className="mt-1 text-[12.5px] text-ink-3">Plus {r.failed_unknown_ids} {r.failed_unknown_ids === 1 ? 'try' : 'tries'} with an Employee ID that doesn’t exist.</p>
      )}

      <div className="mt-6 grid gap-6 sm:grid-cols-2">
        <Shortlist title="Never signed in" empty="Everyone has signed in." people={r.never_signed_in} />
        <Shortlist title={`No sign-in for ${r.dormant_days}+ days`} empty="Nobody. Every account is in use." people={r.dormant} />
      </div>
    </Card>
  )
}

/* ---------------------------------------------------------------- switch off */

function SwitchOffDialog({ person, onClose }: { person: ReviewPerson | null; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const run = useMutation({
    mutationFn: () => adminApi.deactivateUser(person!.user_id),
    onSuccess: async () => {
      await Promise.all(['access-review', 'summary', 'users', 'audit'].map((k) => qc.invalidateQueries({ queryKey: [k] })))
      toast('good', `${person!.name} can no longer sign in.`)
      onClose()
    },
  })
  const close = () => { run.reset(); onClose() }
  return (
    <Dialog open={!!person} onClose={close} title="Switch off this account?"
      description={person ? `${person.name} (${person.note}) will be signed out everywhere and won’t be able to sign in again. Their records stay.` : undefined}>
      {person && (
        <div className="flex flex-col gap-4">
          {run.isError && <Banner kind="bad">{run.error instanceof ApiError ? run.error.message : 'That didn’t work. Try again.'}</Banner>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={close}>Cancel</Button>
            <Button variant="danger" busy={run.isPending} onClick={() => run.mutate()}>Switch off</Button>
          </div>
        </div>
      )}
    </Dialog>
  )
}
