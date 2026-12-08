import { useCallback, useState } from 'react';
import { api, isApiConfigured } from '../services/api';
import type { ProcessingSettings } from '../types';
import UploadDropzone, { type QueuedFile } from '../components/UploadDropzone';
import EmptyState from '../components/EmptyState';

export default function UploadCenter() {
  const [files, setFiles] = useState<QueuedFile[]>([]);
  const [settings, setSettings] = useState<ProcessingSettings>({ preset: 'medium', quality: 80, format: 'webp', videoFormat: 'mp4', watermarkText: '' });
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState('');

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
        next[i] = { ...item, progress: 100, status: 'done' }; setFiles([...next]);
      } catch (e) {
        next[i] = { ...item, status: 'error', error: e instanceof Error ? e.message : 'Upload failed.' }; setFiles([...next]);
      }
    }
    setUploading(false);
    setNotice('Uploads finished. Jobs are queued in SQS and processed by Lambda — track them on the Jobs page.');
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
          {!videoOnly && <div><label className="label" htmlFor="quality">Quality ({settings.quality}%)</label>
            <input id="quality" type="range" min={10} max={100} value={settings.quality ?? 80} onChange={(e) => setSettings({ ...settings, quality: Number(e.target.value) })} className="w-full accent-blue-600" /></div>}
          {!videoOnly && <div><label className="label" htmlFor="watermark">Watermark text</label>
            <input id="watermark" className="input" placeholder="e.g. © My Studio" value={settings.watermarkText ?? ''} onChange={(e) => setSettings({ ...settings, watermarkText: e.target.value })} /></div>}
        </div>
        <p className="mt-3 text-xs text-slate-500">Aspect ratio is preserved unless cropping is requested. Video: compression to max 720p, thumbnail at 1 s, metadata extracted (≤ 50 MB / 60 s) — output as MP4 (H.264) or WebM (VP9).</p>
      </div>
      <button className="btn-primary" disabled={uploading || files.length === 0} onClick={startUpload}>
        {uploading ? 'Uploading…' : `Start processing ${files.length ? `(${files.length} file${files.length > 1 ? 's' : ''})` : ''}`}
      </button>
      {notice && <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">{notice}</p>}
    </div>
  );
}
