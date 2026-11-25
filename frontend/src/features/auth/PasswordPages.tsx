import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { z } from 'zod'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/client'
import { Banner, Button, PasswordField, TextField } from '@/components/ui'
import { applyServerErrors } from '@/lib/forms'
import { AuthCard } from './AuthLayout'
import { useAuth } from './AuthProvider'

const GUIDANCE = 'At least 10 characters, with letters and numbers. Don’t include your Employee ID.'

/* ---------------- Forgot password ---------------- */

export function ForgotPasswordPage() {
  const [sent, setSent] = useState<string | null>(null)
  const { register, handleSubmit, formState } = useForm<{ employeeId: string }>({
    resolver: zodResolver(z.object({ employeeId: z.string().trim().min(1, 'Enter your Employee ID.') })),
  })
  const [error, setError] = useState<string | null>(null)

  const onSubmit = handleSubmit(async ({ employeeId }) => {
    setError(null)
    try {
      const res = await authApi.forgotPassword(employeeId)
      setSent(res.message)
    } catch (err) {
      // Too many requests from this network (25 Nov 2026): show the server's message, which says how long to wait.
      setError(err instanceof ApiError && err.code === 'too_many_attempts' ? err.message : 'Something went wrong. Try again in a minute.')
    }
  })

  return (
    <AuthCard heading="Reset your password" subheading="We’ll email a reset link to the personal email HR has on file for you." footer={<Link className="font-semibold text-brand hover:underline" to="/login">Back to sign in</Link>}>
      {sent ? (
        <Banner kind="good" title="Check your email">
          {sent} The link expires in 30 minutes.
        </Banner>
      ) : (
        <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
          {error && <Banner kind="bad">{error}</Banner>}
          <TextField
            label="Employee ID"
            placeholder="YIS0001"
            autoComplete="username"
            autoCapitalize="characters"
            autoFocus
            inputClassName="tabular font-semibold tracking-[0.04em] uppercase"
            error={formState.errors.employeeId?.message}
            {...register('employeeId')}
          />
          <Button type="submit" busy={formState.isSubmitting} className="mt-2 h-11 w-full">
            Send reset link
          </Button>
        </form>
      )}
    </AuthCard>
  )
}

/* ---------------- Reset password (from the emailed link) ---------------- */

const newPasswordSchema = z
  .object({ newPassword: z.string().min(1, 'Enter a new password.'), confirm: z.string() })
  .refine((v) => v.newPassword === v.confirm, { path: ['confirm'], message: 'The passwords don’t match.' })

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [done, setDone] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const { register, handleSubmit, setError, formState } = useForm<z.infer<typeof newPasswordSchema>>({
    resolver: zodResolver(newPasswordSchema),
  })

  const onSubmit = handleSubmit(async ({ newPassword }) => {
    setFormError(null)
    try {
      await authApi.resetPassword(token, newPassword)
      setDone(true)
    } catch (err) {
      setFormError(applyServerErrors(err, setError, { new_password: 'newPassword' }))
    }
  })

  if (!token) {
    return (
      <AuthCard heading="Reset your password">
        <Banner kind="bad">This reset link is incomplete. Open the link from your email again, or request a new one.</Banner>
        <Link to="/forgot-password" className="mt-4 inline-block font-semibold text-brand hover:underline">
          Request a new link
        </Link>
      </AuthCard>
    )
  }

  return (
    <AuthCard heading="Choose a new password" footer={<Link className="font-semibold text-brand hover:underline" to="/login">Back to sign in</Link>}>
      {done ? (
        <div className="flex flex-col gap-4">
          <Banner kind="good" title="Password updated">
            Sign in with your Employee ID and the new password.
          </Banner>
          <Link to="/login" className="font-semibold text-brand hover:underline">
            Sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
          {formError && <Banner kind="bad">{formError}</Banner>}
          <PasswordField label="New password" autoComplete="new-password" hint={GUIDANCE} autoFocus
            error={formState.errors.newPassword?.message} {...register('newPassword')} />
          <PasswordField label="Confirm new password" autoComplete="new-password"
            error={formState.errors.confirm?.message} {...register('confirm')} />
          <Button type="submit" busy={formState.isSubmitting} className="mt-2 h-11 w-full">
            Save new password
          </Button>
        </form>
      )}
    </AuthCard>
  )
}

/* ---------------- Change password (forced at first sign-in, or by choice) ---------------- */

const changeSchema = z
  .object({
    currentPassword: z.string().min(1, 'Enter your current password.'),
    newPassword: z.string().min(1, 'Enter a new password.'),
    confirm: z.string(),
  })
  .refine((v) => v.newPassword === v.confirm, { path: ['confirm'], message: 'The passwords don’t match.' })
type ChangeValues = z.infer<typeof changeSchema>

export function ChangePasswordPage() {
  const { me, reload, signOut } = useAuth()
  const navigate = useNavigate()
  const forced = !!me?.must_change_password
  const [formError, setFormError] = useState<string | null>(null)
  const { register, handleSubmit, setError, formState } = useForm<ChangeValues>({ resolver: zodResolver(changeSchema) })

  const onSubmit = handleSubmit(async ({ currentPassword, newPassword }) => {
    setFormError(null)
    try {
      await authApi.changePassword(currentPassword, newPassword)
      await reload()
      navigate('/', { replace: true })
    } catch (err) {
      setFormError(
        applyServerErrors(err, setError, { current_password: 'currentPassword', new_password: 'newPassword' }),
      )
    }
  })

  return (
    <AuthCard
      heading={forced ? `Welcome${me ? `, ${me.full_name.split(' ')[0]}` : ''}` : 'Change password'}
      subheading={forced ? 'Replace the temporary password from your invite email before you continue.' : 'Choose a new password for your YUVA HRMS account.'}
      footer={
        <button type="button" onClick={() => signOut().then(() => navigate('/login'))} className="font-semibold text-brand hover:underline">
          Sign out
        </button>
      }
    >
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        {formError && <Banner kind="bad">{formError}</Banner>}
        <PasswordField label={forced ? 'Temporary password' : 'Current password'} autoComplete="current-password" autoFocus
          error={formState.errors.currentPassword?.message} {...register('currentPassword')} />
        <PasswordField label="New password" autoComplete="new-password" hint={GUIDANCE}
          error={formState.errors.newPassword?.message} {...register('newPassword')} />
        <PasswordField label="Confirm new password" autoComplete="new-password"
          error={formState.errors.confirm?.message} {...register('confirm')} />
        <Button type="submit" busy={formState.isSubmitting} className="mt-2 h-11 w-full">
          Save password
        </Button>
      </form>
    </AuthCard>
  )
}
