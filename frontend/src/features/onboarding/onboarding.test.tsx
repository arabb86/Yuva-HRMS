import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'

import type { EmployeeDetail, OnboardingView } from '@/api/types'
import { BankStep, PersonalStep, Wizard } from './NewHirePage'

function createMockView(overrides?: Partial<EmployeeDetail>, viewOverrides?: Partial<OnboardingView>): OnboardingView {
  const baseEmployee: EmployeeDetail = {
    id: 'emp-123',
    employee_id: 'YIS0010',
    full_name: 'Test Candidate',
    personal_email: 'candidate@example.com',
    work_email: null,
    mobile: '9876543210',
    employment_status: 'active',
    onboarding_status: 'in_progress',
    date_of_joining: '2026-12-01',
    department: null,
    designation: null,
    location: null,
    employment_type: 'full_time',
    has_login: true,
    date_of_birth: null,
    gender: null,
    address: null,
    pan_masked: null,
    bank_account_masked: null,
    bank_ifsc: null,
    bank_name: null,
    emergency_contacts: null,
    shift: null,
    viewer: {
      relation: 'self',
      can_edit_employment: false,
      can_edit_personal: true,
      can_edit_contact: true,
      can_edit_emergency: true,
      can_reveal_pan: true,
      can_view_documents: true,
      can_manage_documents: true,
      can_view_history: false,
      can_reveal_bank: true,
      can_manage_onboarding: false,
    },
    ...overrides,
  }

  return {
    status: 'in_progress',
    editable: true,
    note: null,
    submitted_at: null,
    completed_at: null,
    flagged_at: null,
    reminder_sent_at: null,
    reminder_due_on: null,
    checklist: [],
    requirements: [],
    progress_done: 0,
    progress_total: 6,
    can_submit: false,
    submit_blockers: ['personal', 'bank'],
    can_activate: false,
    activate_blockers: [],
    new_hire: true,
    offer: null,
    can_release_offer: false,
    release_blockers: [],
    can_upload_signed: false,
    employee: baseEmployee,
    roles: [],
    can_change_roles: false,
    ...viewOverrides,
  }
}

function renderWithClient(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>)
}

describe('Onboarding steps unit tests (NewHirePage)', () => {
  describe('PersonalStep', () => {
    it('marks required fields with *', () => {
      const view = createMockView()
      renderWithClient(
        <PersonalStep view={view} onNext={vi.fn()} registerActions={vi.fn()} />
      )

      // Date of birth is a required field in personal details
      const dobLabel = screen.getByText(/Date of birth/i)
      expect(dobLabel).toBeInTheDocument()
      const asterisk = dobLabel.querySelector('span')
      expect(asterisk).toHaveTextContent('*')
    })

    it('shows masked PAN when already saved', () => {
      const view = createMockView({
        pan_masked: 'ABCDE••••F',
      })

      renderWithClient(
        <PersonalStep view={view} onNext={vi.fn()} registerActions={vi.fn()} />
      )

      // The hint displays the saved masked value
      expect(screen.getByText(/Saved: ABCDE••••F/i)).toBeInTheDocument()
    })
  })

  describe('BankStep', () => {
    it('marks required fields (Account number, IFSC, Bank name) with * when no account is saved', () => {
      const view = createMockView({ bank_account_masked: null })
      renderWithClient(
        <BankStep view={view} onNext={vi.fn()} onBack={vi.fn()} registerActions={vi.fn()} />
      )

      const accountLabel = screen.getByText(/^Account number/i)
      expect(accountLabel.querySelector('span')).toHaveTextContent('*')

      const ifscLabel = screen.getByText(/^IFSC/i)
      expect(ifscLabel.querySelector('span')).toHaveTextContent('*')

      const bankNameLabel = screen.getByText(/^Bank name/i)
      expect(bankNameLabel.querySelector('span')).toHaveTextContent('*')
    })

    it('shows masked bank account number after saving and makes re-entry optional', () => {
      const view = createMockView({
        bank_account_masked: '••••••••1234',
        bank_ifsc: 'HDFC0001234',
        bank_name: 'HDFC Bank',
      })

      renderWithClient(
        <BankStep view={view} onNext={vi.fn()} onBack={vi.fn()} registerActions={vi.fn()} />
      )

      // Verify masked account number hint is displayed
      expect(screen.getByText(/Saved: ••••••••1234/i)).toBeInTheDocument()

      // When bank_account_masked is present, Account number is no longer marked required with *
      const accountLabel = screen.getByText(/^Account number/i)
      expect(accountLabel.querySelector('span')).toBeNull()
    })
  })

  describe('Wizard navigation and validation blocking', () => {
    it('blocks "Save and continue" in Personal step when required date_of_birth is empty', async () => {
      const view = createMockView({ date_of_birth: null })
      renderWithClient(<Wizard view={view} />)

      const continueBtn = screen.getByRole('button', { name: /Save and continue/i })
      fireEvent.click(continueBtn)

      // Error message should appear in field error and banner
      const errMsgs = await screen.findAllByText('Date of birth: This is required.')
      expect(errMsgs.length).toBeGreaterThanOrEqual(1)

      // Active step must remain on Personal details
      const personalStepBtn = screen.getByRole('button', { name: /Personal details/i })
      expect(personalStepBtn).toHaveAttribute('aria-current', 'step')
    })

    it('blocks advancing when required bank fields are empty', async () => {
      // Personal, contact, address and emergency steps done, starts on bank step
      const view = createMockView(
        {
          date_of_birth: '1995-05-15',
          bank_account_masked: null,
          bank_ifsc: null,
          bank_name: null,
        },
        {
          checklist: [
            { key: 'personal', label: 'Personal details', done: true, missing: [] },
            { key: 'contact', label: 'Contact', done: true, missing: [] },
            { key: 'address', label: 'Address', done: true, missing: [] },
            { key: 'emergency', label: 'Emergency contact', done: true, missing: [] },
            { key: 'bank', label: 'Bank details', done: false, missing: [] },
          ],
        }
      )

      renderWithClient(<Wizard view={view} />)

      const continueBtn = screen.getByRole('button', { name: /Save and continue/i })
      fireEvent.click(continueBtn)

      const errMsgs = await screen.findAllByText('Account number: This is required.')
      expect(errMsgs.length).toBeGreaterThanOrEqual(1)

      const bankStepBtn = screen.getByRole('button', { name: /Bank details/i })
      expect(bankStepBtn).toHaveAttribute('aria-current', 'step')
    })
  })
})
