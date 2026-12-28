import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export default function FunnelChart({ points }: { points: { stage: string; count: number }[] }) {
  return <div className="chart"><ResponsiveContainer width="100%" height="100%">
    <BarChart data={points}><XAxis dataKey="stage"/><YAxis allowDecimals={false}/><Tooltip/><Bar dataKey="count" fill="#a78bfa"/></BarChart>
  </ResponsiveContainer></div>
}
