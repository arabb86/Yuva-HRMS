import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, ArrowRight, CalendarPlus, ClipboardCheck, ClipboardList, Receipt, DoorOpen, IdCard, KeyRound, Lock, MailWarning, ScrollText, ShieldCheck, UserPlus, Users, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import * as adminApi from '@/api/admin'
import * as onbApi from '@/api/onboarding'
import * as offApi from '@/api/offboarding'
import { Avatar, Card, EmployeeIdBadge, Skeleton, Tag } from '@/components/ui'
import { Typewriter } from '@/components/ui/motion-typewriter'
import { useAuth } from '@/features/auth/AuthProvider'
import { NAV_ITEMS, roleNames } from '@/features/shell/nav'
import { actionLabel, timeAgo, todayLong } from '@/lib/format'
import { cx } from '@/lib/cx'
import { eventIcon } from '@/features/admin/auditMeta'
import { TodayCard } from '@/features/attendance/TodayCard'
import { LeaveCard } from '@/features/leave/LeaveCard'
import { HomeTrainingCard } from '@/features/training/TrainingCard'
import { HrRequestsCard } from '@/features/approvals/HrRequestsCard'
import { HrDashboard } from '@/features/dashboard/HrDashboard'
import { LatestPayslipCard, NextHolidayCard, UnsentTimesheetsCard } from '@/features/dashboard/MyCards'

/** The greeting types itself out once per browser session (on the first Home visit after signing in), not on every visit. */
function firstGreeting(): boolean {
  try {
    if (sessionStorage.getItem('yuva.greeted')) return false
    sessionStorage.setItem('yuva.greeted', '1')
  } catch { /* storage blocked: just type it */ }
  return true
}

function greeting() {
  const hour = Number(new Intl.DateTimeFormat('en-IN', { hour: 'numeric', hour12: false, timeZone: 'Asia/Kolkata' }).format(new Date()))
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

function Stat({ label, value, loading, tone }: { label: string; value?: number; loading: boolean; tone?: 'attention' | 'bad' }) {
  return (
    <div className="rounded-xl bg-surface-2 px-4 py-3.5">
      <p className="text-[13px] font-medium text-ink-2">{label}</p>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-12" />
      ) : (
        <p className={cx('tabular mt-1 text-[26px] leading-tight font-bold tracking-[-0.02em]', tone === 'attention' && value ? 'text-attention' : tone === 'bad' && value ? 'text-bad' : 'text-ink')}>
          {value ?? 0}
        </p>
      )}
    </div>
  )
}

function AttentionRow({ icon: Icon, text, to, count }: { icon: LucideIcon; text: string; to: string; count: number }) {
  return (
    <li>
      <Link to={to} className="group flex items-center gap-3 rounded-xl px-3 py-3 hover:bg-surface-2">
        <span className="flex size-9 items-center justify-center rounded-lg bg-attention-soft text-attention">
          <Icon aria-hidden className="size-[18px]" />
        </span>
        <span className="flex-1 font-medium">
          <span className="tabular font-bold">{count}</span> {text}
        </span>
        <ArrowRight aria-hidden className="size-4 text-ink-3 transition-transform group-hover:translate-x-0.5" />
      </Link>
    </li>
  )
}

function QuickAction({ to, icon: Icon, label }: { to: string; icon: LucideIcon; label: string }) {
  return (
    <Link to={to} className="flex items-center gap-3 rounded-xl bg-surface-2 px-3.5 py-3 font-semibold hover:bg-surface-3">
      <Icon aria-hidden className="size-[18px] text-brand" />
      {label}
    </Link>
  )
}

