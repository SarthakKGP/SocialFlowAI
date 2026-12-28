import { useMutation,useQuery,useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api,query,when } from './api'
import { Badge,Dialog,Empty,Failure,Heading,Loading,Pager,Panel } from './ui'

const labels={name:'Business name',description:'Business description',hours:'Operating hours',contact:'Public contact',tone:'Tone',instructions:'Chatbot instructions',faqs:'FAQs'}
type Fields=Record<keyof typeof labels,string>
type Profile=Fields & {id:number;active:boolean}
type Doc={id:number;filename:string;indexed_at:string;chunks:number;embedded:number}
type Preview={filename:string;chunks:{ordinal:number;page:number|null;body:string}[]}
type Answer={answer:string;mode:string;sources:{ref:number;source:string;page:number|null;text:string;match:string}[]}
const keys=Object.keys(labels) as (keyof Fields)[]
const base=(id:number)=>'/knowledge/profiles/'+id

function fileData(file:File):Promise<string>{
  if(!file.size||file.size>2000000) return Promise.reject(new Error('Choose a file up to 2 MB'))
  return new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(String(reader.result).split(',')[1])
    reader.onerror=()=>reject(new Error('Could not read file'))
    reader.readAsDataURL(file)
  })
}

export function KnowledgeHub(){
  const qc=useQueryClient()
  const [id,setId]=useState<number|null>(null)
  const profiles=useQuery({queryKey:['knowledge-profiles'],queryFn:()=>api<Profile[]>('/knowledge/profiles')})
  const profile=profiles.data?.find(p=>p.id===id)
  return <><Heading title="Knowledge Hub" detail="Manage business evidence and try retrieval locally."/>
    <div className="overview-grid"><Panel title="Business profiles" action={<button className="button secondary" onClick={()=>setId(null)}>New profile</button>}>
      {profiles.isPending&&<Loading/>}{profiles.error&&<Failure error={profiles.error} retry={profiles.refetch}/>}
      {profiles.data?.length===0&&<Empty title="No business profiles" detail="Create a profile for the authorized Instagram account."/>}
      <ul className="activity-list">{profiles.data?.map(p=><li key={p.id}><span className="small-icon">KB</span><button className="text-link" aria-pressed={p.id===id} onClick={()=>setId(p.id)}>{p.name}</button><Badge tone={p.active?'green':'neutral'}>{p.active?'Active':'Inactive'}</Badge></li>)}</ul>
    </Panel><ProfileEditor key={profile?.id??'new'} profile={profile} saved={next=>{setId(next);void qc.invalidateQueries({queryKey:['knowledge-profiles']})}}/></div>
    {profile&&<Documents key={profile.id} id={profile.id}/>}
  </>
}

function ProfileEditor({profile,saved}:{profile?:Profile;saved:(id:number)=>void}){
  const [fields,setFields]=useState<Fields>(()=>Object.fromEntries(keys.map(key=>[key,profile?.[key]??''])) as Fields)
  const [confirm,setConfirm]=useState(false)
  const save=useMutation({mutationFn:()=>api<{id:number}>(profile?base(profile.id):'/knowledge/profiles',profile?'PATCH':'POST',fields),onSuccess:data=>saved(data.id)})
  const switchProfile=useMutation({mutationFn:()=>api<{id:number}>(base(profile!.id)+(profile!.active?'/deactivate':'/activate'),'POST'),onSuccess:data=>{setConfirm(false);saved(data.id)}})
  return <Panel title={profile?'Profile details':'New business profile'}>
    <form className="stack" onSubmit={e=>{e.preventDefault();save.mutate()}}>
      {keys.map(key=><label key={key}>{labels[key]}{key==='name'||key==='tone'?
        <input required={key==='name'} maxLength={key==='name'?100:120} value={fields[key]} onChange={e=>setFields({...fields,[key]:e.target.value})}/>:
        <textarea rows={key==='faqs'?4:2} maxLength={key==='faqs'?3000:key==='description'?1000:500} value={fields[key]} onChange={e=>setFields({...fields,[key]:e.target.value})}/>}</label>)}
      {save.error&&<Failure error={save.error}/>}
      <div className="actions"><button className="button primary" disabled={save.isPending}>Save profile</button>{profile&&<button type="button" className="button secondary" onClick={()=>setConfirm(true)}>{profile.active?'Deactivate knowledge':'Activate knowledge'}</button>}</div>
    </form>
    {confirm&&<Dialog title={profile?.active?'Deactivate knowledge':'Activate knowledge'} close={()=>setConfirm(false)}>
      <p>Change the knowledge used for future chatbot replies. Existing dispatch controls stay in effect.</p>
      {switchProfile.error&&<Failure error={switchProfile.error}/>}<div className="dialog-actions"><button className="button secondary" onClick={()=>setConfirm(false)}>Cancel</button><button className="button primary" disabled={switchProfile.isPending} onClick={()=>switchProfile.mutate()}>Confirm</button></div>
    </Dialog>}
  </Panel>
}

