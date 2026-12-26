import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Clapperboard, Image, Instagram, Plus, Shield, Timer, Video } from 'lucide-react'
import { useState } from 'react'
import { api, when, words } from './api'
import type { Audit, Rule, System } from './api'
import { Badge, Dialog, Empty, Failure, Heading, Loading, Panel } from './ui'

export function useSystem() {
  return useQuery({ queryKey: ['system'], queryFn: () => api<System>('/dashboard/system'), refetchInterval: 30000 })
}

export function AutomationPage({ notify }: { notify: (text: string) => void }) {
  const qc = useQueryClient()
  const [editor, setEditor] = useState<Rule | 'new' | null>(null)
  const [confirm, setConfirm] = useState(false)
  const controls = useSystem()
  const data = useQuery({ queryKey: ['automation'], queryFn: () => api<{ rules: Rule[]; audit: Audit[] }>('/dashboard/automation') })
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['automation'] }); void qc.invalidateQueries({ queryKey: ['system'] }); void qc.invalidateQueries({ queryKey: ['overview'] }) }
  const pause = useMutation({ mutationFn: () => api('/dashboard/pause', 'POST'), onSuccess: () => { setConfirm(false); refresh(); notify('Automation paused and dry-run enabled') } })
  return <><Heading title="Automation Studio" detail="Manage keyword rules, reply templates and safety controls."><button className="button primary" onClick={() => setEditor('new')}><Plus size={16} /> New rule</button></Heading>
    <Panel title="Global controls" className="mb-5" action={<button className="button secondary" onClick={() => { pause.reset(); setConfirm(true) }}><Shield size={16} /> Pause all automation</button>}>
      {controls.isPending && <Loading />}{controls.error && <Failure error={controls.error} retry={controls.refetch} />}
      {controls.data && <div className="control-summary"><span>Automation <Badge tone={controls.data.automation_enabled ? 'amber' : 'neutral'}>{controls.data.automation_enabled ? 'Enabled' : 'Disabled'}</Badge></span><span>Dry-run <Badge tone={controls.data.dry_run ? 'purple' : 'amber'}>{controls.data.dry_run ? 'On' : 'Off'}</Badge></span><span>Live approval <Badge>{controls.data.live_armed ? 'Active' : 'Disarmed'}</Badge></span></div>}
    </Panel>
    <div className="overview-grid">
      <Panel title="Keyword rules">{data.isPending && <Loading />}{data.error && <Failure error={data.error} retry={data.refetch} />}
        {data.data?.rules.length === 0 && <Empty title="No keyword rules" detail="Create a rule with keywords and at least one reply template." />}
        {data.data?.rules.map(rule => <div className="rule-card" key={rule.id}><div className="panel-title"><h3>{rule.name}</h3><Badge tone={rule.enabled ? 'green' : 'neutral'}>{rule.enabled ? 'Enabled' : 'Disabled'}</Badge></div><div className="actions">{rule.keywords.map(keyword => <Badge key={keyword} tone="purple">{keyword}</Badge>)}</div><dl className="details"><div><dt>Public reply</dt><dd>{rule.public_reply || 'Not set'}</dd></div><div><dt>Private DM</dt><dd>{rule.private_reply || 'Not set'}</dd></div></dl><button className="button secondary" onClick={() => setEditor(rule)}>Edit rule</button></div>)}
      </Panel>
      <Panel title="Control audit">{data.isPending && <Loading />}{data.error && <Failure error={data.error} retry={data.refetch} />}{data.data?.audit.length === 0 && <Empty title="No control changes" detail="Saved rules and automation changes are recorded here." />}
        <ul className="activity-list">{data.data?.audit.map(record => <li key={record.id}><span className="small-icon"><Shield size={16} /></span><div><strong>{words(record.operation)}</strong><p>{record.rule_name || 'Global control'}</p></div><time>{when(record.changed_at)}</time></li>)}</ul>
      </Panel>
    </div>
    {editor && <RuleEditor rule={editor === 'new' ? null : editor} close={() => setEditor(null)} saved={() => { setEditor(null); refresh(); notify('Rule saved as disabled') }} />}
    {confirm && <Dialog title="Pause all automation" close={() => setConfirm(false)}><p>This disables global automation, enables dry-run and closes any active delivery approval.</p>{pause.error && <Failure error={pause.error} />}<div className="dialog-actions"><button className="button secondary" onClick={() => setConfirm(false)}>Cancel</button><button className="button primary" disabled={pause.isPending} onClick={() => pause.mutate()}>Confirm pause</button></div></Dialog>}
  </>
}

