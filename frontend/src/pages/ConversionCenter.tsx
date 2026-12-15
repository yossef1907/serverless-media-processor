import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowRight, CheckCircle2, Download, FileArchive, FileAudio, FileImage, FileText, FileVideo, Layers, RefreshCw, XCircle } from 'lucide-react';
import { api, isApiConfigured } from '../services/api';
import { hasActiveJob, useLivePolling } from '../hooks/useLivePolling';
import type { ConversionCatalog, ConversionEntry, Job } from '../types';
import EmptyState from '../components/EmptyState';
import { formatBytes, sizeChangeLabel } from '../utils/format';

const KIND_OF_EXT: Record<string, string> = {
  jpg: 'image', jpeg: 'image', png: 'image', webp: 'image', gif: 'image',
  avif: 'image', bmp: 'image', tiff: 'image', ico: 'image', heic: 'image',
  svg: 'image', psd: 'image', raw: 'image',
  mp4: 'video', mov: 'video', webm: 'video', avi: 'video', mkv: 'video',
  wmv: 'video', flv: 'video', mpeg: 'video', '3gp': 'video', m4v: 'video',
  ts: 'video', vob: 'video',
  mp3: 'audio', wav: 'audio', aac: 'audio', flac: 'audio', m4a: 'audio',
  ogg: 'audio', wma: 'audio', aiff: 'audio', opus: 'audio', amr: 'audio',
  pdf: 'pdf',
  docx: 'document', doc: 'document', txt: 'document', html: 'document',
  rtf: 'document', odt: 'document', epub: 'document',
  xlsx: 'spreadsheet', xls: 'spreadsheet', csv: 'spreadsheet',
  ods: 'spreadsheet', json: 'spreadsheet', xml: 'spreadsheet',
  zip: 'archive', '7z': 'archive', tar: 'archive', gz: 'archive',
};

const CATEGORY_ICONS: Record<string, typeof FileText> = {
  documents: FileText, images: FileImage, image_to_doc: FileImage,
  pdf: FileText, spreadsheets: FileText, presentations: Layers,
  video: FileVideo, video_edit: FileVideo, audio: FileAudio,
  archives: FileArchive, ai: RefreshCw,
};

const RESOLUTIONS = new Set(['144p', '240p', '360p', '480p', '720p', '1080p', '1440p', '2160p', '4320p']);

function extOf(name: string) {
  return name.split('.').pop()?.toLowerCase() ?? '';
}

