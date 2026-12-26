import { useQuery } from '@tanstack/react-query'
import { ArrowDownLeft, ArrowRight, ArrowUpRight, FileText, Instagram, MessageCircle, Sparkles, Users } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Link } from 'react-router-dom'
import { api, when } from './api'
import type { OverviewData } from './api'
import { Badge, Empty, Failure, Heading, Loading, Panel } from './ui'

const InboundChart = lazy(() => import('./chart'))

export function Overview() {
  const data = useQuery({ queryKey: ['overview'], queryFn: () => api<OverviewData>('/dashboard/overview') })
  const value = data.data
  return <><Heading title="Overview" detail="Instagram conversations, leads and automation at a glance." />
    {data.isPending && <Loading label="Loading overview" />}
    {data.error && <Failure error={data.error} retry={data.refetch} />}
    {value && <>
      <div className="metrics">
        {[
          { label: 'Conversations', number: value.conversations, icon: MessageCircle, color: 'violet' },
          { label: 'Captured leads', number: value.leads, icon: Users, color: 'teal' },
          { label: 'Inbound messages', number: value.inbound, icon: ArrowDownLeft, color: 'sky' },
          { label: 'Sent outbound', number: value.sent_dms + value.sent_comment_replies, icon: ArrowUpRight, color: 'mint' },
          { label: 'AI requests', number: value.inference_requests, icon: Sparkles, color: 'violet' },
          { label: 'Pending AI drafts', number: value.drafts, icon: FileText, color: 'amber' },
        ].map(({ label, number, icon: Icon, color }) => <div className="metric" key={label}><span className={'metric-icon ' + color}><Icon size={18} /></span><span className="metric-label">{label}</span><strong>{number.toLocaleString()}</strong></div>)}
      </div>
      <div className="overview-grid">
        <Panel title="Inbound activity" action={<span className="muted text-sm">Last 7 days · UTC</span>}>
          {value.inbound_series.length ? <Suspense fallback={<Loading label="Loading chart" />}><InboundChart series={value.inbound_series} /></Suspense> : <Empty title="No recent inbound activity" detail="This chart updates when signed Instagram DMs are stored." />}
        </Panel>
        <Panel title="Workspace status">
          <div className="status-list"><div><div><strong>Global automation</strong><p>Outbound controls</p></div><Badge tone={value.automation_enabled ? 'amber' : 'neutral'}>{value.automation_enabled ? 'Enabled' : 'Disabled'}</Badge></div>
            <div><div><strong>Dry-run mode</strong><p>Reply simulation</p></div><Badge tone={value.dry_run ? 'purple' : 'amber'}>{value.dry_run ? 'On' : 'Off'}</Badge></div>
            <div><div><strong>Instagram account</strong><p>{value.last_webhook ? `Last event ${when(value.last_webhook)}` : 'No webhook activity recorded'}</p></div><Badge tone={value.account_registered ? 'green' : 'neutral'}>{value.account_registered ? 'Registered' : 'Unregistered'}</Badge></div></div>
          <div className="status-list"><div><span>Public replies</span><strong>{value.sent_public_replies ?? '—'}</strong></div><div><span>Private DMs</span><strong>{value.sent_private_replies === undefined ? '—' : value.sent_private_replies + value.sent_dms}</strong></div></div>
          <Link className="text-link" to="/settings">System settings <ArrowRight size={15} /></Link>
        </Panel>
        <Panel title="Recent activity" action={<Instagram size={17} className="muted" />}>
          {value.activity.length ? <ul className="activity-list">{value.activity.map(item => <li key={item.event_id}><span className="small-icon"><ArrowDownLeft size={16} /></span><div><strong>{item.kind === 'message' ? 'Instagram DM received' : 'Instagram comment received'}</strong><p>Event #{item.event_id}</p></div><time>{when(item.stamp)}</time></li>)}</ul> : <Empty title="No activity yet" detail="Incoming events will appear here after they are persisted." />}
        </Panel>
        <Panel title="Recent leads" action={<Link className="text-link" to="/leads">View all <ArrowRight size={15} /></Link>}>
          {value.recent_leads.length ? <ul className="activity-list">{value.recent_leads.map(lead => <li key={lead.conversation_id}><span className="small-icon"><Users size={16} /></span><div><Link to={`/leads?id=${lead.conversation_id}`}>{lead.name || `Lead #${lead.conversation_id}`}</Link><p>{lead.interest || 'Interest not provided'}</p></div><Badge tone="purple">{lead.status}</Badge></li>)}</ul> : <Empty title="No leads yet" detail="Leads appear after the customer provides consent and details." />}
        </Panel>
      </div>
    </>}
  </>
}
