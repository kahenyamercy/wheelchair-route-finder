import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { ApiError } from './lib/api'
import { AuthProvider } from './lib/auth'
import { AccountPage } from './pages/AccountPage'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import { BuildingPage } from './pages/BuildingPage'
import { HomePage } from './pages/HomePage'
import { ModerationPage } from './pages/ModerationPage'
import { MostWantedPage } from './pages/MostWantedPage'
import { MyReportsPage } from './pages/MyReportsPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PrivacyPage } from './pages/PrivacyPage'
import { ReportPage } from './pages/ReportPage'
import { SurveyFormPage, SurveyListPage } from './pages/SurveyPage'
import { RoutePage } from './pages/RoutePage'
import { SearchPage } from './pages/SearchPage'

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/search', element: <SearchPage /> },
      { path: '/buildings/:id', element: <BuildingPage /> },
      { path: '/route', element: <RoutePage /> },
      { path: '/most-wanted', element: <MostWantedPage /> },
      { path: '/report', element: <ReportPage /> },
      { path: '/my-reports', element: <MyReportsPage /> },
      { path: '/moderation', element: <ModerationPage /> },
      { path: '/survey', element: <SurveyListPage /> },
      { path: '/survey/:id', element: <SurveyFormPage /> },
      { path: '/account', element: <AccountPage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/privacy', element: <PrivacyPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        // Don't retry client errors (4xx); retry once for network/server errors.
        retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 1,
      },
    },
  })
}

const queryClient = makeQueryClient()
const router = createBrowserRouter(routes)

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>
  )
}