export function HomePage() {
  const { me, can } = useAuth()
  const canUsers = can('users.read')
  const canAudit = can('audit.read')
  const summary = useQuery({ queryKey: ['summary'], queryFn: adminApi.getSummary, enabled: canUsers })
  // HR's Home is the HR dashboard (decided 11 Nov 2026); it includes onboarding and exits.
  const hasDash = can('dashboard.hr')
  const canOnboard = can('onboarding.manage') && !hasDash
  const onb = useQuery({ queryKey: ['onboarding', 'summary'], queryFn: onbApi.summary, enabled: canOnboard })
  const canOffboard = can('offboarding.manage') && !hasDash
  const off = useQuery({ queryKey: ['exits', 'summary'], queryFn: offApi.summary, enabled: canOffboard })
  const activity = useQuery({ queryKey: ['audit', 'home'], queryFn: () => adminApi.listAudit({ page_size: 6 }), enabled: canAudit })
  const [typeGreeting] = useState(firstGreeting)
  if (!me) return null

  const myRoles = me.role_names?.length ? me.role_names : roleNames(me.roles)
  const coming = NAV_ITEMS
    .filter((i) => i.phase !== undefined && (!i.permission || can(i.permission)))
    .sort((a, b) => (a.phase ?? 0) - (b.phase ?? 0))
  const s = summary.data
  const attention = s
    ? [
        { icon: MailWarning, count: s.failed_invite_emails, text: s.failed_invite_emails === 1 ? 'invite email failed to send' : 'invite emails failed to send', to: '/admin/users?status=pending' },
        { icon: Lock, count: s.locked_accounts, text: s.locked_accounts === 1 ? 'account is locked' : 'accounts are locked', to: '/admin/users?status=locked' },
        { icon: AlertTriangle, count: s.pending_invites, text: s.pending_invites === 1 ? 'person hasn’t signed in yet' : 'people haven’t signed in yet', to: '/admin/users?status=pending' },
      ].filter((a) => a.count > 0)
    : []

  return (
    <div className="flex flex-col gap-6">
      {/* Greeting and identity: a slim banner in YUVA's colours, echoing the website's hero. */}
      <Card className="relative overflow-hidden p-0">
        <div aria-hidden className="pointer-events-none absolute inset-0" style={{ background: 'linear-gradient(105deg, var(--brand-soft) 0%, var(--surface) 64%)' }} />
        <svg aria-hidden viewBox="0 0 24 24" fill="none" strokeLinecap="round"
          className="pointer-events-none absolute top-1/2 -right-12 hidden size-[190px] -translate-y-1/2 md:block">
          <path d="M6 4.5 12.2 12" stroke="var(--brand)" strokeOpacity="0.08" strokeWidth="2.6" />
          <path d="M18.5 4 8.5 20" stroke="var(--accent)" strokeOpacity="0.28" strokeWidth="3.2" />
        </svg>
        <div className="relative flex flex-col gap-5 p-5 sm:flex-row sm:items-center sm:px-7 sm:py-6">
          <Avatar name={me.full_name} seed={me.employee_id} size={60} />
          <div className="min-w-0 flex-1">
            <p className="text-[13.5px] font-medium text-ink-2">{todayLong()}</p>
            <h1 className="mt-0.5 text-[26px] leading-tight font-semibold tracking-[-0.015em]">
              <Typewriter animate={typeGreeting} parts={[{ text: `${greeting()}, ` }, { text: me.full_name.split(' ')[0], className: 'text-brand-ink' }]} />
            </h1>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              {myRoles.map((r) => <Tag key={r}>{r}</Tag>)}
              <span className="text-[14px] text-ink-2">{me.email}</span>
            </div>
          </div>
          <EmployeeIdBadge id={me.employee_id} className="md:mr-36" />
        </div>
      </Card>

      {/* Everyone's own check-in sits at the top, full width, right under the greeting (13 Nov 2026). */}
      {can('me.attendance') && <TodayCard />}
      {hasDash && <HrDashboard />}

      {hasDash && <h2 className="-mb-2 text-[15px] font-bold">Your own</h2>}
      {/* When nothing is waiting on you, the left column is empty: it hides and the cards on the right spread across. */}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] xl:has-[>div:first-child:empty]:grid-cols-[minmax(0,1fr)]">
        <div className="peer flex flex-col gap-6 empty:hidden">
          {/* What's waiting on you; balances, holidays and pay sit on the right (12 Nov 2026). */}
          <UnsentTimesheetsCard />
          <HomeTrainingCard />
          <HrRequestsCard />
          {canOnboard && (
            <Card className="p-6">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-[17px] font-bold tracking-[-0.01em]">Onboarding</h2>
                  <p className="text-[13px] text-ink-3">New hires on their way in.</p>
                </div>
                <Link to="/hr/onboarding" className="text-[14px] font-semibold text-brand hover:underline">Open onboarding</Link>
              </div>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Ready for review" value={onb.data?.submitted} loading={onb.isPending} tone="attention" />
                <Stat label="In progress" value={onb.data?.in_progress} loading={onb.isPending} />
                <Stat label="Invited" value={onb.data?.invited} loading={onb.isPending} />
                <Stat label="Past joining date" value={onb.data?.overdue} loading={onb.isPending} tone="bad" />
              </div>
              {(onb.data?.submitted ?? 0) > 0 && (
                <ul className="mt-4">
                  <AttentionRow icon={ClipboardCheck} count={onb.data!.submitted}
                    text={onb.data!.submitted === 1 ? 'onboarding is waiting for your review' : 'onboardings are waiting for your review'} to="/hr/onboarding" />
                </ul>
              )}
            </Card>
          )}

          {canOffboard && (
            <Card className="p-6">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-[17px] font-bold tracking-[-0.01em]">Offboarding</h2>
                  <p className="text-[13px] text-ink-3">People on their way out.</p>
                </div>
                <Link to="/hr/offboarding" className="text-[14px] font-semibold text-brand hover:underline">Open offboarding</Link>
              </div>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Resignations to review" value={off.data?.requested} loading={off.isPending} tone="attention" />
                <Stat label="Serving notice" value={off.data?.scheduled} loading={off.isPending} />
                <Stat label="Leaving in 30 days" value={off.data?.leaving_in_30_days} loading={off.isPending} />
                <Stat label="Left in last 30 days" value={off.data?.completed_last_30_days} loading={off.isPending} />
              </div>
              {(off.data?.requested ?? 0) > 0 && (
                <ul className="mt-4">
                  <AttentionRow icon={DoorOpen} count={off.data!.requested}
                    text={off.data!.requested === 1 ? 'resignation is waiting for you' : 'resignations are waiting for you'} to="/hr/offboarding" />
                </ul>
              )}
            </Card>
          )}

          {canUsers && (
            <Card className="p-6">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-[17px] font-bold tracking-[-0.01em]">People and access</h2>
                  <p className="text-[13px] text-ink-3">Sign-ins cover the last 24 hours.</p>
                </div>
                <Link to="/admin/users" className="text-[14px] font-semibold text-brand hover:underline">Manage users</Link>
              </div>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Active users" value={s?.active_users} loading={summary.isPending} />
                <Stat label="Invites pending" value={s?.pending_invites} loading={summary.isPending} tone="attention" />
                <Stat label="Sign-ins" value={s?.sign_ins_24h} loading={summary.isPending} />
                <Stat label="Failed sign-ins" value={s?.failed_sign_ins_24h} loading={summary.isPending} tone="bad" />
              </div>
              {attention.length > 0 && (
                <div className="mt-5">
                  <h3 className="mb-1 px-3 text-[13.5px] font-semibold text-ink-2">Needs attention</h3>
                  <ul>{attention.map((a) => <AttentionRow key={a.text} {...a} />)}</ul>
                </div>
              )}
            </Card>
          )}

          {canAudit && (
            <Card className="p-6">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-[17px] font-bold tracking-[-0.01em]">Recent activity</h2>
                <Link to="/admin/audit" className="text-[14px] font-semibold text-brand hover:underline">Open audit log</Link>
              </div>
              {activity.isPending ? (
                <div className="flex flex-col gap-3 py-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
              ) : (
                <ul className="divide-y divide-line">
                  {activity.data?.items.map((e) => {
                    const { icon: Icon, tone } = eventIcon(e.action)
                    return (
                      <li key={e.id} className="flex items-center gap-3 py-3">
                        <span className={cx('flex size-8 shrink-0 items-center justify-center rounded-lg', tone)}>
                          <Icon aria-hidden className="size-4" />
                        </span>
                        <p className="min-w-0 flex-1 truncate text-[14.5px]">
                          <span className="font-semibold">{actionLabel(e.action)}</span>
                          <span className="text-ink-2"> by {e.actor_name ?? 'the system'}</span>
                        </p>
                        <span className="shrink-0 text-[13px] text-ink-3">{timeAgo(e.occurred_at)}</span>
                      </li>
                    )
                  })}
                </ul>
              )}
            </Card>
          )}

        </div>

        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 md:peer-empty:grid-cols-2 xl:peer-empty:grid-cols-3">
          <LeaveCard />
          <NextHolidayCard />
          <LatestPayslipCard />
          {/* HR's dashboard links straight to everything, so Quick actions are for everyone else (13 Nov 2026). */}
          {!hasDash && <Card className="p-6">
            <h2 className="mb-4 text-[17px] font-bold tracking-[-0.01em]">Quick actions</h2>
            <div className="flex flex-col gap-2">
              {can('me.leave') && <QuickAction to="/me/leave?apply=1" icon={CalendarPlus} label="Apply for leave" />}
              {can('me.timesheets') && <QuickAction to="/me/timesheets" icon={ClipboardList} label="Fill in my timesheet" />}
              {can('me.payslips') && <QuickAction to="/me/payslips" icon={Receipt} label="My payslips" />}
              {can('users.write') && <QuickAction to="/admin/users?new=1" icon={UserPlus} label="Add a user" />}
              {canUsers && <QuickAction to="/admin/users" icon={Users} label="View all users" />}
              {can('roles.read') && <QuickAction to="/admin/roles" icon={ShieldCheck} label="Review roles" />}
              {canAudit && <QuickAction to="/admin/audit" icon={ScrollText} label="Open the audit log" />}
              {can('employees.write') && <QuickAction to="/hr/employees" icon={Users} label="Open the employee directory" />}
              {can('me.profile') && <QuickAction to="/me/profile" icon={IdCard} label="View my profile" />}
              <QuickAction to="/change-password" icon={KeyRound} label="Change my password" />
            </div>
          </Card>}

          {coming.length > 0 && (
            <Card className="p-6">
              <h2 className="text-[17px] font-bold tracking-[-0.01em]">Coming to YUVA HRMS</h2>
              <p className="mt-1 mb-4 text-[14px] text-ink-2">Built in phases. Each appears in your menu when it’s ready.</p>
              <ul className="flex flex-col gap-1">
                {coming.slice(0, 5).map((item) => (
                  <li key={item.to} className="flex items-center gap-3 py-1.5">
                    <item.icon aria-hidden className="size-4 text-ink-3" />
                    <span className="flex-1 text-[14.5px] font-medium">{item.label}</span>
                    <span className="text-[12.5px] font-semibold text-ink-3">Phase {item.phase}</span>
                  </li>
                ))}
              </ul>
              {coming.length > 5 && <p className="mt-2 text-[13px] text-ink-3">And {coming.length - 5} more after that.</p>}
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
