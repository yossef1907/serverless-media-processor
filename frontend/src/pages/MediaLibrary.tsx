import { useCallback, useEffect, useState } from 'react';
import { Download, FileArchive, FileAudio, FileImage, FileText, FileVideo, Presentation } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import { hasActiveJob, useLivePolling } from '../hooks/useLivePolling';
import type { DownloadFile, Job } from '../types';
import EmptyState from '../components/EmptyState';
import { formatBytes, savingsPercent } from '../utils/format';

export default function MediaLibrary() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [filesByJob, setFilesByJob] = useState<Record<string, DownloadFile[]>>({});
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState<string | null>(null);

  const loadLibrary = useCallback(() => {
    api.listJobs('ALL', 100).then(setJobs).catch((e) => setError(e instanceof Error ? e.message : 'Failed to load library.')).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!isApiConfigured) { setLoading(false); return; }
    loadLibrary();
  }, [loadLibrary]);

  // Live library: while any job is still processing, refetch every
  // 3 s so the finished file appears here by itself — no refresh.
  const hasActive = hasActiveJob(jobs.map((j) => j.status));
  useLivePolling(hasActive, loadLibrary);

  // Fetch the presigned download URLs for each completed job, so cards
  // can show the real processed photo and offer per-file local downloads.
  // Keyed on the *set* of completed job ids, not the jobs array: the
  // live poll replaces the array every 3 s, and re-fetching every
  // download URL on each poll would be pure waste.
  const completedIds = jobs.filter((j) => j.status === 'COMPLETED').map((j) => j.jobId).sort().join(',');
  useEffect(() => {
    const completed = jobs.filter((j) => j.status === 'COMPLETED');
    if (completed.length === 0) return;
    let cancelled = false;
    Promise.allSettled(completed.map(async (j) => {
      const { files } = await api.getDownloadUrl(j.jobId);
      return [j.jobId, files] as const;
    })).then((results) => {
      if (cancelled) return;
      const map: Record<string, DownloadFile[]> = {};
      for (const r of results) if (r.status === 'fulfilled') map[r.value[0]] = r.value[1];
      setFilesByJob(map);
    });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [completedIds]);

  async function downloadLocally(jobId: string, file: DownloadFile) {
    setDownloading(`${jobId}:${file.label}`);
    try { await api.downloadLocal(file.url, file.filename); }
    catch (e) { setError(e instanceof Error ? e.message : 'Download failed.'); }
    finally { setDownloading(null); }
  }

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="Set VITE_API_URL to load your processed media. Previews and downloads use short-lived presigned URLs." />;

  const completed = jobs.filter((j) => j.status === 'COMPLETED');

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">Media Library</h1><p className="text-sm text-slate-500">Completed jobs — original vs processed size, with secure downloads.</p>{hasActive && <p className="mt-1 flex items-center gap-1 text-xs text-emerald-600"><span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> A file is still processing — it appears here automatically when it completes.</p>}</div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      {loading ? <p className="text-slate-500">Loading library…</p> : completed.length === 0 ? <EmptyState title="Library is empty" body="Processed files will appear here once a job completes." /> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {completed.map((job) => {
            const saving = job.processedSizeBytes ? savingsPercent(job.originalSizeBytes, job.processedSizeBytes) : 0;
            const files = filesByJob[job.jobId] ?? [];
            const processed = files.filter((f) => f.label !== 'original');
            const previewFile = files.find((f) => f.label === 'thumbnail') ?? processed[0];
            const preview = previewFile?.url;
            // Only real images get an <img> preview: a conversion output
            // such as a .txt/.pdf/.docx would otherwise render as a broken
            // image. Documents, audio and archives get a file icon instead.
            const isImagePreview = !!previewFile && (previewFile.contentType?.startsWith('image/') || /\.(jpe?g|png|webp|gif|avif|bmp)$/i.test(previewFile.filename));
            const mainFile = files.find((f) => f.label === 'large') ?? processed[0] ?? files[0];
            // Video jobs play in the library: the compressed output as
            // the <video> source, the 1 s thumbnail as its poster.
            // Images keep the <img> preview as before.
            const isVideo = job.mediaType === 'video';
            const videoFile = files.find((f) => f.label === 'compressed');
            const poster = files.find((f) => f.label === 'thumbnail')?.url;
            const FileIcon = isVideo ? FileVideo : job.mediaType === 'audio' ? FileAudio : job.mediaType === 'archive' ? FileArchive : job.mediaType === 'presentation' ? Presentation : job.mediaType === 'pdf' || job.mediaType === 'document' || job.mediaType === 'spreadsheet' ? FileText : FileImage;
            return (
              <div key={job.jobId} className="card">
                {isVideo && videoFile ? (
                  <video
                    src={videoFile.url}
                    poster={poster}
                    controls
                    preload="metadata"
                    className="h-40 w-full rounded-xl bg-black object-cover"
                  />
                ) : isImagePreview && preview ? (
                  <img src={preview} alt={job.originalFilename} className="h-40 w-full rounded-xl object-cover" loading="lazy" />
                ) : (
                  <div className="flex h-40 items-center justify-center rounded-xl bg-slate-100 dark:bg-slate-800">
                    <FileIcon className="h-10 w-10 text-brand-500" />
                  </div>
                )}
                <p className="mt-3 truncate font-semibold" title={job.originalFilename}>{job.originalFilename}</p>
                <p className="mt-1 text-xs text-slate-500">Original {formatBytes(job.originalSizeBytes)} → Processed {formatBytes(job.processedSizeBytes)} · {saving}% smaller</p>
                {job.outputs && <p className="mt-1 text-xs text-slate-500">Outputs: {job.outputs.map((o) => o.label).join(', ')}</p>}
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    className="btn-secondary !px-3 !py-1.5 !text-xs"
                    disabled={!mainFile || downloading !== null}
                    onClick={() => mainFile && downloadLocally(job.jobId, mainFile)}
                  >
                    <Download className="h-3.5 w-3.5" /> {downloading ? 'Saving…' : 'Download'}
                  </button>
                  {files.map((f) => (
                    <button
                      key={f.label}
                      className="rounded-full border border-slate-200 px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                      disabled={downloading !== null}
                      title={`Save ${f.filename} (${formatBytes(f.sizeBytes)}) to this device`}
                      onClick={() => downloadLocally(job.jobId, f)}
                    >
                      {f.label}{f.sizeBytes ? ` · ${formatBytes(f.sizeBytes)}` : ''}
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
