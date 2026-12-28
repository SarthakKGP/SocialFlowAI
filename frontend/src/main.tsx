import { QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, ChevronLeft, CircleHelp, Clapperboard, LayoutDashboard, LogOut, Menu, MessagesSquare, Radio, Settings, Users, Zap } from 'lucide-react'
import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { api, ApiError } from './api'
import { InboxPage } from './inbox'
import { LeadsPage } from './leads'
import { Overview } from './overview'
import { Badge, Failure, Loading } from './ui'
import { PublisherPage } from './publisher'
import { CampaignAnalytics, CampaignBuilder } from './growth'
import { KnowledgeHub } from './knowledge'
import { AutomationPage, SettingsPage, useSystem } from './workspace'
import './styles.css'

const sections = [
  { url: '/', label: 'Overview', icon: LayoutDashboard },
  { url: '/inbox', label: 'Smart Inbox', icon: MessagesSquare },
  { url: '/leads', label: 'Lead Management', icon: Users },
  { url: '/automation', label: 'Automation Studio', icon: Zap },
  { url: '/publisher', label: 'Content Publisher', icon: Clapperboard },
  { url: '/campaigns', label: 'Campaign Builder', icon: Activity },
  { url: '/campaign-analytics', label: 'Campaign Analytics', icon: LayoutDashboard },
  { url: '/knowledge', label: 'Knowledge Hub', icon: CircleHelp },
  { url: '/settings', label: 'Settings', icon: Settings },
]

function Brand() {
  return <div className="brand"><span className="brand-icon"><Activity size={22} strokeWidth={2.5} /></span><span>SocialFlow <b>AI</b></span></div>
}

function SignIn({ ready }: { ready: () => void }) {
  const [password, setPassword] = useState('')
  const login = useMutation({ mutationFn: (value: string) => api('/session', 'POST', { password: value }), gcTime: 0, onSuccess: ready })
  return <main className="login"><div className="panel login-card"><Brand /><h1>Operator sign-in</h1><p className="muted">Enter your local dashboard password.</p>
    <form className="stack" onSubmit={e => { e.preventDefault(); login.mutate(password); setPassword('') }}><label>Dashboard password<input type="password" name="dashboard-password" value={password} autoComplete="off" required maxLength={256} onChange={e => setPassword(e.target.value)} /></label>
      {login.error && <Failure error={login.error} />}<button className="button primary" disabled={login.isPending || !password}>{login.isPending ? 'Signing in…' : 'Sign in'}</button></form>
  </div></main>
}

function Workspace({ resetDemo }: { resetDemo?: () => void }) {
  const qc = useQueryClient()
  const location = useLocation()
  const section = sections.find(item => item.url === location.pathname)
  const [collapsed, setCollapsed] = useState(false)
  const [menu, setMenu] = useState(false)
  const [notice, setNotice] = useState('')
  const system = useSystem()
  const logout = useMutation({ mutationFn: () => api('/session/logout', 'POST'), onSuccess: () => {
    qc.setQueryData(['session'], { authenticated: false })
  } })
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 4000)
    return () => window.clearTimeout(timer)
  }, [notice])
  return <div className={'shell ' + (collapsed ? 'collapsed' : '')}>
    <a className="skip" href="#main-content">Skip to content</a>
    {menu && <button className="mobile-overlay" onClick={() => setMenu(false)} aria-label="Close navigation" />}
    <aside className={'sidebar ' + (menu ? 'mobile-open' : '')} aria-label="Workspace">
      <div className="sidebar-header"><Brand /><button type="button" className="icon-button collapse" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}><ChevronLeft size={17} /></button></div>
      <nav aria-label="Main navigation">{sections.map(({ url, label, icon: Icon }) => <NavLink key={url} end to={url} title={label} aria-label={label} onClick={() => setMenu(false)} className={({ isActive }) => 'nav-link ' + (isActive ? 'current' : '')}><Icon size={19} strokeWidth={1.8} /><span>{label}</span></NavLink>)}</nav>
      <div className="sidebar-bottom"><div className="operator-label"><span className="operator-avatar">O</span><div><strong>Local operator</strong><small>Dashboard session</small></div></div>{!__PUBLIC_DEMO__ && <button className="icon-button" aria-label="Sign out" title="Sign out" onClick={() => logout.mutate()} disabled={logout.isPending}><LogOut size={18} /></button>}</div>
    </aside>
    <div className="workspace"><div className="topbar"><div className="breadcrumb"><button aria-expanded={menu} className="icon-button menu-toggle" aria-label="Toggle navigation" onClick={() => setMenu(!menu)}><Menu size={21} /></button><span>Workspace</span><ChevronLeft size={14} className="crumb-arrow" /><strong>{section?.label ?? 'Overview'}</strong></div><Badge tone={system.isSuccess ? 'green' : 'neutral'}><Radio size={13} /> {system.isSuccess ? (__PUBLIC_DEMO__ ? 'Browser simulation' : 'Local backend online') : system.isPending ? 'Checking connection' : (__PUBLIC_DEMO__ ? 'Demo unavailable' : 'Backend unavailable')}</Badge></div>
      {__PUBLIC_DEMO__ && <div className="demo-banner"><div><strong>Demo Mode</strong><span>Fictional data. Instagram and Gemini activity is simulated.</span></div><button className="button secondary" onClick={resetDemo}>Reset demo data</button></div>}
      <main className="content" id="main-content" tabIndex={-1}>
        {logout.error && <Failure error={logout.error} />}
        <Routes><Route index element={<Overview />} /><Route path="inbox" element={<InboxPage notify={setNotice} />} /><Route path="leads" element={<LeadsPage />} /><Route path="automation" element={<AutomationPage notify={setNotice} />} /><Route path="publisher" element={<PublisherPage />} /><Route path="campaigns" element={<CampaignBuilder />} /><Route path="campaign-analytics" element={<CampaignAnalytics />} /><Route path="knowledge" element={<KnowledgeHub />} /><Route path="settings" element={<SettingsPage logout={() => logout.mutate()} />} /><Route path="*" element={<Navigate to="/" replace />} /></Routes>
      </main>
    </div>
    {notice && <div className="toast" role="status"><CircleHelp size={18} />{notice}</div>}
  </div>
}

function DemoApp() {
  const qc = useQueryClient()
  const [version, setVersion] = useState(0)
  const resetDemo = async () => {
    await api('/demo/reset', 'POST')
    await qc.cancelQueries()
    qc.clear()
    setVersion(value => value + 1)
  }
  return <Workspace key={version} resetDemo={resetDemo} />
}

function App() {
  const qc = useQueryClient()
  const session = useQuery({ queryKey: ['session'], queryFn: async () => {
    try { return await api<{ authenticated: boolean }>('/session') } catch (error) {
      if (error instanceof ApiError && error.status === 401) return { authenticated: false }
      throw error
    }
  }, refetchInterval: 30000 })
  const signedIn = session.data?.authenticated
  useEffect(() => {
    if (signedIn === false) qc.removeQueries({ predicate: item => item.queryKey[0] !== 'session' })
  }, [signedIn, qc])
  if (session.isPending) return <main className="login"><Loading label="Checking operator session" /></main>
  if (session.error) return <main className="login"><Failure error={session.error} retry={session.refetch} /></main>
  return signedIn ? <Workspace /> : <SignIn ready={() => qc.setQueryData(['session'], { authenticated: true })} />
}

const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 10000 } } })
createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={client}><BrowserRouter>{__PUBLIC_DEMO__ ? <DemoApp /> : <App />}</BrowserRouter></QueryClientProvider></StrictMode>)
