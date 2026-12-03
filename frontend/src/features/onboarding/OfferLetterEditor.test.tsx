// @vitest-environment jsdom
/**
 * Screen tests for the offer letter editor HR uses to write the letter (3 Dec 2026).
 * The API is replaced by test data, so no server is needed.
 */
import { screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import * as onbApi from '@/api/onboarding'
import type { OfferLetterView, OnboardingView } from '@/api/types'
import { renderPage } from '@/test/render'

import { OfferLetterEditor } from './OfferLetterEditor'

vi.mock('@/api/onboarding')
const api = vi.mocked(onbApi)

// jsdom has no <dialog>.showModal(); opening it is just setting the attribute.
HTMLDialogElement.prototype.showModal = function showModal() { this.setAttribute('open', '') }
HTMLDialogElement.prototype.close = function close() { this.removeAttribute('open') }

const markers = [
  { key: 'name', label: 'Name', value: 'Neha Joshi' },
  { key: 'role', label: 'Role', value: 'Software Engineer' },
  { key: 'joining_date', label: 'Joining date', value: '1 Jan 2027' },
  { key: 'release_date', label: 'Release date', value: '3 Dec 2026' },
]
const para = (text: string) => ({ type: 'paragraph' as const, text, items: [], rows: [], header: true })
const view = (draftText?: string, extra: Partial<OfferLetterView> = {}): OfferLetterView => ({
  markers,
  draft: draftText === undefined ? null : { content: { blocks: [para(draftText)] }, based_on_id: null, based_on_name: null, updated_at: '2026-12-03T10:00:00Z', updated_by: 'Hema Rao' },
  ...extra,
})

function open(props: Partial<React.ComponentProps<typeof OfferLetterEditor>> = {}) {
  const onReleased = vi.fn()
  const onClose = vi.fn()
  const r = renderPage(
    <OfferLetterEditor onClose={onClose} employeeId="e1" name="Neha Joshi" email="neha@example.com" canRelease onReleased={onReleased} {...props} />,
  )
  return { ...r, onReleased, onClose }
}

beforeEach(() => {
  vi.resetAllMocks()
  api.listLetterTexts.mockResolvedValue([{ id: 't1', name: 'Standard offer letter', created_at: '2026-12-01T00:00:00Z', created_by: 'Hema Rao' }])
  api.saveOfferDraft.mockResolvedValue({})
})

describe('Offer letter editor', () => {
  it('opens blank when there is no draft, with Preview and Release switched off', async () => {
    api.getOfferLetter.mockResolvedValue(view())
    open()
    expect(await screen.findByLabelText('Paragraph text')).toHaveValue('')
    expect(screen.getByRole('button', { name: /Preview/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Release offer letter/ })).toBeDisabled()
  })

  it('brings back the saved draft', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{name}}, welcome.'))
    open()
    expect(await screen.findByLabelText('Paragraph text')).toHaveValue('Dear {{name}}, welcome.')
  })

  it('puts a marker at the cursor and saves the draft by itself', async () => {
    api.getOfferLetter.mockResolvedValue(view())
    const { user } = open()
    const field = await screen.findByLabelText('Paragraph text')
    await user.type(field, 'Dear ')
    await user.click(screen.getByRole('button', { name: 'Name' }))
    expect(field).toHaveValue('Dear {{name}}')
    await waitFor(() => expect(api.saveOfferDraft).toHaveBeenCalled(), { timeout: 4000 })
    const [id, content] = api.saveOfferDraft.mock.calls.at(-1)!
    expect(id).toBe('e1')
    expect(content.blocks).toHaveLength(1)
    expect(content.blocks[0].text).toBe('Dear {{name}}')
    expect(await screen.findByText('Draft saved')).toBeInTheDocument()
  })

  it('makes the selected text bold', async () => {
    api.getOfferLetter.mockResolvedValue(view('Your CTC is high'))
    const { user } = open()
    const field = (await screen.findByLabelText('Paragraph text')) as HTMLTextAreaElement
    field.focus()
    field.setSelectionRange(12, 16)
    await user.click(screen.getByRole('button', { name: /Bold/ }))
    expect(field).toHaveValue('Your CTC is **high**')
  })

  it('warns when a marker has no value yet', async () => {
    api.getOfferLetter.mockResolvedValue(view('x', { markers: markers.map((m) => (m.key === 'role' ? { ...m, value: null } : m)) }))
    open()
    expect(await screen.findByText(/Role isn’t set for Neha yet/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Role \(not set\)/ })).toBeInTheDocument()
  })

  it('sends only the filled-in blocks when previewing', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{name}}'))
    api.previewOffer.mockResolvedValue(undefined)
    const { user } = open()
    await screen.findByLabelText('Paragraph text')
    await user.click(screen.getByRole('button', { name: /Bullets/ })) // added, left empty
    await user.click(screen.getByRole('button', { name: /Preview/ }))
    await waitFor(() => expect(api.previewOffer).toHaveBeenCalled())
    const [id, name, content] = api.previewOffer.mock.calls[0]
    expect([id, name]).toEqual(['e1', 'Neha Joshi'])
    expect(content.blocks.map((b) => b.type)).toEqual(['paragraph'])
    expect(content.blocks[0]).not.toHaveProperty('key')
  })

  it('shows the server’s reason when the preview is refused', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{nmae}}'))
    api.previewOffer.mockRejectedValue(new ApiError(400, 'unknown_marker', 'The letter uses {{nmae}}, which the system doesn’t know.'))
    const { user } = open()
    await screen.findByLabelText('Paragraph text')
    await user.click(screen.getByRole('button', { name: /Preview/ }))
    expect(await screen.findByText(/which the system doesn’t know/)).toBeInTheDocument()
  })

  it('asks before releasing, then sends the letter and reports it', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{name}}'))
    const released = { status: 'offer_released' } as OnboardingView
    api.releaseOffer.mockResolvedValue(released)
    const { user, onReleased } = open()
    await screen.findByLabelText('Paragraph text')
    await user.click(screen.getByRole('button', { name: /Release offer letter/ }))
    expect(api.releaseOffer).not.toHaveBeenCalled() // nothing is sent until HR confirms
    expect(screen.getByText(/neha@example.com/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Release and email/ }))
    await waitFor(() => expect(onReleased).toHaveBeenCalledWith(released))
    expect(api.releaseOffer.mock.calls[0][1].blocks[0].text).toBe('Dear {{name}}')
  })

  it('keeps the letter and says why when SharePoint is down', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{name}}'))
    api.releaseOffer.mockRejectedValue(new ApiError(503, 'storage_unavailable', 'SharePoint can’t be reached right now. Nothing was sent. Try again in a few minutes.'))
    const { user, onReleased } = open()
    await screen.findByLabelText('Paragraph text')
    await user.click(screen.getByRole('button', { name: /Release offer letter/ }))
    await user.click(screen.getByRole('button', { name: /Release and email/ }))
    expect(await screen.findByText(/Nothing was sent/)).toBeInTheDocument()
    expect(onReleased).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Paragraph text')).toHaveValue('Dear {{name}}')
    expect(screen.getByRole('button', { name: /Release offer letter/ })).toBeEnabled() // HR can try again
  })

  it('cannot release while the onboarding page says it isn’t ready', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{name}}'))
    open({ canRelease: false })
    await screen.findByLabelText('Paragraph text')
    expect(screen.getByRole('button', { name: /Release offer letter/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Preview/ })).toBeEnabled()
  })

  it('starts from a saved text, asking first when the editor already has writing', async () => {
    api.getOfferLetter.mockResolvedValue(view())
    api.getLetterText.mockResolvedValue({
      id: 't1', name: 'Standard offer letter', created_at: '', created_by: null, content: { blocks: [para('Saved wording for {{name}}')] },
    })
    const { user } = open()
    const field = await screen.findByLabelText('Paragraph text')
    await screen.findByRole('option', { name: 'Standard offer letter' })
    await user.selectOptions(screen.getByLabelText('Start from'), 't1') // empty editor: no question
    await waitFor(() => expect(screen.getByLabelText('Paragraph text')).toHaveValue('Saved wording for {{name}}'))
    await user.type(screen.getByLabelText('Paragraph text'), ' plus my own words')
    await user.selectOptions(screen.getByLabelText('Start from'), '') // Blank, but there is writing now
    const ask = screen.getByText('Replace what you’ve written?').closest('div') as HTMLElement
    await user.click(within(ask.parentElement as HTMLElement).getByRole('button', { name: 'Keep mine' }))
    expect(screen.getByLabelText('Paragraph text')).toHaveValue('Saved wording for {{name}} plus my own words')
    expect(field).toBeDefined()
  })

  it('saves what is written as a starting text', async () => {
    api.getOfferLetter.mockResolvedValue(view('Dear {{name}}'))
    api.saveLetterText.mockResolvedValue({ id: 't2', name: 'My text', created_at: '', created_by: null })
    const { user } = open()
    await screen.findByLabelText('Paragraph text')
    await user.click(screen.getByRole('button', { name: /Save as starting text/ }))
    await user.type(screen.getByLabelText('Name for this starting text'), 'My text')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.saveLetterText).toHaveBeenCalled())
    expect(api.saveLetterText.mock.calls[0][0]).toBe('My text')
    expect(api.saveLetterText.mock.calls[0][1].blocks[0].text).toBe('Dear {{name}}')
  })

  it('edits a table: adds a row and a column', async () => {
    api.getOfferLetter.mockResolvedValue(view('x'))
    api.previewOffer.mockResolvedValue(undefined)
    const { user } = open()
    await screen.findByLabelText('Paragraph text')
    await user.click(screen.getByRole('button', { name: /Table/ }))
    await user.type(screen.getByLabelText('Row 1, column 1'), 'Component')
    await user.click(screen.getByRole('button', { name: 'Add row' }))
    await user.click(screen.getByRole('button', { name: 'Add column' }))
    await user.type(screen.getByLabelText('Row 3, column 3'), '5')
    await user.click(screen.getByRole('button', { name: /Preview/ }))
    await waitFor(() => expect(api.previewOffer).toHaveBeenCalled())
    const table = api.previewOffer.mock.calls[0][2].blocks.find((b) => b.type === 'table')!
    expect(table.rows).toHaveLength(3)
    expect(table.rows.every((r) => r.length === 3)).toBe(true)
    expect(table.rows[0][0]).toBe('Component')
    expect(table.rows[2][2]).toBe('5')
  })
})
