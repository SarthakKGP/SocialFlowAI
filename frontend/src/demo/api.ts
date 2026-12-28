import { ApiError } from '../api'
import { iso, makeJob, makePlan, media, seed } from './fixtures'
import type { Brief, Campaign, Kind } from './fixtures'

let state = seed()
const missing = () => { throw new ApiError(404, 'This action is unavailable in the demo.') }
const conflict = (message: string) => { throw new ApiError(409, message) }
const nextId = (rows: { id: number }[]) => Math.max(0, ...rows.map(row => row.id)) + 1
const find = <T extends { id: number }>(rows: T[], id: number) => rows.find(row => row.id === id) ?? missing()
const text = (value: unknown) => typeof value === 'string' ? value : ''
const page = <T>(rows: T[], params: URLSearchParams) => {
  const offset = Number(params.get('offset') ?? 0)
  return rows.slice(offset, offset + Number(params.get('limit') ?? rows.length))
}
const includes = (query: string | null, ...values: (string | null)[]) =>
  !query || values.some(value => value?.toLowerCase().includes(query.toLowerCase()))

function system() {
  return {
    backend: 'Browser simulation', database: 'Fictional records', username: 'harbor_code_demo',
    provider: 'Simulated · no Gemini calls', automation_enabled: false, dry_run: true, live_armed: false,
    account_registered: true, last_webhook: iso(-1), blocked_until: null, quota_paused: false,
    requests_day: 0, requests_minute: 0, day_budget: 0, minute_budget: 0,
  }
}

function overview() {
  const messages = Object.values(state.messages).flat()
  const inbound = messages.filter(item => item.direction === 'inbound')
  return {
    ...system(), conversations: state.conversations.length, leads: state.leads.length,
    inbound: inbound.length, sent_dms: messages.filter(item => item.status === 'simulated_delivery').length,
    sent_comment_replies: 0, inference_requests: 0, drafts: messages.filter(item => item.status === 'draft').length,
    activity: inbound.map(item => ({ event_id: item.event_id, kind: 'message', stamp: item.recorded_at })),
    recent_leads: state.leads,
    inbound_series: Array.from({ length: 7 }, (_, i) => {
      const day = iso((i - 6) * 24).slice(0, 10)
      return { day, count: inbound.filter(item => item.recorded_at.startsWith(day)).length }
    }),
  }
}

function inbox(path: string, method: string, params: URLSearchParams, input: Record<string, unknown>) {
  if (path === '/conversations' && method === 'GET') return page(state.conversations.filter(row => includes(params.get('q'), row.lead_name, String(row.id))), params)
  const match = path.match(/^\/(dashboard\/)?conversations\/(\d+)(?:\/(history|controls|reviews)(?:\/(\d+)\/(approve|send))?)?$/)
  if (!match) return missing()
  const [, , key, action, reviewId, reviewAction] = match
  const id = Number(key), conversation = find(state.conversations, id)
  if (!action && method === 'GET') return conversation
  if (action === 'history' && method === 'GET') return page([...state.messages[id]].reverse(), params)
  if (action === 'controls' && method === 'PATCH') {
    if (typeof input.human_takeover === 'boolean') conversation.human_takeover = input.human_takeover
    if (typeof input.paused === 'boolean') conversation.automation_paused = input.paused
    return conversation
  }
  if (action !== 'reviews') return missing()
  const reviews = state.reviews[id] ??= []
  if (method === 'GET' && !reviewAction) return reviews
  if (method !== 'POST') return missing()
  if (!reviewAction) {
    const draft = state.messages[id].find(row => row.event_id === input.ai_event_id && row.status === 'draft')
    const body = draft?.text ?? text(input.body).trim()
    if (!body) return conflict('Choose a fictional draft or enter a reply.')
    const review = {
      id: nextId(reviews), inbound_event_id: state.messages[id][0].event_id, source: draft ? 'ai' as const : 'manual' as const,
      body, created_at: iso(), approved_at: null, digest: 'demo-review-' + nextId(reviews), delivery_status: null,
    }
    reviews.push(review)
    return review
  }
  const review = find(reviews, Number(reviewId))
  if (reviewAction === 'approve') {
    review.approved_at ??= iso()
    return review
  }
  if (!review.approved_at || review.delivery_status || review.source !== 'manual' ||
      !conversation.human_takeover || conversation.automation_paused || input.confirmed !== true || input.digest !== review.digest) {
    return conflict('Review approval and human takeover are required for the simulation.')
  }
  review.delivery_status = 'simulated_delivery'
  state.messages[id].push({
    event_id: 1000 + review.id, direction: 'outbound', text: review.body, recorded_at: iso(),
    status: 'simulated_delivery', http_status: null, source: 'manual',
  })
  return { outcome: review.delivery_status }
}

