// @vitest-environment jsdom
/**
 * Documents tab (15 Dec 2026): HR views but never downloads or uploads; Delete asks for a reason and the employee is
 * asked for a new one; company letters can't be deleted. The employee views, downloads and uploads what HR asks for.
 * The API is mocked, so no server is needed.
 */
import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as empApi from '@/api/employees'
import type { DocumentRequest, EmployeeDetail, EmployeeDocument } from '@/api/types'
import { renderPage } from '@/test/render'

import { DocumentsTab } from './ProfileView'

vi.mock('@/api/employees')
const api = vi.mocked(empApi)

HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true }
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false }

const now = new Date().toISOString()
function doc(change: Partial<EmployeeDocument>): EmployeeDocument {
  return {
    id: 'd1', category: 'id_proof', title: 'PAN card', original_filename: 'pan.pdf', content_type: 'application/pdf', size_bytes: 2048,
    uploaded_at: now, uploaded_by: 'Ahmed', document_type: null, review_status: 'verified', review_note: null, reviewed_at: now,
    system_letter: false, request_id: null, ...change,
  }
}
const request: DocumentRequest = {
  id: 'r1', employee_id: 'e1', employee_code: 'YIS0006', full_name: 'Ahmed Khan', title: 'Aadhaar card', category: 'id_proof',
  reason: 'Scan is blurry', status: 'open', requested_at: now, uploaded_at: null, document_id: null,
}
function emp(relation: 'hr' | 'self'): EmployeeDetail {
  return { id: 'e1', full_name: 'Ahmed Khan', viewer: { relation, can_manage_documents: relation === 'hr', can_view_documents: true } } as unknown as EmployeeDetail
}

beforeEach(() => {
  vi.resetAllMocks()
  api.listDocuments.mockResolvedValue([doc({}), doc({ id: 'd2', title: 'Offer letter', category: 'offer_letter', system_letter: true, review_status: null })])
  api.listRequests.mockResolvedValue([request])
  api.removeDocument.mockResolvedValue(undefined)
  api.viewDocumentPath.mockImplementation((e, d) => `/employees/${e}/documents/${d}/view`)
})

describe('Documents tab for HR', () => {
  it('shows View and Request, never Upload or Download; letters have no Delete', async () => {
    renderPage(<DocumentsTab emp={emp('hr')} />)
    expect(await screen.findAllByRole('button', { name: /^View$/ })).toHaveLength(2)
    expect(screen.queryByRole('button', { name: /Download/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /^Upload/ })).toBeNull()
    expect(screen.getByRole('button', { name: /Request a document/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete PAN card' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete Offer letter' })).toBeNull()
    expect(screen.getByText('Waiting for Ahmed: Aadhaar card')).toBeInTheDocument()
  })

  it('needs a reason before deleting, then sends it', async () => {
    const { user } = renderPage(<DocumentsTab emp={emp('hr')} />)
    await user.click(await screen.findByRole('button', { name: 'Delete PAN card' }))
    const dialog = screen.getByRole('dialog')
    const ok = within(dialog).getByRole('button', { name: 'OK, delete' })
    expect(ok).toBeDisabled()
    expect(within(dialog).getByText(/permanently deletes/)).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText(/Reason/), 'Scan is blurry')
    await user.click(ok)
    expect(api.removeDocument).toHaveBeenCalledWith('e1', 'd1', 'Scan is blurry')
  })

  it('offers Verify and Reject for a new upload instead of Delete', async () => {
    api.listDocuments.mockResolvedValue([doc({ review_status: 'pending', request_id: 'r1' })])
    renderPage(<DocumentsTab emp={emp('hr')} />)
    expect(await screen.findByRole('button', { name: /Verify/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reject' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete PAN card' })).toBeNull()
  })
})

describe('Documents tab for the employee', () => {
  it('shows View and Download, HR’s request with an Upload button, and no Delete', async () => {
    renderPage(<DocumentsTab emp={emp('self')} />)
    expect(await screen.findByText('HR asked you to upload your Aadhaar card')).toBeInTheDocument()
    expect(screen.getByText(/Scan is blurry/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Upload$/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Download PAN card' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Delete/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /Request a document/ })).toBeNull()
  })
})
