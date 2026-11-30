import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, RouterProvider, type RouteObject } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { ApiError } from './lib/api'
import { BuildingPage } from './pages/BuildingPage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PlannedPage } from './pages/PlannedPage'
import { SearchPage } from './pages/SearchPage'

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/search', element: <SearchPage /> },
      { path: '/buildings/:id', element: <BuildingPage /> },
      {
        path: '/route',
        element: (
          <PlannedPage
            title="Plan a wheelchair route"
            phase={4}
            summary="Routes will come from OpenRouteService's wheelchair profile, through our server, avoiding barriers that moderators have approved."
            features={[
              'Origin and destination by search, map tap or your location',
              'Your incline, kerb, width and surface limits applied',
              'Distance, time, turn instructions and hazards along the way',
              'A clear message when no suitable route exists — no silent switch to walking directions',
            ]}
          />
        ),
      },
      {
        path: '/report',
        element: (
          <PlannedPage
            title="Report a barrier"
            phase={5}
            summary="A four-step form to report a broken ramp, missing kerb cut, blocked pavement and more — with a photo, and offline saving."
            features={[
              'Pick the spot on the map or use your location',
              'Choose a category and add a photo',
              'Saved on your phone if you are offline, sent when you reconnect',
              'Track moderator decisions under your account',
            ]}
          />
        ),
      },
      {
        path: '/account',
        element: (
          <PlannedPage
            title="Your account"
            phase={6}
            summary="Sign in to save places, keep your mobility preferences and follow your reports. Sign-in already works on the server; the screens come next."
            features={['Sign in and register', 'Mobility preferences and presets', 'Saved places', 'My reports']}
          />
        ),
      },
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
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}
