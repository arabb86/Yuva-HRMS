/**
 * Shared helpers for screen tests (25 Nov 2026).
 *
 * renderPage(<SomePage />) draws a page with the same wrappers the app uses (data cache, router, toasts),
 * so the page behaves as it does in the browser. Mock the API module the page calls with vi.mock(...)
 * in the test file, and answer each call with test data.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'

import { ToastProvider } from '@/components/toast'

export function renderPage(ui: ReactElement) {
  // No retries: a failing call should fail the test at once, not after three tries.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  const user = userEvent.setup()
  const result = render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ToastProvider>{ui}</ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { user, client, ...result }
}