function leads(path: string, method: string, params: URLSearchParams, input: Record<string, unknown>) {
  if (path === '/growth/leads' && method === 'GET') {
    const rows = state.leads.filter(row =>
      (!params.has('id') || row.conversation_id === Number(params.get('id'))) &&
      (!params.has('band') || row.band === params.get('band')) &&
      (!params.has('status') || row.status === params.get('status')) &&
      includes(params.get('q'), row.name, row.email, row.interest))
    if (params.get('sort') === 'score') rows.sort((a, b) => (b.score ?? 0) - (a.score ?? 0))
    else rows.sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    return page(rows, params)
  }
  const match = path.match(/^\/growth\/leads\/(\d+)\/status$/)
  if (!match || method !== 'PATCH') return missing()
  const lead = state.leads.find(row => row.conversation_id === Number(match[1])) ?? missing()
  lead.status = text(input.status)
  lead.updated_at = iso()
  return lead
}

function analytics(params: URLSearchParams) {
  const campaign = find(state.campaigns, Number(params.get('campaign_id')))
  const links = state.attributed.get(campaign.id)
  const now = iso()
  const inRange = (!params.has('start') || now >= params.get('start')!) && (!params.has('end') || now < params.get('end')!)
  const seeded = inRange && campaign.id === 1 ? 1 : 0
  const linkedEvents = inRange ? links?.events.size ?? 0 : 0
  return {
    participants: seeded * 12 + linkedEvents, trigger_comments: seeded * 14 + linkedEvents,
    public_customers: seeded * 10, private_customers: seeded * 9, responding_customers: seeded * 6,
    consented_leads: seeded * 4, qualified_leads: seeded * 2, conversation_inferences: seeded * 6,
    planning_inferences: 0, successful_attempts: seeded * 19, failed_attempts: seeded,
    unresolved_attempts: 0, unattributed_events: Math.max(0, seeded * 3 - linkedEvents),
  }
}

function growth(path: string, method: string, params: URLSearchParams, input: Record<string, unknown>) {
  if (path === '/growth/campaigns' && method === 'GET') return state.campaigns
  if (path === '/growth/inferences' && method === 'GET') return []
  if (path === '/growth/analytics' && method === 'GET') return analytics(params)
  if (path === '/growth/campaigns/mock' && method === 'POST') {
    const brief = input as Brief
    const campaign: Campaign = { id: nextId(state.campaigns), brief, plan: makePlan(brief), revision: 1, state: 'draft' }
    state.campaigns.push(campaign)
    return campaign
  }
  const match = path.match(/^\/growth\/campaigns\/(\d+)(?:\/(review|activate|rule-draft|link|content)(?:\/(\d+))?)?$/)
  if (!match) return missing()
  const campaign = find(state.campaigns, Number(match[1]))
  const action = match[2]
  if (action === 'content' && method === 'GET' && campaign.state !== 'draft' && Number(params.get('revision')) === campaign.revision) {
    return campaign.plan.ideas[Number(match[3])] ?? missing()
  }
  if (!action && method === 'PATCH') {
    campaign.plan = input.plan as Campaign['plan']
    campaign.revision++
    campaign.state = 'draft'
    return campaign
  }
  if (method !== 'POST') return missing()
  if (action === 'review') campaign.state = 'reviewed'
  else if (action === 'activate' && campaign.state === 'reviewed') campaign.state = 'active'
  else if (action === 'rule-draft' && campaign.state !== 'draft') {
    const rule = { id: nextId(state.rules), name: campaign.plan.name, keywords: campaign.plan.keywords,
      public_reply: campaign.plan.public_reply, private_reply: campaign.plan.private_reply, media_id: null, enabled: false }
    state.rules.push(rule)
    return rule
  } else if (action === 'link' && campaign.state === 'active') {
    const links = state.attributed.get(campaign.id) ?? { events: new Set<number>(), conversations: new Set<number>() }
    if (input.event_id) {
      const event = Number(input.event_id)
      if (![101, 102, 103].includes(event)) return conflict('Use fictional comment event 101, 102 or 103.')
      links.events.add(event)
    }
    if (input.conversation_id) links.conversations.add(find(state.conversations, Number(input.conversation_id)).id)
    state.attributed.set(campaign.id, links)
  } else return missing()
  return campaign
}

