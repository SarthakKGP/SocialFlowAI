import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { CampaignAnalytics, CampaignBuilder } from '../growth'
import { InboxPage } from '../inbox'
import { KnowledgeHub } from '../knowledge'
import { LeadsPage } from '../leads'
import { PublisherPage } from '../publisher'
import { AutomationPage, SettingsPage } from '../workspace'

function mount(node: ReactNode, route = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<MemoryRouter initialEntries={[route]}><QueryClientProvider client={client}>{node}</QueryClientProvider></MemoryRouter>)
}

describe.skipIf(!__PUBLIC_DEMO__)('public demo', () => {
  beforeEach(async () => {
    HTMLDialogElement.prototype.showModal ??= function () { this.open = true }
    await api('/demo/reset', 'POST')
  })

  it('rejects unknown routes and resets fictional state without fetching', async () => {
    const network = vi.spyOn(globalThis, 'fetch')
    try {
      await expect(api('/session', 'POST', { password: 'fictional' })).rejects.toMatchObject({ status: 404 })
      await expect(api('https://example.invalid')).rejects.toMatchObject({ status: 404 })
      await api('/conversations/1/controls', 'PATCH', { human_takeover: true })
      expect(await api('/dashboard/conversations/1')).toMatchObject({ human_takeover: true })
      await api('/demo/reset', 'POST')
      expect(await api('/dashboard/conversations/1')).toMatchObject({ human_takeover: false })
      expect(network).not.toHaveBeenCalled()
    } finally { network.mockRestore() }
  })

  it('reviews a fictional reply and simulates one delivery with takeover', async () => {
    mount(<InboxPage notify={() => {}} />, '/inbox?id=1')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Take over' }))
    await screen.findByRole('button', { name: 'Release takeover' })
    await user.type(screen.getByLabelText('Compose a local reply'), 'Try plotting a line chart.')
    await user.click(screen.getByRole('button', { name: 'Save for review' }))
    await user.click(await screen.findByRole('button', { name: 'Approve review' }))
    await user.click(screen.getByRole('button', { name: 'Confirm local approval' }))
    await user.click(await screen.findByRole('button', { name: 'Review simulated delivery' }))
    await user.click(screen.getByRole('button', { name: 'Simulate delivery' }))
    expect((await screen.findAllByText('simulated delivery')).length).toBeGreaterThan(0)
  })

  it('shows score factors and updates a fictional lead', async () => {
    mount(<LeadsPage />, '/leads?id=1')
    const user = userEvent.setup()
    expect(await screen.findByText(/85\/100/)).toBeVisible()
    await user.selectOptions(screen.getByLabelText('Update lead status'), 'qualified')
    expect(await screen.findByRole('option', { name: 'Qualified', selected: true })).toBeVisible()
  })

  it('generates a campaign locally from the visitor brief', async () => {
    mount(<CampaignBuilder />, '/campaigns')
    const user = userEvent.setup()
    for (const [label, value] of [
      ['Business or product name', 'Blue Kite School'], ['Campaign objective', 'Teach loops'],
      ['Target audience', 'Beginners'], ['Product description', 'An introductory workshop'],
      ['Desired tone', 'Friendly'],
    ]) await user.type(screen.getByLabelText(label), value)
    await user.click(screen.getByRole('button', { name: 'Generate mock campaign' }))
    expect(await screen.findByRole('link', { name: 'Blue Kite School outreach' })).toBeVisible()
    await user.click(await screen.findByRole('button', { name: 'Mark reviewed' }))
    expect(await screen.findByRole('button', { name: 'Create disabled rule' })).toBeVisible()
  })

  it('shows the fictional analytics funnel and date filtering', async () => {
    mount(<CampaignAnalytics />, '/campaign-analytics')
    const user = userEvent.setup()
    await screen.findByRole('option', { name: 'Harbor Code School outreach' })
    await user.selectOptions(screen.getByLabelText('Campaign'), '1')
    expect(await screen.findByText('Trigger participants')).toBeVisible()
    expect(await api('/growth/analytics?campaign_id=1&end=2000-01-01')).toMatchObject({ participants: 0 })
  })

  it('retrieves relevant sample evidence and reports missing matches', async () => {
    mount(<KnowledgeHub />, '/knowledge')
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Harbor Code School' }))
    const question = await screen.findByLabelText('Question')
    await user.type(question, 'weather dataset')
    await user.click(screen.getByRole('button', { name: 'Ask locally' }))
    expect(await screen.findByText('Lexical retrieval')).toBeVisible()
    expect(within(screen.getByRole('status')).getByText(/load a small weather dataset/i)).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Clear playground context' }))
    await user.clear(question)
    await user.type(question, 'astronomy')
    await user.click(screen.getByRole('button', { name: 'Ask locally' }))
    expect(await screen.findByText('No relevant evidence found.')).toBeVisible()
    expect(screen.queryByLabelText(/upload pdf/i)).not.toBeInTheDocument()
  })

  it('approves a bundled image simulation and records fictional publication', async () => {
    mount(<PublisherPage />, '/publisher')
    const user = userEvent.setup()
    await user.click((await screen.findAllByRole('button', { name: 'Review schedule' }))[0])
    expect(screen.getByRole('img', { name: 'Saved media' })).toHaveAttribute('src', expect.not.stringContaining('/api/'))
    await user.click(screen.getByRole('button', { name: 'Simulate publish now' }))
    await user.click(await screen.findByRole('button', { name: 'Approve simulation' }))
    expect(await screen.findByText('Simulated publication')).toBeVisible()
  })

  it('does not advance scheduled publishing early and rejects a stale fingerprint', async () => {
    vi.useFakeTimers()
    try {
      const due = new Date(Date.now() + 60_000).toISOString()
      const first = await api<{ approval_digest: string }>('/publisher/jobs/1/schedule', 'POST', { scheduled_at: due })
      const next = await api<{ approval_digest: string }>('/publisher/jobs/1/reschedule', 'POST', { scheduled_at: due })
      await expect(api('/publisher/jobs/1/simulate', 'POST', { digest: first.approval_digest })).rejects.toMatchObject({ status: 409 })
      await api('/publisher/jobs/1/simulate', 'POST', { digest: next.approval_digest })
      expect(await api('/publisher/jobs')).toEqual(expect.arrayContaining([expect.objectContaining({ id: 1, state: 'scheduled' })]))
      vi.setSystemTime(new Date(due))
      expect(await api('/publisher/jobs')).toEqual(expect.arrayContaining([expect.objectContaining({ id: 1, state: 'published', requests: 0, http_status: null })]))
      await expect(api('/publisher/jobs/1/simulate', 'POST', { digest: next.approval_digest })).rejects.toMatchObject({ status: 409 })
    } finally { vi.useRealTimers() }
  })

  it('records a mock pause and presents settings without operator login', async () => {
    const user = userEvent.setup()
    const automation = mount(<AutomationPage notify={() => {}} />)
    await user.click(screen.getByRole('button', { name: 'Pause all automation' }))
    await user.click(screen.getByRole('button', { name: 'Confirm pause' }))
    expect(await screen.findByText('demo pause')).toBeVisible()
    automation.unmount()
    mount(<SettingsPage logout={() => {}} />)
    expect(await screen.findByText('Simulated · no Gemini calls')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()
  })
})
