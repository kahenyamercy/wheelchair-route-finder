import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockFetch, renderRoute } from '../test/utils'

const PROGRESS = [
  { slug: 'juja', name: 'Juja', places: 218, known: 12, checked: 3 },
  { slug: 'nairobi-cbd', name: 'Nairobi CBD', places: 351, known: 10, checked: 0 },
]
const PLACE = { id: 'b9', name: 'Juja Modern Hospital', category: 'hospital', category_label: 'Hospital or clinic',
  reason: 'People need to reach health care', area: 'Juja', location: { lat: -1.1, lng: 37.01 } }

describe('Most wanted places', () => {
  it('lists unknown important places with a way to answer, filtered by area', async () => {
    const urls: string[] = []
    mockFetch((url) => {
      urls.push(url)
      if (url.includes('/buildings/coverage/')) return { body: PROGRESS }
      if (url.includes('/buildings/most-wanted/')) return { body: { count: 41, results: [PLACE] } }
      if (url.endsWith('/auth/refresh/')) return { status: 401, body: {} }
      return undefined
    })
    renderRoute('/most-wanted')
    expect(await screen.findByRole('heading', { name: 'Juja Modern Hospital' })).toBeInTheDocument()
    expect(screen.getByText(/41 important places still unknown, showing the first 1/)).toBeInTheDocument()
    expect(screen.getByText(/People need to reach health care/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /I know this place/ })).toHaveAttribute('href', '/buildings/b9#rate')
    expect(screen.queryByRole('link', { name: /Survey on site/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'Juja' }))
    expect(urls.some((u) => u.includes('most-wanted/?area=juja'))).toBe(true)
  })

  it('celebrates when nothing important is left', async () => {
    mockFetch((url) => url.includes('/coverage/') ? { body: PROGRESS }
      : url.includes('/most-wanted/') ? { body: { count: 0, results: [] } }
      : url.endsWith('/auth/refresh/') ? { status: 401, body: {} } : undefined)
    renderRoute('/most-wanted')
    expect(await screen.findByText(/Every important place here has an answer/)).toBeInTheDocument()
  })
})
