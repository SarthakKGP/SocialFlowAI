import { useMutation, useQuery } from '@tanstack/react-query'
import { Download, ExternalLink, Search } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, leadCsv, query, when } from './api'
import type { Lead } from './api'
import { Badge, Dialog, Empty, Failure, Heading, Loading, Pager, Panel } from './ui'

const size = 25
const blank = (value: string | null) => value || <span className="muted">Not provided</span>

export function LeadTable({ rows, select }: { rows: Lead[]; select: (id: number) => void }) {
  return <div className="table-scroll"><table><thead><tr>{['Name', 'Email', 'Phone', 'Interest', 'Experience', 'Learning goal', 'Consent', 'Status'].map(field => <th key={field} scope="col">{field}</th>)}</tr></thead>
    <tbody>{rows.map(lead => <tr key={lead.conversation_id}><td><button className="text-link" onClick={() => select(lead.conversation_id)}>{lead.name || `Lead #${lead.conversation_id}`}</button></td><td>{blank(lead.email)}</td><td>{blank(lead.phone)}</td><td>{blank(lead.interest)}</td><td>{blank(lead.experience)}</td><td>{blank(lead.requirements)}</td><td><Badge tone="green">Recorded</Badge></td><td><Badge tone="purple">{lead.status}</Badge></td></tr>)}</tbody>
  </table></div>
}

export function LeadsPage() {
  const [params, setParams] = useSearchParams()
  const id = Number(params.get('id')) || null
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const fetchPage = (limit: number, offset: number) => api<Lead[]>('/leads' + query({ q: search, ...(status ? { status } : {}), limit, offset }))
  const list = useQuery({ queryKey: ['leads', search, status, offset], queryFn: () => fetchPage(size, offset) })
  const detail = useQuery({ queryKey: ['lead', id], enabled: Boolean(id), queryFn: () => api<Lead>(`/leads/${id}`) })
  const download = useMutation({ mutationFn: async () => {
    const rows = new Map<number, Lead>()
    for (let page = 0; ; page += 100) {
      const chunk = await fetchPage(100, page)
      chunk.forEach(lead => rows.set(lead.conversation_id, lead))
      if (chunk.length < 100) break
    }
    const url = URL.createObjectURL(new Blob([leadCsv([...rows.values()])], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'socialflow-leads.csv'
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } })
  return <><Heading title="Lead Management" detail="Browse customer details shared with consent."><button className="button secondary" disabled={!list.data?.length || download.isPending} onClick={() => download.mutate()}><Download size={16} /> {download.isPending ? 'Exporting…' : 'Export filtered CSV'}</button></Heading>
    {download.error && <Failure error={download.error} />}
    <Panel title="Leads" className="lead-panel">
      <div className="filters"><label className="search"><Search size={16} /><input aria-label="Search leads" placeholder="Search leads" value={search} maxLength={100} onChange={e => { setSearch(e.target.value); setOffset(0) }} /></label><label><span className="sr-only">Lead status</span><select value={status} onChange={e => { setStatus(e.target.value); setOffset(0) }}><option value="">All statuses</option><option value="new">New</option><option value="qualified">Qualified</option><option value="closed">Closed</option></select></label></div>
      {list.isPending && <Loading label="Loading leads" />}{list.error && <Failure error={list.error} retry={list.refetch} />}
      {list.data && (list.data.length ? <LeadTable rows={list.data} select={value => setParams({ id: String(value) })} /> : <Empty title="No matching leads" detail="Try another filter or wait for a customer to share details after consenting." />)}
      {list.data && <Pager offset={offset} size={size} count={list.data.length} update={setOffset} />}
    </Panel>
    {id && <Dialog title="Lead details" close={() => setParams({})}>{detail.isPending && <Loading />}{detail.error && <Failure error={detail.error} retry={detail.refetch} />}{detail.data && <>
      <div className="lead-heading"><h3>{detail.data.name || `Lead #${id}`}</h3><Badge tone="green">Consent recorded</Badge></div>
      <dl className="details">{Object.entries({ Email: detail.data.email, Phone: detail.data.phone, Interest: detail.data.interest, Experience: detail.data.experience, 'Learning goal': detail.data.requirements, Status: detail.data.status, Updated: when(detail.data.updated_at) }).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{blank(value)}</dd></div>)}</dl>
      <Link className="button primary" to={`/inbox?id=${id}`}>Open conversation <ExternalLink size={16} /></Link>
    </>}</Dialog>}
  </>
}
