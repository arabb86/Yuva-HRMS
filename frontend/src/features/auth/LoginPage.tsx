import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { z } from 'zod'

import { ApiError } from '@/api/client'
import { Banner, Button, PasswordField, TextField } from '@/components/ui'
import { AuthCard } from './AuthLayout'
import { useAuth } from './AuthProvider'

const schema = z.object({
  employeeId: z.string().trim().min(1, 'Enter your Employee ID.'),
  password: z.string().min(1, 'Enter your password.'),
})
type Values = z.infer<typeof schema>

export function LoginPage() {
  const { signIn, sessionExpired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [formError, setFormError] = useState<{ kind: 'bad' | 'attention'; text: string } | null>(null)
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { employeeId: '', password: '' } })

  const onSubmit = handleSubmit(async ({ employeeId, password }) => {
    setFormError(null)
    try {
      const me = await signIn(employeeId, password)
      navigate(me.must_change_password ? '/change-password' : from, { replace: true })
    } catch (err) {
      if (err instanceof ApiError && (err.code === 'account_locked' || err.code === 'too_many_attempts' || err.code === 'temporary_password_expired')) {
        setFormError({ kind: 'attention', text: err.message })
      } else if (err instanceof ApiError) {
        setFormError({ kind: 'bad', text: err.message })
      } else {
        setFormError({ kind: 'bad', text: 'Something went wrong. Try again.' })
      }
    }
  })

  return (
    <AuthCard heading="Welcome back" subheading="Sign in with your Employee ID, for example YIS0001." footer="Trouble signing in? Contact HR.">
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        {sessionExpired && !formError && (
          <Banner kind="info" title="You were signed out">
            Your session expired. Sign in again to continue.
          </Banner>
        )}
        {formError && <Banner kind={formError.kind}>{formError.text}</Banner>}
        <TextField
          label="Employee ID"
          placeholder="YIS0001"
          autoComplete="username"
          autoCapitalize="characters"
          spellCheck={false}
          autoFocus
          inputClassName="tabular h-14 text-[22px] font-bold tracking-[0.06em] uppercase placeholder:font-semibold placeholder:tracking-[0.06em]"
          error={errors.employeeId?.message}
          {...register('employeeId')}
        />
        <PasswordField label="Password" autoComplete="current-password" error={errors.password?.message} {...register('password')} />
        <Button type="submit" busy={isSubmitting} className="mt-2 h-11 w-full">
          Sign in
        </Button>
        <Link to="/forgot-password" className="self-start text-[14px] font-semibold text-brand hover:underline">
          Forgot password?
        </Link>
      </form>
    </AuthCard>
  )
}
