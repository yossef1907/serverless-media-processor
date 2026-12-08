import { useCallback, useRef, useState } from 'react';
import { CloudUpload, FileImage, FileVideo, X } from 'lucide-react';
import { validateFile } from '../utils/validation';
import { formatBytes } from '../utils/format';

export interface QueuedFile { file: File; progress: number; status: 'queued' | 'uploading' | 'done' | 'error'; error?: string; jobId?: string }

export default function UploadDropzone({ files, onFilesAdded, onRemove }: {
  files: QueuedFile[];
  onFilesAdded: (files: File[]) => void;
  onRemove: (index: number) => void;
}) {
  const [dragOver, setDragOver] = useState(false);
  const [rejected, setRejected] = useState<string[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  const addFiles = useCallback((list: FileList | File[]) => {
    const incoming = Array.from(list);
    const ok: File[] = [];
    const bad: string[] = [];
    for (const f of incoming) {
      const v = validateFile(f);
      if (v.valid) ok.push(f); else bad.push(v.error ?? `${f.name} is not supported.`);
    }
    setRejected(bad);
    if (ok.length) onFilesAdded(ok);
  }, [onFilesAdded]);

  return (
    <div>
      <div
        role="button" tabIndex={0} aria-label="Upload files"
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => { if (e.key === 'Enter') inputRef.current?.click(); }}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); addFiles(e.dataTransfer.files); }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-12 text-center transition ${dragOver ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/20' : 'border-slate-300 bg-white hover:border-brand-400 dark:border-slate-700 dark:bg-slate-900'}`}
      >
        <CloudUpload className="h-10 w-10 text-brand-600" />
        <p className="mt-3 font-semibold">Drag &amp; drop files here, or click to browse</p>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Images up to 10 MB · Videos up to 50 MB / 60 s · JPG, PNG, WebP, MP4, MOV, WebM</p>
        <input ref={inputRef} type="file" multiple accept="image/*,video/mp4,video/quicktime,video/webm" className="hidden" onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ''; }} />
      </div>

      {rejected.length > 0 && (
        <div className="mt-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
          {rejected.map((r) => <p key={r}>{r}</p>)}
        </div>
      )}

      {files.length > 0 && (
        <ul className="mt-4 space-y-2">
          {files.map((q, i) => (
            <li key={`${q.file.name}-${i}`} className="card !p-3">
              <div className="flex items-center gap-3">
                {q.file.type.startsWith('video') ? <FileVideo className="h-5 w-5 shrink-0 text-violet-600" /> : <FileImage className="h-5 w-5 shrink-0 text-brand-600" />}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{q.file.name}</p>
                  <p className="text-xs text-slate-500">{formatBytes(q.file.size)} · {q.status}{q.error ? ` — ${q.error}` : ''}</p>
                  {q.status === 'uploading' && (
                    <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700"><div className="h-full bg-brand-600 transition-all" style={{ width: `${q.progress}%` }} /></div>
                  )}
                </div>
                <button aria-label={`Remove ${q.file.name}`} onClick={() => onRemove(i)} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800"><X className="h-4 w-4" /></button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
