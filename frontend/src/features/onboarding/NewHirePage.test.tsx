// @vitest-environment jsdom
/**
 * Screen tests for the new hire's onboarding form (25 Nov 2026).
 * They check the fixes from 24 Nov: required fields marked with *, Save and continue blocked when one is empty,
 * saved PAN shown masked, and nothing lost when jumping between steps.
 *
 * The API is replaced by test data (src/test/onboarding-me.json, a real /onboarding/me answer for a test hire),
 * so these tests need no server or database.
 */
import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as onbApi from '@/api/onboarding'
import type { OnboardingView } from '@/api/types'
import { renderPage } from '@/test/render'
import fixture from '@/test/onboarding-me.json'

import { NewHirePage } from './NewHirePage'

vi.mock('@/api/onboarding')
vi.mock('@/features/auth/AuthProvider', () => ({ useAuth: () => ({ signOut: vi.fn() }) }))

const api = vi.mocked(onbApi)

/** The test hire's onboarding, with any changes a test needs. Steps done: Contact and Documents only. */
function hire(change: (v: OnboardingView) => void = () => {}): OnboardingView {
  const v = structuredClone(fixture) as unknown as OnboardingView
  change(v)
  return v
}

/** The visible label of a field (where the red * is drawn). */
const labelOf = (field: HTMLElement) => document.querySelector(`label[for="${field.id}"]`)

/** The step list on the left, to click a step by name. */
const stepList = () => screen.getByRole('button', { name: /Personal details/ }).closest('ol, ul, nav') as HTMLElement

beforeEach(() => {
  vi.resetAllMocks()
})

describe('Personal details step', () => {
  it('says which fields are required and marks them with *', async () => {
    api.getMine.mockResolvedValue(hire())
    renderPage(<NewHirePage />)

    expect(await screen.findByRole('heading', { name: 'Personal details' })).toBeInTheDocument()
    expect(screen.getByText(/are required\./)).toBeInTheDocument()
    expect(labelOf(screen.getByLabelText(/Date of birth/))).toHaveTextContent('Date of birth *')
    expect(labelOf(screen.getByLabelText(/PAN \(optional\)/))).not.toHaveTextContent('*')
  })

  it('stays on the step and says what is missing when Date of birth is empty', async () => {
    api.getMine.mockResolvedValue(hire())
    const { user } = renderPage(<NewHirePage />)
    await screen.findByRole('heading', { name: 'Personal details' })

    await user.click(screen.getByRole('button', { name: /Save and continue/ }))

    expect(screen.getAllByText('Date of birth: This is required.').length).toBeGreaterThan(0)
    expect(screen.getByRole('heading', { name: 'Personal details' })).toBeInTheDocument()
    expect(api.saveMine).not.toHaveBeenCalled()
  })

  it('turns PAN into capitals and stops at 10 characters', async () => {
    api.getMine.mockResolvedValue(hire())
    const { user } = renderPage(<NewHirePage />)
    const pan = await screen.findByLabelText(/PAN \(optional\)/)

    await user.type(pan, 'edgpr8352kbfgfgfg')

    expect(pan).toHaveValue('EDGPR8352K')
  })

  it('shows a saved PAN masked, so the empty box does not look like it was lost', async () => {
    api.getMine.mockResolvedValue(hire((v) => { v.employee.date_of_birth = '1999-11-05'; v.employee.pan_masked = 'XXXXX1234X' }))
    const { user } = renderPage(<NewHirePage />)
    await user.click(await screen.findByRole('button', { name: /Personal details/ }))

    expect(await screen.findByText('Saved: XXXXX1234X. Type a new one only to change it.')).toBeInTheDocument()
  })
})

describe('moving between steps', () => {
  it('saves what was typed before jumping to another step', async () => {
    const start = hire((v) => { v.employee.date_of_birth = '1999-11-05' })
    api.getMine.mockResolvedValue(start)
    api.saveMine.mockResolvedValue(start)
    const { user } = renderPage(<NewHirePage />)
    await user.click(await screen.findByRole('button', { name: /Personal details/ }))

    await user.type(await screen.findByLabelText(/PAN \(optional\)/), 'abcde1234f')
    await user.selectOptions(screen.getByLabelText(/Gender/), 'female')
    await user.click(within(stepList()).getByRole('button', { name: /Bank details/ }))

    expect(api.saveMine).toHaveBeenCalledWith({ pan: 'ABCDE1234F', gender: 'female' })
    expect(await screen.findByRole('heading', { name: 'Bank details' })).toBeInTheDocument()
  })

  it('does not move on when the typed PAN is wrong, and says why', async () => {
    api.getMine.mockResolvedValue(hire((v) => { v.employee.date_of_birth = '1999-11-05' }))
    const { user } = renderPage(<NewHirePage />)
    await user.click(await screen.findByRole('button', { name: /Personal details/ }))

    await user.type(await screen.findByLabelText(/PAN \(optional\)/), 'abc12')
    await user.click(within(stepList()).getByRole('button', { name: /Bank details/ }))

    expect(screen.getByRole('heading', { name: 'Personal details' })).toBeInTheDocument()
    expect(screen.getAllByText('PAN looks like ABCDE1234F.').length).toBeGreaterThan(0)
    expect(api.saveMine).not.toHaveBeenCalled()
  })
})
