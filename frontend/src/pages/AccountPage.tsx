import { ClipboardCheck, ClipboardList, Flag, LogOut, ShieldCheck } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { isModerator, useAuth } from '../lib/auth'

export function AccountPage() {
  const { user, ready, logout } = useAuth()
  const navigate = useNavigate()

  if (!ready) return <p role="status" className="mx-auto w-full max-w-2xl px-4 py-10 text-neutral-700">Loading…</p>

  if (!user) {
    return (
      <div className="mx-auto w-full max-w-2xl px-4 py-10">
        <p className="eyebrow">Account</p>
        <h1 className="mt-2 text-4xl">Your account</h1>
        <p className="mt-4 text-lg text-neutral-700">
          You can search buildings and plan routes without an account. Sign in to report barriers and follow what happens to them.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/login" className="btn-primary">Sign in</Link>
          <Link to="/register" className="btn-secondary">Create an account</Link>
        </div>
      </div>
    )
  }

  const links = [
    { to: '/report', label: 'Report a barrier', icon: Flag },
    { to: '/my-reports', label: 'My reports and answers', icon: ClipboardList },
    ...(isModerator(user) ? [{ to: '/moderation', label: 'Moderate reports and answers', icon: ShieldCheck },
      { to: '/survey', label: 'On-site survey', icon: ClipboardCheck }] : []),
  ]

  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-10">
      <p className="eyebrow">Account</p>
      <h1 className="mt-2 text-4xl">{user.display_name || 'Your account'}</h1>
      <p className="mt-2 text-neutral-700">
        {user.email} · {user.role === 'user' ? 'Registered user' : user.role === 'moderator' ? 'Moderator' : 'Administrator'}
      </p>
      <ul className="mt-6 grid gap-3">
        {links.map((l) => (
          <li key={l.to}>
            <Link to={l.to} className="card flex min-h-14 items-center gap-3 p-4 font-medium no-underline hover:bg-brand-50">
              <l.icon className="size-5 text-brand-700" aria-hidden="true" /> {l.label}
            </Link>
          </li>
        ))}
      </ul>
      <button type="button" onClick={async () => { await logout(); navigate('/') }} className="btn-secondary mt-8">
        <LogOut className="size-5" aria-hidden="true" /> Sign out
      </button>
    </div>
  )
}

export function RequireSignIn({ children, reason }: { children: React.ReactNode; reason: string }) {
  const { user, ready } = useAuth()
  const location = useLocation()
  if (!ready) return <p role="status" className="mx-auto w-full max-w-2xl px-4 py-10 text-neutral-700">Loading…</p>
  if (user) return <>{children}</>
  const next = encodeURIComponent(location.pathname + location.search)
  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-10">
      <h1 className="text-3xl">Please sign in</h1>
      <p className="mt-3 text-neutral-700">{reason}</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <Link to={`/login?next=${next}`} className="btn-primary">Sign in</Link>
        <Link to={`/register?next=${next}`} className="btn-secondary">Create an account</Link>
      </div>
    </div>
  )
}

export function RequireModerator({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth()
  if (!ready) return <p role="status" className="px-4 py-10 text-neutral-700">Loading…</p>
  if (!user) return <RequireSignIn reason="Moderation is for moderators and administrators.">{children}</RequireSignIn>
  if (!isModerator(user)) {
    return (
      <div className="mx-auto w-full max-w-2xl px-4 py-10">
        <h1 className="text-3xl">Moderators only</h1>
        <p className="mt-3 text-neutral-700">Your account cannot moderate reports. An administrator can give you access.</p>
      </div>
    )
  }
  return <>{children}</>
}