function RuleEditor({ rule, close, saved }: { rule: Rule | null; close: () => void; saved: () => void }) {
  const [name, setName] = useState(rule?.name || '')
  const [keywords, setKeywords] = useState(rule?.keywords.join('\n') || '')
  const [media, setMedia] = useState(rule?.media_id || '')
  const [publicReply, setPublicReply] = useState(rule?.public_reply || '')
  const [privateReply, setPrivateReply] = useState(rule?.private_reply || '')
  const save = useMutation({ mutationFn: () => api('/dashboard/rules' + (rule ? `/${rule.id}` : ''), rule ? 'PATCH' : 'POST', {
    name: name.trim(), keywords: keywords.split('\n').map(word => word.trim()).filter(Boolean), media_id: media.trim() || null,
    public_reply: publicReply.trim() || null, private_reply: privateReply.trim() || null,
  }), onSuccess: saved })
  return <Dialog title={rule ? 'Edit keyword rule' : 'New keyword rule'} close={close}><form className="stack" onSubmit={e => { e.preventDefault(); save.mutate() }}>
    <label>Rule name<input value={name} readOnly={Boolean(rule)} required maxLength={100} onChange={e => setName(e.target.value)} /></label>
    <label>Keywords, one per line<textarea required rows={2} value={keywords} onChange={e => setKeywords(e.target.value)} /></label>
    <label>Media ID (optional)<input inputMode="numeric" pattern="[0-9]{1,30}" value={media} onChange={e => setMedia(e.target.value)} /></label>
    <label>Public reply template<textarea rows={2} maxLength={1000} value={publicReply} onChange={e => setPublicReply(e.target.value)} /></label>
    <label>Private DM template<textarea rows={2} maxLength={1000} value={privateReply} onChange={e => setPrivateReply(e.target.value)} /></label>
    <p className="muted">Saving keeps the rule disabled.</p>{save.error && <Failure error={save.error} />}<div className="dialog-actions"><button className="button secondary" type="button" onClick={close}>Cancel</button><button className="button primary" disabled={save.isPending || !(publicReply.trim() || privateReply.trim())}>Save disabled rule</button></div>
  </form></Dialog>
}

export function PublisherPage() {
  return <><Heading title="Content Publisher" detail="Phase 4 foundation. Publishing and scheduling are planned." /><div className="publisher-grid">
    {[[Image, 'Posts'], [Clapperboard, 'Reels'], [Video, 'Stories'], [CalendarDays, 'Scheduling calendar'], [Timer, 'Publishing history']].map(([Icon, title]) => {
      const Component = Icon as typeof Image
      return <Panel key={String(title)} title={String(title)} action={<Component size={19} className="muted" />}><p className="muted">Available when Phase 4 is implemented.</p></Panel>
    })}
  </div></>
}

export function SettingsPage({ logout }: { logout: () => void }) {
  const system = useSystem()
  const data = system.data
  return <><Heading title="Settings" detail="Connection status, provider usage and your local session."><button className="button secondary" onClick={() => void system.refetch()}>Refresh status</button></Heading>
    {system.isPending && <Loading />}{system.error && <Failure error={system.error} retry={system.refetch} />}
    {data && <div className="overview-grid settings-grid">
      <Panel title="System health"><dl className="details"><div><dt>Dashboard backend</dt><dd><Badge tone="green">{data.backend}</Badge></dd></div><div><dt>PostgreSQL</dt><dd><Badge tone="green">{data.database}</Badge></dd></div><div><dt>Provider cooldown</dt><dd>{data.blocked_until && new Date(data.blocked_until).getTime() > Date.now() ? when(data.blocked_until) : 'Inactive'}</dd></div></dl></Panel>
      <Panel title="Instagram integration" action={<Instagram size={18} className="muted" />}><dl className="details"><div><dt>Configured account</dt><dd>{data.username ? `@${data.username}` : 'Username not configured'}</dd></div><div><dt>Local account registration</dt><dd>{data.account_registered ? 'Registered' : 'Unregistered'}</dd></div><div><dt>Last stored signed webhook</dt><dd>{when(data.last_webhook)}</dd></div></dl><p className="muted">Status reflects local records. No live Meta probe is made.</p></Panel>
      <Panel title="Gemini budget"><dl className="details"><div><dt>Provider</dt><dd><Badge>{data.provider}</Badge></dd></div><div><dt>Rolling minute</dt><dd>{data.requests_minute} / {data.minute_budget}</dd></div><div><dt>Rolling 24 hours</dt><dd>{data.requests_day} / {data.day_budget}</dd></div><div><dt>Quota pause</dt><dd>{data.quota_paused ? 'Active' : 'Inactive'}</dd></div></dl></Panel>
      <Panel title="Dispatch safety"><dl className="details"><div><dt>Global automation</dt><dd>{data.automation_enabled ? 'Enabled' : 'Disabled'}</dd></div><div><dt>Dry-run</dt><dd>{data.dry_run ? 'On' : 'Off'}</dd></div><div><dt>Live approval</dt><dd>{data.live_armed ? 'Active' : 'Disarmed'}</dd></div></dl></Panel>
    </div>}
    <Panel title="Operator session" className="mt-5" action={<button className="button secondary" onClick={logout}>Sign out</button>}><p className="muted">This session is local to the dashboard and expires after eight hours.</p></Panel>
  </>
}
