import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { lazy, Suspense, useState } from 'react'
import { api, query, when } from './api'
import { Badge, Dialog, Empty, Failure, Heading, Loading, Panel } from './ui'
const FunnelChart=lazy(()=>import('./funnel-chart'))

type Format = 'image' | 'reel' | 'story'
type Brief = { business: string; objective: string; audience: string; description: string; facts: string; tone: string; duration: number; formats: Format[] }
type Plan = { name: string; objective: string; ideas: { format: Format; day: number; concept: string; caption: string }[]; hashtags: string[]; keywords: string[]; questions: string[]; public_reply: string; private_reply: string }
type Campaign = { id: number; brief: Brief; plan: Plan; revision: number; state: 'draft' | 'reviewed' | 'active' }
const fields = { business: 'Business or product name', objective: 'Campaign objective', audience: 'Target audience', description: 'Product description', facts: 'Verified facts', tone: 'Desired tone' } as const
const formats: Format[] = ['image', 'reel', 'story']
const blank: Brief = { business: '', objective: '', audience: '', description: '', facts: '', tone: '', duration: 7, formats: [...formats] }
const path = (id: number) => `/growth/campaigns/${id}`
const lines = (input: string) => input.split('\n').map(line => line.trim()).filter(Boolean)

export function CampaignBuilder() {
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const [brief, setBrief] = useState(blank)
  const list = useQuery({ queryKey: ['growth-campaigns'], queryFn: () => api<Campaign[]>('/growth/campaigns') })
  const usage = useQuery({ queryKey: ['growth-inferences'], queryFn: () => api<{id:number; scheduled_at:string; outcome:string; reason:string|null}[]>('/growth/inferences') })
  const selected = list.data?.find(c => c.id === Number(params.get('id')))
  const generate = useMutation({ mutationFn: () => api<{ id: number }>('/growth/campaigns/mock', 'POST', brief),
    onSuccess: data => { setParams({ id: String(data.id) }); void qc.invalidateQueries({ queryKey: ['growth-campaigns'] }) } })
  return <><Heading title="Campaign Builder" detail="Plan content, keyword replies and qualification questions for review." />
    <div className="overview-grid">
      <Panel title="Campaign brief"><form className="stack" onSubmit={e => { e.preventDefault(); generate.mutate() }}>
        {Object.entries(fields).map(([key,label]) => {
          const k = key as keyof typeof fields
          return <label key={key}>{label}{['facts','description','objective'].includes(k) ?
            <textarea maxLength={k === 'facts' ? 1200 : 600} required={k !== 'facts'} value={brief[k]} onChange={e => setBrief({ ...brief,[k]:e.target.value })} /> :
            <input required maxLength={180} value={brief[k]} onChange={e => setBrief({ ...brief,[k]:e.target.value })} />}</label>
        })}
        <label>Duration in days<input type="number" min={1} max={90} required value={brief.duration} onChange={e => setBrief({ ...brief,duration:Number(e.target.value) })} /></label>
        <fieldset><legend>Preferred formats</legend><div className="actions">{formats.map(format => <label key={format} className="format-choice"><input type="checkbox" checked={brief.formats.includes(format)} onChange={e => setBrief({ ...brief,formats:e.target.checked ? [...brief.formats,format] : brief.formats.filter(x=>x!==format) })} />{format}</label>)}</div></fieldset>
        {generate.error && <Failure error={generate.error} />}
        <button className="button primary" disabled={generate.isPending || !brief.formats.length}>{generate.isPending?'Generating…':'Generate mock campaign'}</button>
      </form></Panel>
      <Panel title="Saved campaigns">{list.isPending && <Loading />} {list.error && <Failure error={list.error} retry={list.refetch} />}
        {list.data?.length===0 && <Empty title="No campaigns yet" detail="Generate a mock plan from a brief to start reviewing ideas." />}
        <ul className="activity-list">{list.data?.map(c => <li key={c.id}><span className="small-icon">AI</span><Link to={`/campaigns?id=${c.id}`}>{c.plan.name}</Link><Badge>{c.state}</Badge></li>)}</ul>
      </Panel>
    </div>
    {selected && <CampaignEditor key={`${selected.id}-${selected.revision}-${selected.state}`} campaign={selected} />}
    <Panel title="Campaign inference history" className="mt-5">
      {usage.isPending&&<Loading />}{usage.error&&<Failure error={usage.error} retry={usage.refetch}/>}
      {usage.data?.length===0&&<p className="muted">No Gemini campaign requests recorded.</p>}
      <ul className="activity-list">{usage.data?.map(row=><li key={row.id}><span className="small-icon">AI</span><div><strong>{row.outcome}</strong>{row.reason&&<p>{row.reason.replaceAll('_',' ')}</p>}</div><time>{when(row.scheduled_at)}</time></li>)}</ul>
    </Panel>
  </>
}

