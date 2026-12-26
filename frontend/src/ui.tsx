import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { AlertCircle, Inbox, X } from 'lucide-react'

export function Heading({ title, detail, children }: { title: string; detail: string; children?: ReactNode }) {
  return <header className="page-heading"><div><h1>{title}</h1><p>{detail}</p></div>{children && <div className="actions">{children}</div>}</header>
}

export function Panel({ title, children, action, className = '' }: { title: string; children: ReactNode; action?: ReactNode; className?: string }) {
  return <section className={'panel ' + className}><header className="panel-title"><h2>{title}</h2>{action}</header>{children}</section>
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return <div className="skeleton-stack" role="status" aria-label={label}>{[0, 1, 2].map(key => <span className="skeleton" key={key} />)}</div>
}

export function Empty({ title, detail }: { title: string; detail: string }) {
  return <div className="empty"><span className="empty-icon"><Inbox size={20} /></span><h3>{title}</h3><p>{detail}</p></div>
}

export function Failure({ error, retry }: { error: Error; retry?: () => void }) {
  return <div className="failure" role="alert"><AlertCircle size={18} /><span>{error.message}</span>{retry && <button className="button secondary" onClick={retry}>Try again</button>}</div>
}

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'green' | 'purple' | 'amber' }) {
  return <span className={'badge ' + tone}>{children}</span>
}

export function Pager({ offset, size, count, update }: { offset: number; size: number; count: number; update: (value: number) => void }) {
  if (!offset && count < size) return null
  return <div className="pager"><button className="button secondary" disabled={!offset} onClick={() => update(Math.max(0, offset - size))}>Previous</button><span>Page {Math.floor(offset / size) + 1}</span><button className="button secondary" disabled={count < size} onClick={() => update(offset + size)}>Next</button></div>
}

export function Dialog({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return <dialog ref={dialog} aria-label={title} onCancel={event => { event.preventDefault(); close() }}>
    <header className="panel-title"><h2>{title}</h2><button className="icon-button" aria-label="Close dialog" onClick={close}><X size={19} /></button></header>
    {children}
  </dialog>
}
