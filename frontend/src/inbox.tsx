import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'
import { ArrowLeft, Check, Instagram, MessageCircle, Search, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, chronological, query, when, words } from './api'
import type { Conversation, Message, Review } from './api'
import { Badge, Dialog, Empty, Failure, Heading, Loading, Pager, Panel } from './ui'

const size = 25

export function Messages({ items, onReviewDraft }: { items: Message[]; onReviewDraft: (id: number) => void }) {
  return <ol className="messages" aria-label="Conversation history">{chronological(items).filter(message => message.text).map(message => <li key={`${message.event_id}-${message.direction}-${message.source}`} className={message.direction}>
    <div className="message-meta"><strong>{message.direction === 'inbound' ? 'Customer' : message.source === 'manual' ? 'Operator' : message.status === 'sent' ? 'SocialFlow AI' : 'AI draft'}</strong><time>{when(message.recorded_at)}</time></div>
    <div className="bubble">{message.text}</div>
    {Boolean(message.knowledge_sources?.length) && <details className="muted text-sm"><summary>Knowledge sources</summary><ul>{message.knowledge_sources?.map(source=><li key={source.ref}>{source.source}{source.page?' · page '+source.page:''}{source.selected?' · used in reply':''}</li>)}</ul></details>}
    <div className="message-status"><Badge tone={message.status === 'sent' ? 'green' : message.direction === 'inbound' ? 'neutral' : 'purple'}>{words(message.status)}</Badge>
    {message.direction === 'outbound' && ['draft', 'dry_run'].includes(message.status) && <button className="text-link" onClick={() => onReviewDraft(message.event_id)}>Review draft</button>}</div>
  </li>)}</ol>
}

export function InboxPage({ notify }: { notify: (text: string) => void }) {
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const id = Number(params.get('id')) || null
  const list = useQuery({ queryKey: ['conversations', search, offset], refetchInterval: 15000, queryFn: () => api<Conversation[]>('/conversations' + query({ q: search, limit: size, offset })) })
  const selected = useQuery({ queryKey: ['conversation', id], enabled: Boolean(id), queryFn: () => api<Conversation>(`/dashboard/conversations/${id}`) })
  const select = (value: number) => setParams({ id: String(value) })
  const active = selected.data
  const [autoSelect, setAutoSelect] = useState(!id)
  const first = list.data?.[0]?.id
  useEffect(() => {
    if (autoSelect && !id && !search && first) {
      setParams({ id: String(first) }, { replace: true })
      setAutoSelect(false)
    }
  }, [autoSelect,first,id,search,setParams])
  return <><Heading title="Smart Inbox" detail="Review conversations and draft replies for your Instagram account." />
    <div className={'inbox-layout ' + (id ? 'conversation-selected' : '')}>
      <Panel title="Conversations" className="conversation-list" action={<MessageCircle size={17} className="muted" />}>
        <label className="search"><Search size={16} /><input aria-label="Search conversations" placeholder="Search name, email or ID" maxLength={100} value={search} onChange={e => { setSearch(e.target.value); setOffset(0) }} /></label>
        {list.isPending && <Loading />}{list.error && <Failure error={list.error} retry={list.refetch} />}
        {list.data && (list.data.length ? <ul>{list.data.map(row => <li key={row.id}><button className={'conversation-row ' + (id === row.id ? 'selected' : '')} aria-pressed={id === row.id} onClick={() => select(row.id)}><span className="avatar">{(row.lead_name || 'IG').slice(0, 2).toUpperCase()}</span><span><strong>{row.lead_name || `Conversation #${row.id}`}</strong><small>{when(row.last_inbound_at)}</small></span></button></li>)}</ul> : <Empty title="No conversations found" detail="Try another search or wait for an incoming DM." />)}
        {list.data && <Pager offset={offset} size={size} count={list.data.length} update={setOffset} />}
      </Panel>
      {id && <button className="button secondary mobile-back" onClick={() => setParams({})}><ArrowLeft size={16} /> Conversations</button>}
      {id ? <>{selected.isPending && <Loading />}{selected.error && <Failure error={selected.error} retry={selected.refetch} />}{active && <Thread key={active.id} conversation={active} notify={notify} />}</> : <Panel title="Message history"><Empty title="Select a conversation" detail="Choose a customer to view messages and review replies." /></Panel>}
    </div>
  </>
}