function CampaignEditor({ campaign }: { campaign: Campaign }) {
  const qc=useQueryClient()
  const [plan,setPlan]=useState(campaign.plan)
  const [confirm,setConfirm]=useState(false)
  const [notice,setNotice]=useState('')
  const [lists,setLists]=useState({ hashtags:plan.hashtags.join('\n'), keywords:plan.keywords.join('\n'), questions:plan.questions.join('\n') })
  const [event,setEvent]=useState('')
  const [conversation,setConversation]=useState('')
  const dirty=JSON.stringify(plan)!==JSON.stringify(campaign.plan)||Object.entries(lists).some(([key,value])=>value!==campaign.plan[key as keyof typeof lists].join('\n'))
  const submit=useMutation({ mutationFn: (op: string) => {
    if (op==='save') return api(path(campaign.id),'PATCH',{revision:campaign.revision,plan:{...plan,hashtags:lines(lists.hashtags),keywords:lines(lists.keywords),questions:lines(lists.questions)}})
    if (op==='event' || op==='conversation') return api(path(campaign.id)+'/link','POST',op==='event'?{event_id:Number(event)}:{conversation_id:Number(conversation)})
    return api(path(campaign.id)+'/'+op,'POST',{revision:campaign.revision})
  }, onSuccess: (_,op) => {
    setConfirm(false)
    setNotice(({ 'rule-draft':'Disabled rule saved','event':'Event attributed','conversation':'Conversation linked' } as Record<string,string>)[op]||'Campaign updated')
    void qc.invalidateQueries({queryKey:['growth-campaigns']})
    void qc.invalidateQueries({queryKey:['growth-analytics']})
  } })
  return <Panel title="Review campaign" className="mt-5" action={<Badge tone="purple">{campaign.state}</Badge>}>
    <form className="stack" onSubmit={e=>{e.preventDefault();submit.mutate('save')}}>
      <div className="overview-grid">{(['name','objective','public_reply','private_reply'] as const).map(key=><label key={key}>{key.replaceAll('_',' ')}<textarea rows={2} required maxLength={key==='name'?180:600} value={plan[key]} onChange={e=>setPlan({...plan,[key]:e.target.value})} /></label>)}</div>
      <div className="overview-grid">{(['hashtags','keywords','questions'] as const).map(key=><label key={key}>{key} (one per line)<textarea rows={3} value={lists[key]} onChange={e=>setLists({...lists,[key]:e.target.value})} /></label>)}</div>
      <div className="publisher-grid">{plan.ideas.map((idea,index)=><section className="rule-card stack" key={index} aria-label={`${idea.format} idea`}>
        <Badge tone="purple">{idea.format}</Badge><label>Campaign day<input required type="number" min={1} max={campaign.brief.duration} value={idea.day} onChange={e=>setPlan({...plan,ideas:plan.ideas.map((x,i)=>i===index?{...x,day:Number(e.target.value)}:x)})} /></label>
        <label>Concept<textarea required maxLength={600} value={idea.concept} onChange={e=>setPlan({...plan,ideas:plan.ideas.map((x,i)=>i===index?{...x,concept:e.target.value}:x)})} /></label>
        {idea.format!=='story' && <label>Caption<textarea maxLength={1000} value={idea.caption} onChange={e=>setPlan({...plan,ideas:plan.ideas.map((x,i)=>i===index?{...x,caption:e.target.value}:x)})} /></label>}
        {!dirty && campaign.state!=='draft' && <Link className="button secondary" to={`/publisher?campaign=${campaign.id}&revision=${campaign.revision}&idea=${index}`}>Use in publisher</Link>}
      </section>)}</div>
      <div className="actions"><button className="button primary" disabled={!dirty||submit.isPending}>Save edits</button>
        {campaign.state==='draft' && <button type="button" className="button secondary" disabled={dirty||submit.isPending} onClick={()=>submit.mutate('review')}>Mark reviewed</button>}
        {campaign.state==='reviewed' && <button type="button" className="button secondary" disabled={dirty||submit.isPending} onClick={()=>setConfirm(true)}>Activate attribution</button>}
        {campaign.state!=='draft' && <button type="button" className="button secondary" disabled={dirty||submit.isPending} onClick={()=>submit.mutate('rule-draft')}>Create disabled rule</button>}
        <Link className="text-link" to={`/campaign-analytics?id=${campaign.id}`}>View analytics</Link>
      </div>
    </form>
    {campaign.state==='active' && <div className="overview-grid mt-5">
      <form className="stack" onSubmit={e=>{e.preventDefault();submit.mutate('event')}}><label>{__PUBLIC_DEMO__ ? 'Fictional comment event (101–103)' : 'Local event ID'}<input type="number" min={1} required value={event} onChange={e=>setEvent(e.target.value)}/></label><button className="button secondary" disabled={submit.isPending}>Attribute event</button></form>
      <form className="stack" onSubmit={e=>{e.preventDefault();submit.mutate('conversation')}}><label>Local conversation ID<input type="number" min={1} required value={conversation} onChange={e=>setConversation(e.target.value)}/></label><button className="button secondary" disabled={submit.isPending}>Link conversation</button></form>
    </div>}
    {notice&&<p className="mt-4" role="status">{notice}</p>}{submit.error&&<Failure error={submit.error} />}
    {confirm&&<Dialog title="Activate campaign attribution" close={()=>setConfirm(false)}><p>Enable explicit links and campaign context. Existing automation settings stay in effect.</p><div className="dialog-actions"><button className="button secondary" onClick={()=>setConfirm(false)}>Cancel</button><button className="button primary" disabled={submit.isPending} onClick={()=>submit.mutate('activate')}>Confirm activation</button></div></Dialog>}
  </Panel>
}