export default function ConversionCenter() {
  const [catalog, setCatalog] = useState<ConversionCatalog | null>(null);
  const [error, setError] = useState('');
  const [category, setCategory] = useState('images');
  const [files, setFiles] = useState<File[]>([]);
  const [target, setTarget] = useState('');
  const [params, setParams] = useState<Record<string, string>>({});
  const [progress, setProgress] = useState<Record<string, number>>({});
  const [results, setResults] = useState<Record<string, { ok: boolean; message: string; jobId?: string }>>({});
  const [uploading, setUploading] = useState(false);
  const [history, setHistory] = useState<Job[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [zipping, setZipping] = useState(false);

  // Live history: while any conversion is still running, refetch
  // every 3 s so the row flips to COMPLETED by itself — the customer
  // never has to refresh the page to see a job finish.
  const loadHistory = useCallback(() => {
    api.listJobs('ALL', 50).then(setHistory).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!isApiConfigured) return;
    api.getConversions().then(setCatalog).catch((e) => setError(e instanceof Error ? e.message : 'Failed to load conversions.'));
    loadHistory();
  }, [loadHistory]);

  const firstExt = files[0] ? extOf(files[0].name) : '';
  const firstKind = KIND_OF_EXT[firstExt] ?? '';

  // Targets available for the picked file in the active category.
  const targets = useMemo(() => {
    if (!catalog || !firstExt) return [];
    const seen = new Map<string, ConversionEntry>();
    for (const c of catalog.conversions) {
      if (c.category !== category) continue;
      if (c.source !== firstExt && c.source !== firstKind && c.source !== 'file') continue;
      if (!seen.has(c.target)) seen.set(c.target, c);
    }
    return [...seen.values()];
  }, [catalog, category, firstExt, firstKind]);

  const supportedTargets = targets.filter((t) => t.status === 'supported');
  // A category with zero supported conversions anywhere in the
  // catalog (AI-Powered: GPU models/rembg/Tesseract; Presentations:
  // LibreOffice) can never offer a target — say so plainly instead
  // of leaving an empty dropdown that looks broken.
  const categoryBlocked = useMemo(() => {
    if (!catalog) return null;
    const inCategory = catalog.conversions.filter((c) => c.category === category);
    if (inCategory.length === 0) return null;
    if (inCategory.some((c) => c.status === 'supported')) return null;
    return [...new Set(inCategory.map((c) => c.note))];
  }, [catalog, category]);
  const chosen = targets.find((t) => t.target === target);
  const showUpscaleNote = !!chosen && (RESOLUTIONS.has(chosen.target) || chosen.target === 'upscale' || chosen.target === 'ai-upscale');

  const catalogCounts = useMemo(() => {
    const all = catalog?.conversions ?? [];
    return {
      total: all.length,
      supported: all.filter((c) => c.status === 'supported').length,
      needsEngine: all.filter((c) => c.status === 'needs_engine').length,
      planned: all.filter((c) => c.status === 'planned').length,
    };
  }, [catalog]);
  const conversionJobs = history.filter((j) => j.processingOptions?.conversion);
  const hasActive = hasActiveJob(conversionJobs.map((j) => j.status));
  useLivePolling(hasActive, loadHistory);

  async function convertAll() {
    if (!chosen || files.length === 0) return;
    setUploading(true);
    setError('');
    for (const file of files) {
      const key = file.name;
      try {
        const conv = { category, target: chosen.target, params: cleanParams() };
        const presigned = await api.requestConversionUpload(file.name, file.type || 'application/octet-stream', file.size, conv);
        await api.uploadToS3(presigned.uploadUrl, file, (pct) => setProgress((p) => ({ ...p, [key]: pct })));
        setResults((r) => ({ ...r, [key]: { ok: true, jobId: presigned.jobId, message: `Uploaded — converting to ${chosen.target}…` } }));
      } catch (e) {
        setResults((r) => ({ ...r, [key]: { ok: false, message: e instanceof Error ? e.message : 'Upload failed.' } }));
      }
    }
    setUploading(false);
    loadHistory();
  }

  function cleanParams(): Record<string, string | number> {
    const out: Record<string, string | number> = {};
    for (const [k, v] of Object.entries(params)) {
      if (v === '' || v === undefined) continue;
      const n = Number(v);
      out[k] = Number.isNaN(n) || k === 'text' || k === 'password' || k === 'header' || k === 'footer' ? v : n;
    }
    return out;
  }

  async function downloadZip() {
    const ids = [...selected].filter((id) => conversionJobs.find((j) => j.jobId === id && j.status === 'COMPLETED'));
    if (ids.length === 0) return;
    setZipping(true);
    try {
      const zip = await api.downloadZip(ids);
      await api.downloadLocal(zip.url, zip.filename);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'ZIP download failed.');
    } finally {
      setZipping(false);
    }
  }

  if (!isApiConfigured) return <EmptyState title="Backend not connected" body="The Conversion Center lists conversions from GET /conversions. Set VITE_API_URL." />;

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div>
        <h1 className="text-2xl font-bold">Conversion Center</h1>
        <p className="text-sm text-slate-500">Convert files between formats — pick a file, pick a target, and the pipeline does the rest. Only conversions the backend can actually run are offered; the rest are labelled with the engine they need.</p>
        {catalog && (
          <p className="mt-2 text-sm font-medium">
            {catalogCounts.total} conversions in the catalog · {catalogCounts.supported} supported now · {catalogCounts.needsEngine} need an extra engine · {catalogCounts.planned} planned
          </p>
        )}
      </div>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">{error}</p>}

      <div className="card space-y-4">
        <div>
          <label className="text-sm font-medium">1 · Files (batch supported — same conversion for all)</label>
          <input
            type="file" multiple className="mt-2 block w-full text-sm"
            onChange={(e) => { setFiles([...(e.target.files ?? [])]); setResults({}); setProgress({}); setTarget(''); }}
          />
          <p className="mt-1 text-xs text-slate-500">Max {catalog?.limits.max_file_mb ?? 50} MB per file · videos max {catalog?.limits.max_video_seconds ?? 60} s · images max {catalog?.limits.max_image_mb ?? 10} MB.</p>
        </div>

        <div>
          <label className="text-sm font-medium">2 · Category</label>
          <div className="mt-2 flex flex-wrap gap-2">
            {(catalog?.categories ?? []).map((c) => {
              const Icon = CATEGORY_ICONS[c.id] ?? FileText;
              return (
                <button key={c.id} onClick={() => { setCategory(c.id); setTarget(''); }}
                  className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs ${category === c.id ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-200 dark:border-slate-700'}`}>
                  <Icon className="h-3.5 w-3.5" /> {c.label}
                </button>
              );
            })}
          </div>
          <p className="mt-1 text-xs text-slate-500">{catalog?.categories.find((c) => c.id === category)?.description}</p>
        </div>

        <div>
          <label className="text-sm font-medium">3 · Convert to {firstExt ? `— from .${firstExt}` : '(pick a file first)'}</label>
          <select
            className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
            value={target} disabled={!firstExt || supportedTargets.length === 0}
            onChange={(e) => setTarget(e.target.value)}
          >
            <option value="">{!firstExt ? 'Choose a file first to see targets' : supportedTargets.length === 0 ? 'No conversions for this file in this category' : 'Choose a target…'}</option>
            {supportedTargets.map((t) => <option key={t.target} value={t.target}>{t.target.toUpperCase()}</option>)}
          </select>
          {categoryBlocked && (
            <p className="mt-2 text-xs text-slate-500">Nothing in this category can run in Lambda yet — {categoryBlocked.slice(0, 2).join(' ')} The catalog lists these honestly instead of offering a conversion that would fail. Try Images, PDF, Video, Audio, Archives or Documents.</p>
          )}
          {targets.filter((t) => t.status !== 'supported').length > 0 && (
            <p className="mt-2 text-xs text-slate-500">
              Not available yet in this category: {targets.filter((t) => t.status !== 'supported').map((t) => `${t.target.toUpperCase()} (${t.note})`).join(' · ')}
            </p>
          )}
          {chosen?.note && <p className="mt-2 text-xs text-slate-500">{chosen.note}</p>}
          {showUpscaleNote && catalog && (
            <p className="mt-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-950 dark:text-amber-200">{catalog.limits.upscaling_note}</p>
          )}
        </div>

        {chosen && (
          <div className="grid gap-3 sm:grid-cols-2">
            {['rotate', 'watermark', 'add-text', 'add-watermark', 'signature'].includes(chosen.target) && (
              <label className="text-sm">Text
                <input className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" value={params.text ?? ''} onChange={(e) => setParams((p) => ({ ...p, text: e.target.value }))} placeholder="Watermark / label text" />
              </label>
            )}
            {chosen.target === 'rotate' && (
              <label className="text-sm">Degrees
                <select className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" value={params.degrees ?? '90'} onChange={(e) => setParams((p) => ({ ...p, degrees: e.target.value }))}>
                  <option value="90">90°</option><option value="180">180°</option><option value="270">270°</option>
                </select>
              </label>
            )}
            {['protect', 'unlock'].includes(chosen.target) && (
              <label className="text-sm">Password
                <input type="password" className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" value={params.password ?? ''} onChange={(e) => setParams((p) => ({ ...p, password: e.target.value }))} />
              </label>
            )}
            {['trim', 'cut'].includes(chosen.target) && (
              <>
                <label className="text-sm">Start (seconds)
                  <input type="number" min={0} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" value={params.start ?? '0'} onChange={(e) => setParams((p) => ({ ...p, start: e.target.value }))} />
                </label>
                <label className="text-sm">End (seconds)
                  <input type="number" min={1} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" value={params.end ?? '10'} onChange={(e) => setParams((p) => ({ ...p, end: e.target.value }))} />
                </label>
              </>
            )}
          </div>
        )}

        <button className="btn-primary" disabled={!chosen || files.length === 0 || uploading} onClick={convertAll}>
          {uploading ? 'Uploading…' : `Convert ${files.length || ''} file${files.length === 1 ? '' : 's'} ${chosen ? `to ${chosen.target.toUpperCase()}` : ''}`}
        </button>

        {files.map((f) => (
          <div key={f.name} className="flex items-center gap-2 text-sm">
            <span className="truncate">{f.name} · {formatBytes(f.size)}</span>
            {progress[f.name] !== undefined && <span className="text-slate-500">{progress[f.name]}%</span>}
            {results[f.name] && (() => {
              const result = results[f.name];
              const job = result.jobId ? history.find((j) => j.jobId === result.jobId) : undefined;
              if (job?.status === 'COMPLETED') return <span className="flex items-center gap-1 text-emerald-600"><CheckCircle2 className="h-4 w-4" /> Completed — see conversion history below</span>;
              if (job?.status === 'FAILED') return <span className="flex items-center gap-1 text-red-600"><XCircle className="h-4 w-4" /> Failed{job.errorMessage ? `: ${job.errorMessage}` : ''}</span>;
              return result.ok
                ? <span className="flex items-center gap-1 text-emerald-600"><CheckCircle2 className="h-4 w-4" /> {job ? `Uploaded — ${job.status.toLowerCase()}…` : result.message}</span>
                : <span className="flex items-center gap-1 text-red-600"><XCircle className="h-4 w-4" /> {result.message}</span>;
            })()}
          </div>
        ))}
      </div>

      <div className="card">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Conversion history</h2>
          <div className="flex items-center gap-2">
            {hasActive && <span className="flex items-center gap-1 text-xs text-emerald-600"><span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> Updating live…</span>}
            <button className="btn-secondary !px-3 !py-1.5 !text-xs" disabled={selected.size === 0 || zipping} onClick={downloadZip}>
              <Download className="h-3.5 w-3.5" /> {zipping ? 'Zipping…' : 'Download selected as ZIP'}
            </button>
          </div>
        </div>
        {conversionJobs.some((j) => j.status !== 'COMPLETED') && (
          <p className="mt-2 text-xs text-slate-500">Only completed conversions can be selected for ZIP download — a job still shows UPLOADED while it waits to be processed.</p>
        )}
        {conversionJobs.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">No conversions yet — your converted files will appear here with a before / after size comparison.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {conversionJobs.map((job) => {
              const conv = job.processingOptions?.conversion;
              return (
                <li key={job.jobId} className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-700">
                  <input type="checkbox" checked={selected.has(job.jobId)} disabled={job.status !== 'COMPLETED'}
                    onChange={(e) => setSelected((s) => { const next = new Set(s); if (e.target.checked) next.add(job.jobId); else next.delete(job.jobId); return next; })} />
                  <span className="truncate font-medium">{job.originalFilename}</span>
                  {conv && <span className="flex items-center gap-1 text-slate-500">{conv.target.toUpperCase()} <ArrowRight className="h-3 w-3" /></span>}
                  <span className="text-slate-500">{job.status}</span>
                  {job.status === 'COMPLETED' && <span className="text-slate-500">{formatBytes(job.originalSizeBytes)} → {formatBytes(job.processedSizeBytes)} · {sizeChangeLabel(job.originalSizeBytes, job.processedSizeBytes)}</span>}
                  {job.status === 'FAILED' && job.errorMessage && <span className="text-red-600">{job.errorMessage}</span>}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