function Thread({ conversation, notify }: { conversation: Conversation; notify: (text: string) => void }) {
  const id = conversation.id
  const qc = useQueryClient()
  const [manual, setManual] = useState('')
  const [approve, setApprove] = useState<Review | null>(null)
  const [send, setSend] = useState<Review | null>(null)
  const history = useInfiniteQuery<Message[],Error,InfiniteData<Message[],number>,[string,number],number>({ queryKey: ['history', id], initialPageParam: 0,
    refetchInterval: query => (query.state.data?.pages.length ?? 0) <= 1 ? 15000 : false,
    queryFn: ({ pageParam }) => api<Message[]>(`/conversations/${id}/history` + query({ limit: size, offset: pageParam })),
    getNextPageParam: (page, _pages, offset) => page.length === size ? offset + size : undefined })
  const items = [...new Map(history.data?.pages.flat().map(message => [`${message.direction}-${message.event_id}-${message.source}`, message])).values()]
  const reviews = useQuery({ queryKey: ['reviews', id], queryFn: () => api<Review[]>(`/dashboard/conversations/${id}/reviews`) })
  const refresh = () => qc.invalidateQueries({ queryKey: ['reviews', id] })
  const enabled = useQuery({ queryKey: ['manual-status'], queryFn: () => api<{ enabled: boolean }>('/dashboard/manual-status') })
  const delivery = useMutation({ mutationFn: (review: Review) => api<{ outcome: string }>(`/dashboard/conversations/${id}/reviews/${review.id}/send`, 'POST', { digest: review.digest, confirmed: true }), onSuccess: value => { setSend(null); void refresh(); void qc.invalidateQueries({ queryKey: ['history', id] }); notify(value.outcome === 'unknown' ? 'Delivery is ambiguous. Check Instagram before taking action.' : (__PUBLIC_DEMO__ ? 'DM delivery simulated' : `Delivery ${value.outcome}`)) }, onError: () => { void refresh(); void qc.invalidateQueries({ queryKey: ['history', id] }) } })
  const save = useMutation({ mutationFn: (payload: object) => api(`/dashboard/conversations/${id}/reviews`, 'POST', payload), onSuccess: (_, payload) => { if ('body' in payload) setManual(''); void refresh(); notify('Reply saved for local review') } })
  const approval = useMutation({ mutationFn: (review: number) => api(`/dashboard/conversations/${id}/reviews/${review}/approve`, 'POST'), onSuccess: () => { setApprove(null); void refresh(); notify('Local review approval recorded') } })
  const controls = useMutation({ mutationFn: (payload: object) => api(`/conversations/${id}/controls`, 'PATCH', payload), onSuccess: () => { void qc.invalidateQueries({ queryKey: ['conversation', id] }); void qc.invalidateQueries({ queryKey: ['conversations'] }); notify('Conversation controls updated') } })
  return <Panel title={conversation.lead_name || `Conversation #${id}`} className="thread" action={<Badge tone="purple"><Instagram size={13} /> Instagram</Badge>}>
    <div className="thread-details"><span className="muted">{words(conversation.status)}</span>{conversation.lead_id && <Link className="text-link" to={`/leads?id=${conversation.lead_id}`}>Customer lead</Link>}
      <div className="actions"><button className="button secondary" aria-pressed={conversation.automation_paused} disabled={controls.isPending} onClick={() => controls.mutate({ paused: !conversation.automation_paused })}>{conversation.automation_paused ? 'Resume conversation' : 'Pause conversation'}</button><button className="button secondary" aria-pressed={conversation.human_takeover} disabled={controls.isPending} onClick={() => controls.mutate({ human_takeover: !conversation.human_takeover })}>{conversation.human_takeover ? 'Release takeover' : 'Take over'}</button></div>
    </div>
    {controls.error && <Failure error={controls.error} />}
    {history.isPending && <Loading label="Loading message history" />}{history.error && <Failure error={history.error} retry={history.refetch} />}
    {history.data && (items.some(message => message.text) ? <div className="message-scroll">{history.hasNextPage && <button className="button secondary" disabled={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>Load earlier messages</button>}<Messages items={items} onReviewDraft={ai_event_id => save.mutate({ ai_event_id })} /></div> : <Empty title="No messages" detail="Signed incoming messages and saved replies appear here." />)}
    <form className="composer" onSubmit={event => { event.preventDefault(); if (manual.trim()) save.mutate({ body: manual }) }}><label htmlFor="reply">Compose a local reply</label><textarea id="reply" maxLength={1000} rows={3} placeholder="Write a reply for review…" value={manual} onChange={e => setManual(e.target.value)} /><div className="actions"><span className="muted">Approval here is for internal review.</span><button className="button primary" disabled={!manual.trim() || save.isPending}><Check size={16} /> Save for review</button></div></form>
    {save.error && <Failure error={save.error} />}
    <div className="reviews"><h3><Sparkles size={16} /> Reply reviews</h3>{reviews.isPending && <Loading />}{reviews.error && <Failure error={reviews.error} retry={reviews.refetch} />}{reviews.data?.length === 0 && <p className="muted">No replies saved for review.</p>}
      {reviews.data?.map(review => <article className="review-row" key={review.id}><div><Badge tone="purple">{review.source === 'ai' ? 'AI draft' : 'Manual draft'}</Badge><p>{review.body}</p></div>{review.delivery_status ? <Badge tone={review.delivery_status === 'sent' ? 'green' : 'amber'}>{review.delivery_status === 'unknown' ? 'Ambiguous' : words(review.delivery_status)}</Badge> : review.approved_at ? <div className="actions"><Badge tone="green">Locally approved</Badge>{enabled.data?.enabled && review.source === 'manual' && <button className="button primary" disabled={!conversation.human_takeover || conversation.automation_paused} onClick={() => { delivery.reset(); setSend(review) }}>{__PUBLIC_DEMO__ ? 'Review simulated delivery' : 'Review live send'}</button>}</div> : <button className="button secondary" onClick={() => { approval.reset(); setApprove(review) }}>Approve review</button>}</article>)}
    </div>
    {approve && <Dialog title="Approve local review" close={() => setApprove(null)}><p>{__PUBLIC_DEMO__ ? 'Approve this reply for the browser simulation.' : 'This marks the reply reviewed in the dashboard. Live delivery requires separate approval.'}</p><blockquote>{approve.body}</blockquote>{approval.error && <Failure error={approval.error} />}<div className="dialog-actions"><button className="button secondary" onClick={() => setApprove(null)}>Cancel</button><button className="button primary" disabled={approval.isPending} onClick={() => approval.mutate(approve.id)}>Confirm local approval</button></div></Dialog>}
    {send && <Dialog title={__PUBLIC_DEMO__ ? "Simulate one DM" : "Confirm one live DM"} close={() => setSend(null)}><p>{__PUBLIC_DEMO__ ? 'Add this fictional reply to the simulated conversation.' : `Send this exact reply to the designated Instagram tester in conversation #${id}.`}</p><blockquote>{send.body}</blockquote>{delivery.error && <Failure error={delivery.error} />}<div className="dialog-actions"><button className="button secondary" onClick={() => setSend(null)}>Cancel</button><button className="button primary" disabled={delivery.isPending || delivery.isError} onClick={() => delivery.mutate(send)}>{__PUBLIC_DEMO__ ? 'Simulate delivery' : 'Send once'}</button></div></Dialog>}
  </Panel>
}