export const analyticsMetrics = {
  participants:'Trigger participants', trigger_comments:'Attributed trigger comments', public_customers:'Public reply recipients',
  private_customers:'Private DM recipients', responding_customers:'Responding customers', consented_leads:'Consented leads',
  qualified_leads:'Qualified leads', conversation_inferences:'Conversation AI requests', planning_inferences:'Campaign AI requests',
  successful_attempts:'Successful comment attempts', failed_attempts:'Failed comment attempts',
  unresolved_attempts:'Unresolved comment attempts', unattributed_events:'Unattributed account events',
} as const
type Analytics = Record<keyof typeof analyticsMetrics,number>
export function analyticsCsv(records:Analytics) {
  return ['metric,count',...Object.entries(analyticsMetrics).map(([key,label])=>`"${label}",${records[key as keyof Analytics]}`)].join('\r\n')
}
export function CampaignAnalytics() {
  const [params,setParams]=useSearchParams()
  const [start,setStart]=useState('')
  const [end,setEnd]=useState('')
  const id=Number(params.get('id'))
  const list=useQuery({queryKey:['growth-campaigns'],queryFn:()=>api<Campaign[]>('/growth/campaigns')})
  const valid=!start||!end||start<=end
  const result=useQuery({queryKey:['growth-analytics',id,start,end],enabled:Boolean(id)&&valid,queryFn:()=>api<Analytics>('/growth/analytics'+query({
    campaign_id:id,...(start?{start:new Date(start+'T00:00:00').toISOString()}:{}),
    ...(end?{end:new Date(new Date(end+'T00:00:00').setDate(new Date(end+'T00:00:00').getDate()+1)).toISOString()}:{}),
  }))})
  const data=result.data
  const funnel=(['participants','private_customers','responding_customers','consented_leads','qualified_leads'] as const)
  const download=()=> {
    if (!data) return
    const url=URL.createObjectURL(new Blob([analyticsCsv(data)],{type:'text/csv;charset=utf-8'}))
    const a=document.createElement('a');a.href=url;a.download='campaign-analytics.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <><Heading title="Campaign Analytics" detail="Track explicitly attributed activity against a single campaign cohort."><button className="button secondary" disabled={!data} onClick={download}>Export CSV</button></Heading>
    <Panel title="Campaign filters"><div className="filters"><label>Campaign<select value={id||''} onChange={e=>setParams(e.target.value?{id:e.target.value}:{})}><option value="">Select campaign</option>{list.data?.map(c=><option key={c.id} value={c.id}>{c.plan.name}</option>)}</select></label>
      <label>From<input type="date" value={start} onChange={e=>setStart(e.target.value)} /></label><label>Through<input type="date" value={end} onChange={e=>setEnd(e.target.value)} /></label></div>
      {!valid&&<p role="alert">Choose an end date on or after the start date.</p>}{list.isPending&&<Loading />}{list.error&&<Failure error={list.error} retry={list.refetch} />}
    </Panel>
    {id&&valid&&result.isPending?<Loading />:null}{result.error&&<Failure error={result.error} retry={result.refetch} />}
    {!id&&<Empty title="Select a campaign" detail="Choose a campaign to review its attributed events." />}
    {data&&<div className="overview-grid mt-5"><Panel title="Conversion funnel">
      <p className="muted text-sm">Each stage counts unique participants from attributed trigger comments in the selected dates. Rates use all trigger participants as the denominator.</p>
      {data.participants?<><Suspense fallback={<Loading label="Loading chart" />}><FunnelChart points={funnel.map((key,i)=>({stage:['Trigger','Private DM','Response','Lead','Qualified'][i],count:data[key]}))}/></Suspense>
        <dl className="details">{funnel.map(key=><div key={key}><dt>{analyticsMetrics[key]}</dt><dd>{data[key]} · {Math.round(100*data[key]/data.participants)}%</dd></div>)}</dl></>:
        <Empty title="No attributed trigger participants" detail="Link eligible local comment events to this campaign before measuring conversion." />}
    </Panel><Panel title="Event and request counts"><dl className="details">{Object.entries(analyticsMetrics).filter(([key])=>!funnel.some(stage=>stage===key)).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{data[key as keyof Analytics]}</dd></div>)}</dl></Panel></div>}
  </>
}
