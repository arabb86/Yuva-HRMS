// @vitest-environment jsdom
/**
 * HR's invite actions (5 Dec 2026): a reminder keeps the first password; a new invite replaces it,
 * and asks HR to confirm while the first password still works. The API is mocked, so no server is needed.
 */
import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as onbApi from '@/api/onboarding'
import type { InviteState, OnboardingView } from '@/api/types'
import { renderPage } from '@/test/render'

import { InviteActions } from './InviteActions'

vi.mock('@/api/onboarding')
const api = vi.mocked(onbApi)

const inFuture = new Date(Date.now() + 48 * 3_600_000).toISOString()
const inPast = new Date(Date.now() - 3_600_000).toISOString()

function invite(change: Partial<InviteState> = {}): InviteState {
  return {
    signed_in: false, is_active: true, last_invite_at: new Date().toISOString(), last_invite_status: 'sent',
    expires_at: inFuture, expired: false, can_remind: true, ...change,
  }
}

function show(i: InviteState) {
  const onDone = vi.fn()
  const r = renderPage(<InviteActions employeeId="e1" name="Old Timer" email="old@example.com" invite={i} onDone={onDone} />)
  return { ...r, onDone }
}

// jsdom has no <dialog> methods; the confirm dialog needs them.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true }
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false }

beforeEach(() => {
  vi.resetAllMocks()
  api.inviteReminder.mockResolvedValue({} as OnboardingView)
  api.resendInvite.mockResolvedValue({} as OnboardingView)
})

describe('Invite actions', () => {
  it('offers a reminder while the first password works, and sends it without a new password', async () => {
    const { user, onDone } = show(invite())
    await user.click(screen.getByRole('button', { name: /Send a reminder/ }))
    expect(api.inviteReminder).toHaveBeenCalledWith('e1')
    expect(api.resendInvite).not.toHaveBeenCalled()
    expect(onDone).toHaveBeenCalled()
  })

  it('asks before replacing a password that still works', async () => {
    const { user } = show(invite())
    await user.click(screen.getByRole('button', { name: /Send a new invite/ }))
    expect(api.resendInvite).not.toHaveBeenCalled()
    expect(await screen.findByText(/will stop working/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Send new invite' }))
    expect(api.resendInvite).toHaveBeenCalledWith('e1')
  })

  it('offers only a new invite, with no confirmation, once the password has expired', async () => {
    const { user } = show(invite({ expired: true, expires_at: inPast, can_remind: false }))
    expect(screen.queryByRole('button', { name: /Send a reminder/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Send a new invite/ }))
    expect(api.resendInvite).toHaveBeenCalledWith('e1')
  })

  it('offers only a new invite when the invite email failed', () => {
    show(invite({ last_invite_status: 'failed', can_remind: false }))
    expect(screen.queryByRole('button', { name: /Send a reminder/ })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Send a new invite/ })).toBeInTheDocument()
  })
})