function Documents({id}:{id:number}){
  const qc=useQueryClient(), url=base(id)+'/documents'
  const [q,setQ]=useState('')
  const [file,setFile]=useState<File|null>(null)
  const [replace,setReplace]=useState<Doc|null>(null)
  const [remove,setRemove]=useState<Doc|null>(null)
  const [previewId,setPreviewId]=useState<number|null>(null)
  const [offset,setOffset]=useState(0)
  const list=useQuery({queryKey:['knowledge-docs',id,q],queryFn:()=>api<Doc[]>(url+query({q}))})
  const preview=useQuery({queryKey:['knowledge-preview',id,previewId,offset],enabled:previewId!==null,queryFn:()=>api<Preview>(url+'/'+previewId+query({offset}))})
  const refresh=()=>{void qc.invalidateQueries({queryKey:['knowledge-docs',id]});void qc.invalidateQueries({queryKey:['knowledge-preview',id]})}
  const upload=useMutation({mutationFn:async()=>{
    if(!file) throw new Error('Choose a file first')
    return api<{duplicate:boolean}>(replace?url+'/'+replace.id:url,replace?'PATCH':'POST',{filename:file.name,data:await fileData(file)})
  },onSuccess:()=>{setFile(null);setReplace(null);refresh()}})
  const deletion=useMutation({mutationFn:(doc:number)=>api(url+'/'+doc,'DELETE'),onSuccess:()=>{setRemove(null);refresh()}})
  return <div className="overview-grid mt-5">
    <Panel title="Knowledge documents">
      {__PUBLIC_DEMO__ ? <p className="muted">Browse the built-in fictional documents. File uploads are disabled in this demo.</p> : <form className="stack" onSubmit={e=>{e.preventDefault();upload.mutate()}}>
        <label>{replace?'Replacement for '+replace.filename:'Upload PDF, TXT, Markdown or CSV'}<input key={String(replace?.id??0)+String(upload.isSuccess)} type="file" accept=".pdf,.txt,.md,.csv" onChange={e=>setFile(e.target.files?.[0]??null)}/></label>
        <div className="actions"><button className="button primary" disabled={!file||upload.isPending}>{upload.isPending?'Indexing…':replace?'Replace document':'Index document'}</button>{replace&&<button type="button" className="button secondary" onClick={()=>{setReplace(null);setFile(null)}}>Cancel replacement</button>}</div>
        {upload.error&&<Failure error={upload.error}/>}
        {upload.isSuccess&&<p role="status" className="muted">{upload.data.duplicate?'This content is already indexed.':'Document indexed.'}</p>}
      </form>}
      <label className="block mt-4">Search documents<input maxLength={120} value={q} onChange={e=>setQ(e.target.value)}/></label>
      {list.isPending&&<Loading/>}{list.error&&<Failure error={list.error} retry={list.refetch}/>}
      {list.data?.length===0&&<Empty title="No matching documents" detail={__PUBLIC_DEMO__ ? 'Try a different search or choose the sample profile.' : 'Upload a file or adjust the search.'}/>}
      <ul className="activity-list">{list.data?.map(doc=><li key={doc.id}><span className="small-icon">KB</span><div><strong>{doc.filename}</strong><p>{doc.chunks} chunks · {when(doc.indexed_at)}</p><div className="actions mt-2">
        <button className="text-link" onClick={()=>{setOffset(0);setPreviewId(doc.id)}}>Preview</button>{!__PUBLIC_DEMO__ && <><button className="text-link" onClick={()=>{setFile(null);upload.reset();setReplace(doc)}}>Replace</button><button className="text-link" onClick={()=>{deletion.reset();setRemove(doc)}}>Delete</button></>}
      </div></div><Badge tone="green">{doc.embedded?'Vector indexed':'Lexical indexed'}</Badge></li>)}</ul>
    </Panel>
    <Playground id={id}/>
    {previewId!==null&&<Dialog title={preview.data?.filename??'Document preview'} close={()=>setPreviewId(null)}>
      {preview.isPending&&<Loading/>}{preview.error&&<Failure error={preview.error} retry={preview.refetch}/>}
      {preview.data&&<><ol className="stack">{preview.data.chunks.map(chunk=><li key={chunk.ordinal} className="rule-card"><strong>Chunk {chunk.ordinal+1}{chunk.page?' · page '+chunk.page:''}</strong><p className="whitespace-pre-wrap break-words">{chunk.body}</p></li>)}</ol><Pager offset={offset} size={15} count={preview.data.chunks.length} update={setOffset}/></>}
    </Dialog>}
    {remove&&<Dialog title="Delete knowledge document" close={()=>setRemove(null)}><p>Remove {remove.filename} from retrieval? Existing conversation history remains available.</p>{deletion.error&&<Failure error={deletion.error}/>}<div className="dialog-actions"><button className="button secondary" onClick={()=>setRemove(null)}>Cancel</button><button className="button primary" disabled={deletion.isPending} onClick={()=>deletion.mutate(remove.id)}>Delete document</button></div></Dialog>}
  </div>
}

