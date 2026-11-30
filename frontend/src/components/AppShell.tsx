import { Compass, Flag, Route, ShieldCheck, UserRound } from 'lucide-react'
import type { ComponentType } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { isModerator, useAuth } from '../lib/auth'
import { Brand } from './Brand'

interface NavItem {
  to: string
  label: string
  icon: ComponentType<{ className?: string; 'aria-hidden'?: boolean }>
}

export const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Explore', icon: Compass },
  { to: '/route', label: 'Route', icon: Route },
  { to: '/report', label: 'Report', icon: Flag },
  { to: '/account', label: 'Account', icon: UserRound },
]

export function AppShell() {
  const { user } = useAuth()
  const desktopItems = isModerator(user) ? [...NAV_ITEMS.slice(0, 3), { to: '/moderation', label: 'Moderate', icon: ShieldCheck }, NAV_ITEMS[3]] : NAV_ITEMS
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only-focusable fixed left-3 top-3 z-[2000] rounded-lg bg-white px-4 py-3 shadow-[var(--shadow-float)]">
        Skip to main content
      </a>

      <header className="sticky top-0 z-[1000] border-b border-neutral-200 bg-white/95">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between px-4 lg:px-6">
          <Brand />
          <nav aria-label="Main" className="hidden md:block">
            <ul className="flex items-center gap-1">
              {desktopItems.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.to === '/'}
                    className={({ isActive }) =>
                      `inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-[15px] font-medium transition-colors duration-200 ${
                        isActive ? 'bg-brand-50 text-brand-800' : 'text-neutral-700 hover:bg-neutral-100'
                      }`
                    }
                  >
                    <item.icon className="size-[18px]" aria-hidden />
                    {item.to === '/account' && user ? (user.display_name || 'Account') : item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>

      <main id="main" tabIndex={-1} className="flex flex-1 flex-col pb-20 md:pb-0">
        <Outlet />
      </main>

      {/* Mobile tab bar: large targets, label always visible. */}
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-[1000] border-t border-neutral-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden">
        <ul className="grid grid-cols-4">
          {NAV_ITEMS.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  `flex min-h-16 flex-col items-center justify-center gap-1 text-xs font-semibold ${
                    isActive ? 'text-brand-700' : 'text-neutral-600'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <span className={`flex h-8 w-14 items-center justify-center rounded-full ${isActive ? 'bg-brand-100' : ''}`}>
                      <item.icon className="size-5" aria-hidden />
                    </span>
                    {item.label}
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )
}