function knowledge(path: string, method: string, params: URLSearchParams, input: Record<string, unknown>) {
  if (path === '/knowledge/profiles') {
    if (method === 'GET') return state.profiles
    if (method === 'POST') {
      const profile = { ...input, id: nextId(state.profiles), active: false } as (typeof state.profiles)[number]
      state.profiles.push(profile)
      return profile
    }
  }
  const match = path.match(/^\/knowledge\/profiles\/(\d+)(?:\/(activate|deactivate|documents|playground)(?:\/(\d+))?)?$/)
  if (!match) return missing()
  const profile = find(state.profiles, Number(match[1]))
  const documents = state.documents.filter(doc => doc.profileId === profile.id)
  if (!match[2] && method === 'PATCH') return Object.assign(profile, input, { id: profile.id, active: profile.active })
  if (method === 'POST' && (match[2] === 'activate' || match[2] === 'deactivate')) {
    if (match[2] === 'activate') state.profiles.forEach(row => { row.active = row.id === profile.id })
    else profile.active = false
    return profile
  }
  if (match[2] === 'documents' && method === 'GET') {
    if (!match[3]) return documents.filter(doc => includes(params.get('q'), doc.filename))
    const doc = find(documents, Number(match[3]))
    return { filename: doc.filename, chunks: [{ ordinal: 0, page: null, body: doc.body }] }
  }
  if (match[2] === 'playground' && method === 'POST') {
    const stopWords = new Set(['with', 'what', 'about', 'from', 'could', 'would', 'have', 'does', 'which'])
    const tokens = new Set(`${text(input.question)} ${text(input.previous)}`.toLowerCase().match(/[a-z]{4,}/g)?.filter(token => !stopWords.has(token)))
    const matched = documents.map(doc => ({
      doc, score: [...tokens].filter(token => doc.body.toLowerCase().includes(token)).length,
    })).filter(row => row.score > 0).sort((a, b) => b.score - a.score)
    return {
      mode: 'lexical', answer: matched[0]?.doc.body ?? 'The fictional documents have no matching evidence for this question.',
      sources: matched.map(({ doc }, index) => ({ ref: index + 1, source: doc.filename, page: null, text: doc.body, match: 'lexical' })),
    }
  }
  return missing()
}

function advancePublishing() {
  for (const job of state.jobs) {
    if (job.state === 'scheduled' && job.approved_at && job.scheduled_at && job.scheduled_at <= iso()) {
      job.state = 'published'
      job.outcome = 'simulated_publication'
    }
  }
}

function publisher(path: string, method: string, input: Record<string, unknown>) {
  advancePublishing()
  if (path === '/publisher/jobs' && method === 'GET') return state.jobs
  if (path === '/publisher/jobs' && method === 'POST') {
    const kind = input.kind as Kind
    if (!Object.hasOwn(media, kind)) return missing()
    const job = makeJob(nextId(state.jobs), kind, kind === 'story' ? '' : text(input.caption))
    state.jobs.push(job)
    return job
  }
  const match = path.match(/^\/publisher\/jobs\/(\d+)\/(cancel|schedule|reschedule|approval|simulate)$/)
  if (!match) return missing()
  const job = find(state.jobs, Number(match[1]))
  const action = match[2]
  const approval = () => ({ id: job.id, scheduled_at: job.scheduled_at, approval_digest: `demo-${job.id}-${job.revision}` })
  if (action === 'approval' && method === 'GET' && job.state === 'scheduled' && !job.approved_at) return approval()
  if (method !== 'POST') return missing()
  if (action === 'cancel' && ['draft', 'scheduled'].includes(job.state)) {
    job.state = 'cancelled'
    return job
  }
  if (action === 'simulate' && job.state === 'scheduled' && !job.approved_at && input.digest === approval().approval_digest) {
    job.approved_at = iso()
    advancePublishing()
    return job
  }
  if (job.state === 'draft' && action === 'schedule' || job.state === 'scheduled' && !job.approved_at && action === 'reschedule') {
    job.scheduled_at = text(input.scheduled_at) || iso()
    job.state = 'scheduled'
    job.revision++
    return approval()
  }
  return conflict('This fictional job is no longer eligible for that action.')
}

function dispatch(path: string, method: string, input: Record<string, unknown>) {
  const [route, search] = path.split('?', 2)
  const params = new URLSearchParams(search)
  if (route === '/demo/reset' && method === 'POST') { state = seed(); return }
  if (route === '/dashboard/system' && method === 'GET') return system()
  if (route === '/dashboard/overview' && method === 'GET') return overview()
  if (route === '/dashboard/manual-status' && method === 'GET') return { enabled: true }
  if (route === '/dashboard/automation' && method === 'GET') return { rules: state.rules, audit: state.audit }
  if (route === '/dashboard/pause' && method === 'POST') {
    state.audit.push({ id: nextId(state.audit), operation: 'demo_pause', rule_name: null, changed_at: iso() })
    return system()
  }
  if (route === '/dashboard/rules' && method === 'POST' || /^\/dashboard\/rules\/\d+$/.test(route) && method === 'PATCH') {
    const target = method === 'PATCH' ? find(state.rules, Number(route.split('/').at(-1))) : null
    const rule = { ...input, id: target?.id ?? nextId(state.rules), enabled: false } as (typeof state.rules)[number]
    if (target) Object.assign(target, rule)
    else state.rules.push(rule)
    state.audit.push({ id: nextId(state.audit), operation: 'saved_disabled_rule', rule_name: rule.name, changed_at: iso() })
    return rule
  }
  if (/^\/(dashboard\/)?conversations\b/.test(route)) return inbox(route, method, params, input)
  if (route.startsWith('/growth/leads')) return leads(route, method, params, input)
  if (route.startsWith('/growth/')) return growth(route, method, params, input)
  if (route.startsWith('/knowledge/')) return knowledge(route, method, params, input)
  if (route.startsWith('/publisher/')) return publisher(route, method, input)
  return missing()
}

export async function demoApi<T>(path: string, method = 'GET', payload?: object): Promise<T> {
  return structuredClone(dispatch(path, method, (payload ?? {}) as Record<string, unknown>)) as T
}
