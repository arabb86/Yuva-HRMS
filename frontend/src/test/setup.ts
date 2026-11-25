// Runs before every test file (see `test.setupFiles` in vite.config.ts).
// Adds screen checks such as expect(el).toBeInTheDocument(), and clears the page after each test.
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(() => cleanup())

// jsdom (the fake browser screen tests run in) has no scrolling; the app scrolls to the top when a step changes.
// Only screen tests run in jsdom; plain tests (like forms.test.ts) have no window at all.
if (typeof window !== 'undefined') window.scrollTo = () => {}
