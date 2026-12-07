export default function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="card text-center">
      <p className="font-semibold">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-slate-500 dark:text-slate-400">{body}</p>
    </div>
  );
}
