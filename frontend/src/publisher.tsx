import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Image, UploadCloud } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, when, words } from './api'
import { Badge, Dialog, Empty, Failure, Heading, Loading, Panel } from './ui'

type Kind = 'image' | 'reel' | 'story'
type Job = { id: number; source?: string; kind: Kind; mime: string; caption: string; media_sha256: string; state: string; scheduled_at: string | null; approved_at: string | null; requests: number; created_at: string; outcome: string | null; http_status: number | null; meta_code: number | null }
type Approval = { id: number; scheduled_at: string; approval_digest: string }
const labels = { image: 'Image post', reel: 'Reel', story: 'Story' }

function encoded(file: File): Promise<string> {
  return new Promise((resolve,reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = () => reject(new Error('The selected file could not be read'))
    reader.readAsDataURL(file)
  })
}

export function PublisherPage() {
  const [params] = useSearchParams()
  const campaign=Number(params.get('campaign'))
  const revision=Number(params.get('revision'))
  const idea=Number(params.get('idea'))
  const prefill=useQuery({queryKey:['publisher-prefill',campaign,revision,idea],enabled:Boolean(campaign&&revision&&params.has('idea')),
    queryFn:()=>api<{format:Kind;caption:string}>(`/growth/campaigns/${campaign}/content/${idea}?revision=${revision}`)})
  const [kind,setKind] = useState<Kind>('image')
  const [caption,setCaption] = useState('')
  const [file,setFile] = useState<File | null>(null)
  const [preview,setPreview] = useState('')
  const [selected,setSelected] = useState<Job | null>(null)
  const [approval,setApproval] = useState<Approval | null>(null)
  const [cancel,setCancel] = useState<Job | null>(null)
  const qc = useQueryClient()
  const jobs = useQuery({queryKey:['publish-jobs'],queryFn:()=>api<Job[]>('/publisher/jobs'),refetchInterval:15000})
  const refresh = () => qc.invalidateQueries({queryKey:['publish-jobs']})
  useEffect(() => {
    if (!file) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  },[file])
  const upload = useMutation({mutationFn:async()=>{
    if (__PUBLIC_DEMO__) return api<{id:number}>('/publisher/jobs','POST',{kind,caption})
    if (!file || file.size > 32000000) throw new Error('Choose a file up to 32 MB')
    return api<{id:number}>('/publisher/jobs','POST',{kind,caption:kind === 'story' ? '' : caption,media:await encoded(file)})
  },onSuccess:()=>{ setFile(null);setCaption('');void refresh() }})
  const cancellation = useMutation({mutationFn:(id:number)=>api(`/publisher/jobs/${id}/cancel`,'POST'),onSuccess:()=>{setCancel(null);void refresh()}})
  const lookup = useMutation({mutationFn:(id:number)=>api<Approval>(`/publisher/jobs/${id}/approval`),onSuccess:setApproval})
  const simulate = useMutation({mutationFn:(value:Approval)=>api(`/publisher/jobs/${value.id}/simulate`,'POST',{digest:value.approval_digest}),onSuccess:()=>{setApproval(null);void refresh()}})
  const pending = jobs.data?.filter(job=>['draft','scheduled','processing'].includes(job.state))
  const past = jobs.data?.filter(job=>!['draft','scheduled','processing'].includes(job.state))

  function listing(rows:Job[], history:boolean) {
    return rows.length ? <ul className="activity-list">{rows.map(job=><li key={job.id}><span className="small-icon"><Image size={17} /></span><div><strong>{labels[job.kind]} #{job.id}</strong><p>{job.scheduled_at ? when(job.scheduled_at) : when(job.created_at)}{job.outcome && ` · ${words(job.outcome)}`}{job.http_status && ` · HTTP ${job.http_status}`}{job.meta_code && ` · Meta code ${job.meta_code}`}</p><div className="actions mt-2">
      {job.state==='draft' && <button className="text-link" onClick={()=>setSelected(job)}>Review schedule</button>}
      {job.state==='scheduled' && !job.approved_at && job.requests===0 && <button className="text-link" onClick={()=>setSelected(job)}>Reschedule</button>}
      {job.state==='scheduled' && !job.approved_at && <button className="text-link" onClick={()=>{simulate.reset();lookup.mutate(job.id)}}>View approval details</button>}
      {!history && <button className="text-link" onClick={()=>{cancellation.reset();setCancel(job)}}>Cancel job</button>}
    </div></div><Badge tone={job.state==='published'?'green':job.state==='ambiguous'?'amber':'purple'}>{job.state==='scheduled'&&!job.approved_at?'Awaiting approval':__PUBLIC_DEMO__&&job.state==='published'?'Simulated publication':words(job.state)}</Badge></li>)}</ul> : <Empty title={history?'No publishing history':'No scheduled content'} detail={history?'Completed, failed and cancelled jobs appear here.':'Upload a media file to prepare a post, Reel or Story.'} />
  }
  return <><Heading title="Content Publisher" detail="Prepare Instagram media and schedule it for separate approval." /><div className="overview-grid">
    <Panel title="Create publishing draft" action={<UploadCloud size={18} className="muted" />}>
      {prefill.error&&<Failure error={prefill.error}/>}
      {prefill.data&&<button className="button secondary mb-3" onClick={()=>{setKind(prefill.data.format);setCaption(prefill.data.caption);setFile(null)}}>Use reviewed campaign suggestion</button>}
      <form className="stack" onSubmit={event=>{event.preventDefault();upload.mutate()}}>
        <label>Content type<select value={kind} onChange={e=>{setKind(e.target.value as Kind);setFile(null);upload.reset()}}>{Object.entries(labels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
        {__PUBLIC_DEMO__ ? <p className="muted">Uses bundled fictional course media. No files are uploaded.</p> : <label>Media file<input key={`${kind}-${upload.isSuccess}`} type="file" accept={kind==='image'?'image/jpeg':kind==='reel'?'video/mp4,video/quicktime':'image/jpeg,video/mp4,video/quicktime'} onChange={e=>setFile(e.target.files?.[0]??null)} /></label>}
        {preview&&file&&(file.type.startsWith('video/')?<video className="max-h-64 w-full rounded-lg" controls src={preview} aria-label="Video preview" />:<img className="max-h-64 w-full rounded-lg object-contain" src={preview} alt="Selected media preview" />)}
        {kind!=='story'&&<label>Caption<textarea rows={3} maxLength={2200} value={caption} onChange={e=>setCaption(e.target.value)} /></label>}
        {upload.error&&<Failure error={upload.error} />}{upload.isSuccess&&<p role="status" className="muted">{__PUBLIC_DEMO__ ? 'Fictional draft saved.' : 'Draft validated and saved.'}</p>}
        <button className="button primary" disabled={(!__PUBLIC_DEMO__&&!file)||upload.isPending}><UploadCloud size={16} /> {upload.isPending?'Validating media…':__PUBLIC_DEMO__?'Create fictional draft':'Validate and save draft'}</button>
      </form>
    </Panel>
    <div className="stack"><Panel title="Scheduled content" action={<CalendarDays size={18} className="muted" />}>{jobs.isPending&&<Loading />}{jobs.error&&<Failure error={jobs.error} retry={jobs.refetch} />}{lookup.error&&<Failure error={lookup.error} />}{pending&&listing(pending,false)}</Panel>
      <Panel title="Publishing history">{jobs.isPending&&<Loading />}{jobs.error&&<Failure error={jobs.error} retry={jobs.refetch} />}{past&&listing(past,true)}</Panel></div>
  </div>
  {selected&&<ScheduleDialog job={selected} close={()=>setSelected(null)} saved={value=>{setSelected(null);simulate.reset();setApproval(value);void refresh()}} />}
  {approval&&<Dialog title={__PUBLIC_DEMO__ ? "Approve publishing simulation" : "Publishing approval required"} close={()=>setApproval(null)}><p>Job #{approval.id} is queued for {when(approval.scheduled_at)}. {__PUBLIC_DEMO__ ? 'The job updates in this tab when due. Media stays in the demo.' : 'External publishing requires owner approval and the publisher worker.'}</p><dl className="details"><div><dt>Exact approval fingerprint</dt><dd>{approval.approval_digest}</dd></div></dl>{__PUBLIC_DEMO__ && <>{simulate.error&&<Failure error={simulate.error}/>}<div className="dialog-actions"><button className="button primary" disabled={simulate.isPending} onClick={()=>simulate.mutate(approval)}>Approve simulation</button></div></>}</Dialog>}
  {cancel&&<Dialog title="Cancel publishing job" close={()=>setCancel(null)}><p>Cancel job #{cancel.id}? A request already in progress must finish first.</p>{cancellation.error&&<Failure error={cancellation.error}/>}<div className="dialog-actions"><button className="button secondary" onClick={()=>setCancel(null)}>Keep job</button><button className="button primary" disabled={cancellation.isPending} onClick={()=>cancellation.mutate(cancel.id)}>Confirm cancellation</button></div></Dialog>}
  </>
}

function ScheduleDialog({job,close,saved}:{job:Job;close:()=>void;saved:(value:Approval)=>void}) {
  const [time,setTime] = useState('')
  const rescheduling = job.state==='scheduled'
  const schedule = useMutation({mutationFn:(immediate:boolean)=>api<Approval>(`/publisher/jobs/${job.id}/${rescheduling?'reschedule':'schedule'}`,'POST',{scheduled_at:immediate ? null : new Date(time).toISOString()}),onSuccess:saved})
  const source = __PUBLIC_DEMO__ ? job.source : `/api/publisher/jobs/${job.id}/media`
  return <Dialog title={`${rescheduling?'Reschedule':'Review'} ${labels[job.kind]} #${job.id}`} close={close}>
    {job.mime==='image/jpeg'?<img src={source} alt="Saved media" className="max-h-64 w-full object-contain" />:<video src={source} controls aria-label="Saved video" className="max-h-64 w-full" />}
    {job.caption&&<p className="my-3 whitespace-pre-wrap">{job.caption}</p>}
    <form className="stack" onSubmit={event=>{event.preventDefault();if(time)schedule.mutate(false)}}><label>Scheduled time (local)<input type="datetime-local" value={time} onChange={event=>setTime(event.target.value)} /></label>
      {schedule.error&&<Failure error={schedule.error} />}<div className="dialog-actions">{!rescheduling&&<button type="button" className="button secondary" disabled={schedule.isPending} onClick={()=>schedule.mutate(true)}>{__PUBLIC_DEMO__ ? 'Simulate publish now' : 'Request publish now'}</button>}<button className="button primary" disabled={!time||schedule.isPending}>{rescheduling?'Save new time':__PUBLIC_DEMO__?'Schedule simulation':'Request schedule'}</button></div>
    </form>
  </Dialog>
}
