import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { OverviewData } from './api'

export default function InboundChart({ series }: { series: OverviewData['inbound_series'] }) {
  return <div className="chart" role="img" aria-label={'Inbound messages by UTC day: ' + series.map(day => `${day.day}: ${day.count}`).join(', ')}>
    <ResponsiveContainer width="100%" height="100%"><AreaChart data={series} margin={{ top: 12, left: 0, right: 18, bottom: 0 }}>
      <CartesianGrid vertical={false} stroke="#27283e" strokeDasharray="4 5" />
      <XAxis dataKey="day" tickFormatter={(s: string) => s.slice(5)} stroke="#a1a3b8" axisLine={false} tickLine={false} />
      <YAxis width={29} allowDecimals={false} stroke="#a1a3b8" axisLine={false} tickLine={false} />
      <Tooltip contentStyle={{ background: '#202035', border: '1px solid #35364e', borderRadius: 8 }} />
      <Area type="linear" dataKey="count" name="Inbound messages" stroke="#a78bfa" fill="#a78bfa" fillOpacity={0.14} strokeWidth={2} dot={{ r: 4, fill: '#a78bfa' }} isAnimationActive={false} />
    </AreaChart></ResponsiveContainer>
  </div>
}
