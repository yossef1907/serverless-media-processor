import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

/** Charts render only real data passed in. With no data they show an honest empty state — never invented metrics. */
export function UploadTrendChart({ data }: { data: { date: string; uploads: number; completed: number }[] }) {
  if (!data.length) return <EmptyChart text="No upload history yet — upload a file to see trends." />;
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="date" fontSize={12} /><YAxis fontSize={12} allowDecimals={false} />
          <Tooltip />
          <Area type="monotone" dataKey="uploads" stroke="#2563eb" fill="#2563eb" fillOpacity={0.15} name="Uploads" />
          <Area type="monotone" dataKey="completed" stroke="#059669" fill="#059669" fillOpacity={0.15} name="Completed" />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function JobsByStatusChart({ data }: { data: { status: string; count: number }[] }) {
  if (!data.length) return <EmptyChart text="No jobs yet." />;
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="status" fontSize={12} /><YAxis fontSize={12} allowDecimals={false} />
          <Tooltip />
          <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function EmptyChart({ text }: { text: string }) {
  return <div className="flex h-64 items-center justify-center rounded-xl bg-slate-50 p-6 text-center text-sm text-slate-500 dark:bg-slate-800/50 dark:text-slate-400">{text}</div>;
}
