import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { BellRing, Mail } from 'lucide-react'

import * as onbApi from '@/api/onboarding'
import { ApiError } from '@/api/client'
import type { InviteState, OnboardingView } from '@/api/types'
import { Button, Dialog, StatusPill } from '@/components/ui'
import { useToast } from '@/components/toast'
import { formatDateTime } from '@/lib/format'
import { formatDate } from '@/lib/labels'

/** Is the temporary password in their last invite email still usable? */
const passwordStillValid = (i: InviteState) => !i.expired && i.last_invite_status !== 'failed' && !!i.expires_at

/** Where the invite stands, in words. */
export function InviteStatus({ invite }: { invite: InviteState }) {
  if (invite.last_invite_status === 'failed') return <StatusPill tone="bad">Invite email failed</StatusPill>
  if (invite.expired) return <StatusPill tone="attention">Invite expired {formatDateTime(invite.expires_at)}</StatusPill>
  if (invite.last_invite_status === 'queued') return <StatusPill tone="neutral">Invite being sent</StatusPill>
  return (
    <StatusPill tone="neutral">
      Invite sent{invite.last_invite_at ? ` ${formatDate(invite.last_invite_at)}` : ''}, expires {formatDateTime(invite.expires_at)}
    </StatusPill>
  )
}

/**
 * HR's two invite actions for someone who hasn't signed in yet (5 Dec 2026):
 * - Send a reminder: no password in it, so the first one keeps working. Only while that password is valid.
 * - Send a new invite: a new temporary password; the old one stops working. Confirmed first while the old one is still valid.
 */
export function InviteActions({ employeeId, name, email, invite, onDone }: {
  employeeId: string
  name: string
  email: string | null
  invite: InviteState
  onDone: (v: OnboardingView) => Promise<void> | void
}) {
  const toast = useToast()
  const [confirming, setConfirming] = useState(false)
  const fail = (e: unknown) => toast('bad', e instanceof ApiError ? e.message : 'That didn’t work. Try again.')
  const remind = useMutation({
    mutationFn: () => onbApi.inviteReminder(employeeId),
    onSuccess: async (v) => { await onDone(v); toast('good', `A reminder is on its way to ${email ?? name}. Their first password still works.`) },
    onError: fail,
  })
  const resend = useMutation({
    mutationFn: () => onbApi.resendInvite(employeeId),
    onSuccess: async (v) => { await onDone(v); setConfirming(false); toast('good', `A new invite is on its way to ${email ?? name}.`) },
    onError: fail,
  })
  const busy = remind.isPending || resend.isPending
  const sendNew = () => (passwordStillValid(invite) ? setConfirming(true) : resend.mutate())

  return (
    <>
      {invite.can_remind ? (
        <>
          <Button busy={remind.isPending} disabled={busy} onClick={() => remind.mutate()}>
            <BellRing aria-hidden className="size-4" /> Send a reminder
          </Button>
          <Button variant="secondary" disabled={busy} onClick={sendNew}>
            <Mail aria-hidden className="size-4" /> Send a new invite
          </Button>
        </>
      ) : (
        <Button busy={resend.isPending} disabled={busy} onClick={sendNew}>
          <Mail aria-hidden className="size-4" /> Send a new invite
        </Button>
      )}
      <Dialog open={confirming} onClose={() => setConfirming(false)} title="Send a new invite?"
        description={`This replaces ${name}’s current temporary password. The one in their earlier email will stop working. To keep it, send a reminder instead.`}>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirming(false)}>Keep current password</Button>
          <Button busy={resend.isPending} onClick={() => resend.mutate()}>Send new invite</Button>
        </div>
      </Dialog>
    </>
  )
}