function Playground({id}:{id:number}){
  const [question,setQuestion]=useState('')
  const [previous,setPrevious]=useState('')
  const play=useMutation({mutationFn:()=>api<Answer>(base(id)+'/playground','POST',{question,previous:previous||null}),onSuccess:()=>setPrevious(question.slice(0,300))})
  return <Panel title="Local chatbot playground">
    <p className="muted mb-3">Returns a local evidence excerpt with sources. No Gemini request is made.</p>
    <form className="stack" onSubmit={e=>{e.preventDefault();play.mutate()}}>
      <label>Question<input required maxLength={500} value={question} onChange={e=>setQuestion(e.target.value)}/></label>
      <button className="button primary" disabled={!question.trim()||play.isPending}>{play.isPending?'Retrieving…':'Ask locally'}</button>
      {previous&&<button type="button" className="button secondary" onClick={()=>{setPrevious('');play.reset()}}>Clear playground context</button>}
    </form>
    {play.error&&<Failure error={play.error}/>}
    {play.data&&<section className="mt-4"><Badge tone="purple">{play.data.mode==='hybrid'?'Hybrid retrieval':'Lexical retrieval'}</Badge><p className="my-3" role="status">{play.data.answer}</p>
      <h3>Retrieved evidence</h3>{play.data.sources.length===0&&<p className="muted">No relevant evidence found.</p>}
      <ul className="stack mt-2">{play.data.sources.map(source=><li key={source.ref} className="rule-card"><strong>{source.source}{source.page?' · page '+source.page:''}</strong><p>{source.text}</p><p className="muted">{source.match} match</p></li>)}</ul>
    </section>}
  </Panel>
}
