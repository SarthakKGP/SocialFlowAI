export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function api<T>(path: string, method = 'GET', payload?: object): Promise<T> {
  if (__PUBLIC_DEMO__) return (await import('./demo/api')).demoApi<T>(path, method, payload)
  let response: Response
  try {
    response = await fetch('/api' + path, {
      method, credentials: 'same-origin', cache: 'no-store',
      headers: method === 'GET' ? undefined : { 'Content-Type': 'application/json', 'X-Socialflow-Dashboard': '1' },
      body: method === 'GET' ? undefined : JSON.stringify(payload ?? {}),
    })
  } catch {
    throw new ApiError(0, 'Could not reach the local dashboard. Try again.')
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw new ApiError(response.status, typeof problem?.detail === 'string' ? problem.detail : 'The request failed. Try again.')
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function query(options: Record<string, string | number>) {
  return '?' + new URLSearchParams(Object.entries(options).map(([key, value]) => [key, String(value)])).toString()
}

export type Conversation = { id: number; status: string; last_inbound_at: string; automation_paused: boolean; human_takeover: boolean; lead_id: number | null; lead_name: string | null }
export type Message = { event_id: number; direction: 'inbound' | 'outbound'; text: string | null; recorded_at: string; status: string; http_status: number | null; source?: 'customer' | 'ai' | 'manual'; knowledge_sources?: {ref:number;source:string;page:number|null;selected:boolean}[] }
export type Lead = { conversation_id: number; name: string | null; email: string | null; phone: string | null; interest: string | null; experience: string | null; requirements: string | null; status: string; updated_at: string; score?: number; band?: 'cold' | 'warm' | 'hot'; factors?: Record<string,number> }
export type OverviewData = {
  conversations: number; leads: number; inbound: number; sent_dms: number; sent_comment_replies: number; sent_public_replies?: number; sent_private_replies?: number;
  inference_requests: number; drafts: number; automation_enabled: boolean; dry_run: boolean;
  account_registered: boolean; last_webhook: string | null;
  activity: { event_id: number; kind: string; stamp: string }[];
  recent_leads: Pick<Lead, 'conversation_id' | 'name' | 'interest' | 'status' | 'updated_at'>[];
  inbound_series: { day: string; count: number }[];
}
export type System = {
  backend: string; database: string; username: string | null; provider: string; live_armed: boolean;
  account_registered: boolean; last_webhook: string | null; blocked_until: string | null;
  automation_enabled: boolean; dry_run: boolean; quota_paused: boolean;
  requests_day: number; requests_minute: number; day_budget: number; minute_budget: number;
}
export type Rule = { id: number; name: string; keywords: string[]; media_id: string | null; public_reply: string | null; private_reply: string | null; enabled: boolean }
export type Audit = { id: number; operation: string; rule_name: string | null; changed_at: string }
export type Review = { id: number; inbound_event_id: number; source: 'ai' | 'manual'; body: string; created_at: string; approved_at: string | null; digest: string; delivery_status: string | null }

const time = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
export const when = (date: string | null) => date ? time.format(new Date(date)) : 'No activity recorded'
export const words = (value: string) => value.replaceAll('_', ' ')

export function chronological(messages: Message[]) {
  return [...messages].sort((a, b) => new Date(a.recorded_at).getTime() - new Date(b.recorded_at).getTime()
    || a.event_id - b.event_id || a.direction.localeCompare(b.direction))
}

export function leadCsv(leads: Lead[]) {
  const escape = (value: string | number | null) => {
    const text = String(value ?? '')
    const first = [...text].find(character => character.charCodeAt(0) > 31 && character.trim())
    const safe = (first && '=+@-'.includes(first)) || /^[\t\r\n]/u.test(text) ? "'" + text : text
    return '"' + safe.replaceAll('"', '""') + '"'
  }
  return [
    ['Conversation', 'Name', 'Email', 'Phone', 'Interest', 'Experience', 'Learning goal', 'Status', 'Score', 'Priority'],
    ...leads.map(lead => [lead.conversation_id, lead.name, lead.email, lead.phone, lead.interest, lead.experience, lead.requirements, lead.status,lead.score??null,lead.band??null]),
  ].map(row => row.map(escape).join(',')).join('\r\n')
}
