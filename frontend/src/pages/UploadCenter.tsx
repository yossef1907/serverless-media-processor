import { useCallback, useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import { hasActiveJob, useLivePolling } from '../hooks/useLivePolling';
import type { Job, ProcessingSettings } from '../types';
import UploadDropzone, { type QueuedFile } from '../components/UploadDropzone';
import EmptyState from '../components/EmptyState';
import { formatBytes } from '../utils/format';

const VIDEO_RESOLUTIONS = [
  { value: 144, label: '144p' },
  { value: 240, label: '240p' },
  { value: 360, label: '360p' },
  { value: 480, label: '480p' },
  { value: 512, label: '512p' },
  { value: 720, label: '720p · HD' },
  { value: 1080, label: '1080p · Full HD' },
  { value: 2160, label: '2160p · 4K' },
];

export default function UploadCenter() {
  const [files, setFiles] = useState<QueuedFile[]>([]);
  const [settings, setSettings] = useState<ProcessingSettings>({ preset: 'medium', quality: 80, format: 'webp', videoFormat: 'mp4', videoResolution: 720, watermarkText: '' });
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [history, setHistory] = useState<Job[]>([]);
  const [downloading, setDownloading] = useState<string | null>(null);

  // Upload history: the recent jobs, refreshed live while anything
  // uploaded in this session is still processing — so the finished
  // file's Download button appears here by itself, and every
  // finished file is also saved in the Media Library.
  const loadHistory = useCallback(() => {
    api.listJobs('ALL', 50).then(setHistory).catch(() => undefined);
  }, []);

  useEffect(() => { if (isApiConfigured) loadHistory(); }, [loadHistory]);

  const trackedIds = files.map((q) => q.jobId).filter((id): id is string => !!id);
  const trackedJobs = history.filter((j) => trackedIds.includes(j.jobId));
  const hasActive = hasActiveJob(trackedJobs.map((j) => j.status));
  useLivePolling(hasActive, loadHistory);

  async function downloadJob(job: Job) {
    setDownloading(job.jobId); setError('');
    try {
      const { files: dlFiles } = await api.getDownloadUrl(job.jobId);
      const processed = dlFiles.filter((f) => f.label !== 'original');
      const main = dlFiles.find((f) => f.label === 'large')
        ?? dlFiles.find((f) => f.label === 'compressed')
        ?? processed[0] ?? dlFiles[0];
      if (!main) throw new Error('No processed file yet.');
      await api.downloadLocal(main.url, main.filename);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Download failed.');
    } finally {
      setDownloading(null);
    }
  }

  const addFiles = useCallback((incoming: File[]) => {
    setFiles((prev) => [...prev, ...incoming.map((file) => ({ file, progress: 0, status: 'queued' as const }))]);
  }, []);

  async function startUpload() {
    if (!files.length) return;
    setUploading(true); setNotice('');
    const next = [...files];
    for (let i = 0; i < next.length; i++) {
      const item = next[i]; if (!item || item.status === 'done') continue;
      try {
        next[i] = { ...item, status: 'uploading' }; setFiles([...next]);
        const presigned = await api.requestUpload(item.file.name, item.file.type, item.file.size, settings);
        await api.uploadToS3(presigned.uploadUrl, item.file, (pct) => {
          setFiles((cur) => cur.map((q, idx) => (idx === i ? { ...q, progress: pct } : q)));
        });
        next[i] = { ...item, progress: 100, status: 'done', jobId: presigned.jobId }; setFiles([...next]);
      } catch (e) {
        next[i] = { ...item, status: 'error', error: e instanceof Error ? e.message : 'Upload failed.' }; setFiles([...next]);
      }
    }
    setUploading(false);
    setNotice('Uploads finished — processing now. Each file’s Download button appears below when it completes, and everything is also saved in the Media Library.');
    loadHistory();
  }

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="Set VITE_API_URL to your deployed API Gateway URL (see .env.example) before uploading. Files are never sent to a demo endpoint." />;

  // The settings panel adapts to the batch: image options (sizes,
  // format, quality, watermark) only apply to images; videos get
  // their own output format (MP4 / WebM) instead.
  const isVideoFile = (f: File) => f.type.startsWith('video/') || /\.(mp4|mov|webm)$/i.test(f.name);
  const isImageFile = (f: File) => f.type.startsWith('image/') || /\.(jpe?g|png|webp|gif)$/i.test(f.name);
  const hasVideo = files.some((q) => isVideoFile(q.file));
  const hasImage = files.some((q) => isImageFile(q.file));
  const videoOnly = hasVideo && !hasImage;

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">Upload Center</h1><p className="text-sm text-slate-500">Batch upload — each file becomes its own queued processing job.</p></div>
      <UploadDropzone files={files} onFilesAdded={addFiles} onRemove={(i) => setFiles((f) => f.filter((_, idx) => idx !== i))} />
      <div className="card">
        <h2 className="font-semibold">Processing settings</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {!videoOnly && <div><label className="label" htmlFor="preset">Preset size</label>
            <select id="preset" className="input" value={settings.preset} onChange={(e) => setSettings({ ...settings, preset: e.target.value as ProcessingSettings['preset'] })}>
              <option value="thumbnail">Thumbnail · 300×300</option><option value="medium">Medium · 800×800</option><option value="large">Large · 1600×1600</option><option value="custom">Custom</option>
            </select></div>}
          {(!hasVideo || hasImage) && <div><label className="label" htmlFor="format">Output format</label>
            <select id="format" className="input" value={settings.format} onChange={(e) => setSettings({ ...settings, format: e.target.value as ProcessingSettings['format'] })}>
              <option value="webp">WebP</option><option value="jpeg">JPEG</option><option value="png">PNG</option><option value="original">Original</option>
            </select></div>}
          {hasVideo && <div><label className="label" htmlFor="videoFormat">Video format</label>
            <select id="videoFormat" className="input" value={settings.videoFormat ?? 'mp4'} onChange={(e) => setSettings({ ...settings, videoFormat: e.target.value as ProcessingSettings['videoFormat'] })}>
              <option value="mp4">MP4 · H.264</option><option value="webm">WebM · VP9</option>
            </select></div>}
          {hasVideo && <div><label className="label" htmlFor="videoResolution">Video resolution</label>
            <select id="videoResolution" className="input" value={settings.videoResolution ?? 720} onChange={(e) => setSettings({ ...settings, videoResolution: Number(e.target.value) })}>
              {VIDEO_RESOLUTIONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </select></div>}
          {!videoOnly && <div><label className="label" htmlFor="quality">Quality ({settings.quality}%)</label>
            <input id="quality" type="range" min={10} max={100} value={settings.quality ?? 80} onChange={(e) => setSettings({ ...settings, quality: Number(e.target.value) })} className="w-full accent-blue-600" /></div>}
          {!videoOnly && <div><label className="label" htmlFor="watermark">Watermark text</label>
            <input id="watermark" className="input" placeholder="e.g. © My Studio" value={settings.watermarkText ?? ''} onChange={(e) => setSettings({ ...settings, watermarkText: e.target.value })} /></div>}
        </div>
        <p className="mt-3 text-xs text-slate-500">Aspect ratio is preserved unless cropping is requested. Video: compression to your chosen resolution, thumbnail at 1 s, metadata extracted (≤ 50 MB / 60 s) — output as MP4 (H.264) or WebM (VP9). 4K upscales smaller videos and encodes slower — best for short clips.</p>
      </div>
      <button className="btn-primary" disabled={uploading || files.length === 0} onClick={startUpload}>
        {uploading ? 'Uploading…' : `Start processing ${files.length ? `(${files.length} file${files.length > 1 ? 's' : ''})` : ''}`}
      </button>
      {notice && <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">{notice}</p>}
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}
      <div className="card">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Upload history</h2>
          {hasActive && <span className="flex items-center gap-1 text-xs text-emerald-600"><span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> Updating live…</span>}
        </div>
        <p className="mt-1 text-xs text-slate-500">Every finished file is saved in the Media Library too — photos, videos, PDFs, documents, all formats.</p>
        {history.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">Nothing uploaded yet.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {history.slice(0, 10).map((job) => (
              <li key={job.jobId} className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-700">
                <span className="truncate font-medium">{job.originalFilename}</span>
                <span className="text-slate-500">{job.status}</span>
                {job.status === 'COMPLETED' && job.processedSizeBytes !== undefined && (
                  <span className="text-slate-500">{formatBytes(job.originalSizeBytes)} → {formatBytes(job.processedSizeBytes)}</span>
                )}
                {job.status === 'COMPLETED' && (
                  <button className="btn-secondary !px-3 !py-1.5 !text-xs" disabled={downloading !== null} onClick={() => downloadJob(job)}>
                    <Download className="h-3.5 w-3.5" /> {downloading === job.jobId ? 'Saving…' : 'Download'}
                  </button>
                )}
                {job.status === 'FAILED' && job.errorMessage && <span className="text-red-600">{job.errorMessage}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
