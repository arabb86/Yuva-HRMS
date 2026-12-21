import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen } from 'lucide-react'

import * as teamApi from '@/api/team'
import * as trApi from '@/api/training'
import { ApiError } from '@/api/client'
import { Button, Card, EmptyState, PageHeader, Skeleton, StatusPill, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { formatDate } from '@/lib/labels'

const STATUS_META = {
  pending: { label: 'Pending', tone: 'attention' as const },
  assigned: { label: 'Assigned', tone: 'good' as const },
  not_now: { label: 'Not now', tone: 'neutral' as const },
}

export function RecommendTrainingPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const teamQ = useQuery({ queryKey: ['team', 'members'], queryFn: teamApi.listTeamMembers })
  const recsQ = useQuery({ queryKey: ['training', 'team-recommendations'], queryFn: trApi.teamRecommendations })
  const [selected, setSelected] = useState<string[]>([])
  const [topic, setTopic] = useState('')
  const [reason, setReason] = useState('')

  const m = useMutation({
    mutationFn: () => trApi.recommendTraining({ employee_ids: selected, topic: topic.trim(), reason: reason.trim() }),
    onSuccess: async () => {
      setSelected([])
      setTopic('')
      setReason('')
      await qc.invalidateQueries({ queryKey: ['training', 'team-recommendations'] })
      toast('good', 'Recommendation sent to HR.')
    },
    onError: (e) => toast('bad', e instanceof ApiError ? e.message : 'That didn’t work.'),
  })

  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Recommend training" description="Suggest training topics for your direct reports. HR reviews and assigns courses." />

      <Card className="p-5">
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (selected.length && topic.trim().length >= 3 && reason.trim().length >= 3) m.mutate() }}>
          <div>
            <p className="mb-2 text-[13.5px] font-semibold">Direct reports</p>
            {teamQ.isPending ? <Skeleton className="h-16" /> : !teamQ.data?.length ? (
              <p className="text-[13.5px] text-ink-3">No direct reports.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {teamQ.data.map((emp) => {
                  const on = selected.includes(emp.id)
                  return (
                    <label key={emp.id} className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-[13.5px] ${on ? 'border-brand bg-brand-soft font-semibold text-brand-ink' : 'border-line-2'}`}>
                      <input type="checkbox" className="sr-only" checked={on} onChange={() => toggle(emp.id)} />
                      {emp.full_name}
                    </label>
                  )
                })}
              </div>
            )}
          </div>
          <TextField label="Topic" value={topic} onChange={(e) => setTopic(e.target.value)} required placeholder="e.g. Cloud security essentials" />
          <TextField label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} required placeholder="e.g. Upcoming client audit" />
          <Button type="submit" className="self-start" busy={m.isPending} disabled={!selected.length || topic.trim().length < 3 || reason.trim().length < 3}>
            Send recommendation
          </Button>
        </form>
      </Card>

      <Card>
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-[16px] font-bold">Sent recommendations</h2>
        </div>
        {recsQ.isPending ? <div className="p-5"><Skeleton className="h-24" /></div> : !recsQ.data?.length ? (
          <EmptyState icon={BookOpen} title="No recommendations yet" />
        ) : (
          <ul className="divide-y divide-line">
            {recsQ.data.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5 text-[14px]">
                <div>
                  <span className="font-semibold">{r.employee.full_name}</span> · {r.topic}
                  <span className="block text-[12.5px] text-ink-3">{r.reason} · {formatDate(r.created_at.slice(0, 10))}{r.decision_note ? ` · HR: ${r.decision_note}` : ''}</span>
                </div>
                <StatusPill tone={STATUS_META[r.status].tone}>{STATUS_META[r.status].label}</StatusPill>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
