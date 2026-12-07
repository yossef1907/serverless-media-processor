import { useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import type { ProcessingSettings } from '../types';

const KEY = 'smp-default-settings';

function loadDefaults(): ProcessingSettings {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as ProcessingSettings) : { preset: 'medium', quality: 80, format: 'webp', watermarkText: '' };
  } catch { return { preset: 'medium', quality: 80, format: 'webp', watermarkText: '' }; }
}

export default function SettingsPage() {
  const { user } = useAuth();
  const [settings, setSettings] = useState<ProcessingSettings>(loadDefaults);
  const [saved, setSaved] = useState(false);

  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(settings)); }, [settings]);

  return (
    <div className="space-y-6 pb-16 md:pb-0">
      <div><h1 className="text-2xl font-bold">Settings</h1><p className="text-sm text-slate-500">Profile and default processing preferences (stored locally; applied to new uploads).</p></div>
      <div className="card">
        <h2 className="font-semibold">Profile</h2>
        <dl className="mt-3 space-y-2 text-sm">
          <div className="flex gap-4"><dt className="w-28 text-slate-500">Email</dt><dd className="font-medium">{user?.username ?? '—'}</dd></div>
          <div className="flex gap-4"><dt className="w-28 text-slate-500">User ID</dt><dd className="font-mono text-xs">{user?.userId ?? '—'}</dd></div>
        </dl>
      </div>
      <div className="card">
        <h2 className="font-semibold">Default processing preferences</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div><label className="label" htmlFor="preset">Default preset</label>
            <select id="preset" className="input" value={settings.preset} onChange={(e) => setSettings({ ...settings, preset: e.target.value as ProcessingSettings['preset'] })}>
              <option value="thumbnail">Thumbnail · 300×300</option><option value="medium">Medium · 800×800</option><option value="large">Large · 1600×1600</option><option value="custom">Custom</option>
            </select></div>
          <div><label className="label" htmlFor="format">Default format</label>
            <select id="format" className="input" value={settings.format} onChange={(e) => setSettings({ ...settings, format: e.target.value as ProcessingSettings['format'] })}>
              <option value="webp">WebP</option><option value="jpeg">JPEG</option><option value="png">PNG</option><option value="original">Original</option>
            </select></div>
          <div><label className="label" htmlFor="quality">Default quality ({settings.quality}%)</label>
            <input id="quality" type="range" min={10} max={100} value={settings.quality ?? 80} onChange={(e) => setSettings({ ...settings, quality: Number(e.target.value) })} className="w-full accent-blue-600" /></div>
          <div><label className="label" htmlFor="watermark">Watermark text</label>
            <input id="watermark" className="input" placeholder="e.g. © My Studio" value={settings.watermarkText ?? ''} onChange={(e) => setSettings({ ...settings, watermarkText: e.target.value })} /></div>
        </div>
        <button className="btn-primary mt-5" onClick={() => { localStorage.setItem(KEY, JSON.stringify(settings)); setSaved(true); }}>Save preferences</button>
        {saved && <p className="mt-2 text-sm text-emerald-600">Preferences saved.</p>}
      </div>
      <div className="card">
        <h2 className="font-semibold">Account &amp; limits</h2>
        <p className="mt-2 text-sm text-slate-500">Images up to 10 MB · Videos up to 50 MB / 60 s. Files are isolated per user; downloads use short-lived presigned URLs. Password changes are handled by Cognito.</p>
      </div>
    </div>
  );
}
