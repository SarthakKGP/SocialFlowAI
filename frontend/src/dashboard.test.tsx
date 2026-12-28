import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, leadCsv } from './api'
import type { Lead, Message, OverviewData } from './api'
import { Messages } from './inbox'
import { LeadsPage, LeadTable } from './leads'
import { Overview } from './overview'
import { PublisherPage } from './publisher'
import { KnowledgeHub } from './knowledge'
import { analyticsCsv, analyticsMetrics, CampaignAnalytics, CampaignBuilder } from './growth'

const lead: Lead = { conversation_id: 1, name: 'Synthetic Lead', email: null, phone: null, interest: 'Python', experience: null, requirements: null, status: 'new', updated_at: '2026-01-01T00:00:00Z' }
const metrics: OverviewData = { conversations: 7, leads: 2, inbound: 25, sent_dms: 3, sent_comment_replies: 5,
  inference_requests: 8, drafts: 4, automation_enabled: false, dry_run: true, account_registered: true,
  last_webhook: null, activity: [], recent_leads: [], inbound_series: [] }

function mount(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><MemoryRouter>{node}</MemoryRouter></QueryClientProvider>)
}
const json = (value: object, status = 200) => new Response(JSON.stringify(value), { status })
afterEach(() => vi.unstubAllGlobals())

describe('local operator dashboard', () => {
  it('shows a Knowledge Hub empty state and an editable profile form', async () => {
    vi.stubGlobal('fetch',vi.fn().mockImplementation(async()=>json([])))
    mount(<KnowledgeHub />)
    expect(await screen.findByText('No business profiles')).toBeVisible()
    expect(screen.getByLabelText('Business name')).toBeRequired()
    expect(screen.getByLabelText('FAQs')).toBeVisible()
  })
  it('renders live metric totals from the response and shows an honest chart empty state', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(metrics)))
    mount(<Overview />)
    const outbound = await screen.findByText('Sent outbound')
    expect(outbound.parentElement).toHaveTextContent('8')
    expect(screen.getByText('No recent inbound activity')).toBeVisible()
    expect(screen.getByText('Disabled')).toBeVisible()
  })

  it('renders a loading skeleton before the API resolves', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => { /* request still pending */ })))
    mount(<Overview />)
    expect(screen.getByRole('status', { name: 'Loading overview' })).toBeVisible()
  })

  it('shows an API error with a recovery action', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(json({ detail: 'Database unavailable' }, 503)))
    mount(<Overview />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled()
  })

  it('renders chronological history with inbound, draft and sent states', async () => {
    const messages: Message[] = [
      { event_id: 2, direction: 'outbound', status: 'dry_run', text: 'Draft text', recorded_at: '2026-01-02T00:00:00Z', http_status: null },
      { event_id: 1, direction: 'inbound', status: 'received', text: 'Incoming text', recorded_at: '2026-01-01T00:00:00Z', http_status: null },
      { event_id: 3, direction: 'outbound', status: 'sent', text: 'Sent text', recorded_at: '2026-01-03T00:00:00Z', http_status: 200 },
    ]
    const onReview = vi.fn()
    mount(<Messages items={messages} onReviewDraft={onReview} />)
    const rows = within(screen.getByRole('list', { name: 'Conversation history' })).getAllByRole('listitem')
    expect(rows[0]).toHaveTextContent('Incoming text')
    expect(rows[1]).toHaveTextContent('AI draft')
    expect(rows[2]).toHaveTextContent('sent')
    await userEvent.click(screen.getByRole('button', { name: 'Review draft' }))
    expect(onReview).toHaveBeenCalledWith(2)
  })

  it('renders missing lead fields without filling them with invented values', () => {
    mount(<LeadTable rows={[lead]} select={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Synthetic Lead' })).toBeVisible()
    expect(screen.getAllByText('Not provided')).toHaveLength(4)
  })

  it('sends lead search and filter criteria to the backend and renders empty results', async () => {
    const fetch = vi.fn((href: string) => Promise.resolve(json(href.includes('status=closed') ? [] : [lead])))
    vi.stubGlobal('fetch', fetch)
    mount(<LeadsPage />)
    expect(await screen.findByRole('button', { name: 'Synthetic Lead' })).toBeVisible()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Lead status' }), 'closed')
    await userEvent.type(screen.getByRole('textbox', { name: 'Search leads' }), 'data')
    expect(await screen.findByText('No matching leads')).toBeVisible()
    expect(fetch.mock.calls.some(([url]) => url.includes('q=data&status=closed'))).toBe(true)
  })

  it('escapes formulas, quotes and empty fields in CSV data', () => {
    const csv = leadCsv([{ ...lead, name: '  =1+1', interest: 'A, "B"', email: '@test' }])
    expect(csv).toContain('"\'  =1+1"')
    expect(csv).toContain('"\'@test","","A, ""B"""')
    expect(csv.split('\r\n')).toHaveLength(2)
  })

  it('uses a same-origin session and request marker without a bearer secret', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetch)
    await api('/session/logout', 'POST')
    expect(fetch).toHaveBeenCalledWith('/api/session/logout', expect.objectContaining({
      credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Socialflow-Dashboard': '1' },
    }))
  })

  it('shows real publisher empty states and suppresses the caption editor for Stories', async () => {
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(json([])))
    mount(<PublisherPage />)
    expect(await screen.findByText('No scheduled content')).toBeVisible()
    expect(screen.getByText('No publishing history')).toBeVisible()
    expect(screen.getByRole('button',{name:'Validate and save draft'})).toBeDisabled()
    await userEvent.selectOptions(screen.getByRole('combobox',{name:'Content type'}),'story')
    expect(screen.queryByRole('textbox',{name:'Caption'})).not.toBeInTheDocument()
  })

  it('offers rescheduling only for unapproved and unattempted scheduled jobs', async () => {
    const draft = { kind: 'story', mime: 'image/jpeg', state: 'scheduled', approved_at: null, requests: 0,
      created_at: '2026-01-01T00:00:00Z', scheduled_at: '2026-01-01T01:00:00Z' }
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(json([
      { ...draft, id: 3 }, { ...draft, id: 4, approved_at: draft.created_at }, { ...draft, id: 5, requests: 1 },
    ])))
    mount(<PublisherPage />)
    const eligible = await screen.findByText('Story #3')
    expect(within(eligible.closest('li')!).getByRole('button',{name:'Reschedule'})).toBeEnabled()
    expect(screen.getAllByRole('button',{name:'Reschedule'})).toHaveLength(1)
  })

  it('starts campaign planning in mock mode and shows an empty campaign list', async () => {
    vi.stubGlobal('fetch',vi.fn().mockImplementation(async()=>json([])))
    mount(<CampaignBuilder />)
    expect(await screen.findByText('No campaigns yet')).toBeVisible()
    expect(screen.getByRole('button',{name:'Generate mock campaign'})).toBeVisible()
    expect(screen.getByLabelText('Verified facts')).toBeVisible()
  })

  it('keeps analytics empty until a campaign is selected and exports exact counters', async () => {
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue(json([])))
    mount(<CampaignAnalytics />)
    expect(await screen.findByText('Select a campaign',{selector:'h3'})).toBeVisible()
    expect(screen.getByRole('button',{name:'Export CSV'})).toBeDisabled()
    const counters=Object.fromEntries(Object.keys(analyticsMetrics).map(key=>[key,key==='participants'?2:0])) as Parameters<typeof analyticsCsv>[0]
    expect(analyticsCsv(counters)).toContain('"Trigger participants",2')
    expect(analyticsCsv(counters)).toContain('"Unattributed account events",0')
  })
})
