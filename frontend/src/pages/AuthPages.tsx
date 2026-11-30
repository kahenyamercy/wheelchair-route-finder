import { zodResolver } from '@hookform/resolvers/zod'
import { CircleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { z } from 'zod'
import { FormField } from '../components/FormField'
import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'

/** Only allow in-app paths after sign-in (no open redirects). */
function safeNext(next: string | null) {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : '/account'
}

const loginSchema = z.object({
  email: z.string().trim().email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
})

export const registerSchema = z
  .object({
    display_name: z.string().trim().max(80, 'Keep it under 80 characters.').optional(),
    email: z.string().trim().email('Enter a valid email address.'),
    password: z.string().min(10, 'Use at least 10 characters.'),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'The passwords do not match.' })

function ServerError({ error }: { error: string | null }) {
  if (!error) return null
  return (
    <p role="alert" className="flex gap-2 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">
      <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden="true" /> {error}
    </p>
  )
}

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [serverError, setServerError] = useState<string | null>(null)
  const { register, handleSubmit, formState } = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) })

  const onSubmit = handleSubmit(async (v) => {
    setServerError(null)
    try {
      await login(v.email, v.password)
      navigate(safeNext(params.get('next')), { replace: true })
    } catch (err) {
      setServerError(err instanceof ApiError && err.status === 401
        ? 'That email and password do not match an account.'
        : err instanceof ApiError ? err.message : 'Sign-in failed. Please try again.')
    }
  })

  return (
    <div className="mx-auto w-full max-w-md px-4 py-10">
      <p className="eyebrow">Account</p>
      <h1 className="mt-2 text-4xl">Sign in</h1>
      <form noValidate onSubmit={onSubmit} className="mt-6 grid gap-4">
        <ServerError error={serverError} />
        <FormField label="Email" type="email" autoComplete="email" {...register('email')} error={formState.errors.email?.message} />
        <FormField label="Password" type="password" autoComplete="current-password" {...register('password')}
          error={formState.errors.password?.message} />
        <button type="submit" className="btn-primary w-full" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
      <p className="mt-6 text-neutral-700">
        New here? <Link to={`/register${params.get('next') ? `?next=${encodeURIComponent(params.get('next')!)}` : ''}`}
          className="font-semibold text-brand-700 underline">Create an account</Link>
      </p>
    </div>
  )
}

export function RegisterPage() {
  const { register: signUp } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [serverError, setServerError] = useState<string | null>(null)
  const { register, handleSubmit, formState, setError } = useForm<z.infer<typeof registerSchema>>({ resolver: zodResolver(registerSchema) })

  const onSubmit = handleSubmit(async (v) => {
    setServerError(null)
    try {
      await signUp({ email: v.email, password: v.password, display_name: v.display_name || undefined })
      navigate(safeNext(params.get('next')), { replace: true })
    } catch (err) {
      if (err instanceof ApiError && err.details && typeof err.details === 'object') {
        const d = err.details as Record<string, string[]>
        if (d.email) setError('email', { message: d.email[0] })
        const pw = d.password ?? d.non_field_errors
        if (pw) setError('password', { message: pw.join(' ') })
        if (!d.email && !pw) setServerError(err.message)
      } else {
        setServerError(err instanceof ApiError ? err.message : 'Registration failed. Please try again.')
      }
    }
  })

  return (
    <div className="mx-auto w-full max-w-md px-4 py-10">
      <p className="eyebrow">Account</p>
      <h1 className="mt-2 text-4xl">Create an account</h1>
      <p className="mt-3 text-neutral-700">An account lets you report barriers, follow what happens to them, and save your settings.</p>
      <form noValidate onSubmit={onSubmit} className="mt-6 grid gap-4">
        <ServerError error={serverError} />
        <FormField label="Name to show (optional)" autoComplete="nickname" {...register('display_name')}
          hint="Moderators see this name, never your email." error={formState.errors.display_name?.message} />
        <FormField label="Email" type="email" autoComplete="email" {...register('email')} error={formState.errors.email?.message} />
        <FormField label="Password" type="password" autoComplete="new-password" {...register('password')}
          hint="At least 10 characters. Avoid common passwords." error={formState.errors.password?.message} />
        <FormField label="Repeat password" type="password" autoComplete="new-password" {...register('confirm')}
          error={formState.errors.confirm?.message} />
        <button type="submit" className="btn-primary w-full" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>
      <p className="mt-4 text-sm text-neutral-600">
        See the <Link to="/privacy" className="underline">privacy notice</Link> for how your data is used.
      </p>
      <p className="mt-4 text-neutral-700">
        Already registered? <Link to={`/login${params.get('next') ? `?next=${encodeURIComponent(params.get('next')!)}` : ''}`}
          className="font-semibold text-brand-700 underline">Sign in</Link>
      </p>
    </div>
  )
}
