import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Cloud, Cpu, Image, Layers, Lock, ShieldCheck, Video, Zap } from 'lucide-react';
import Navbar from '../components/Navbar';

const FEATURES = [
  { icon: Image, title: 'Image processing', text: 'Resize, compress, convert to JPEG / PNG / WebP, generate thumbnails and add watermarks.' },
  { icon: Video, title: 'Video processing', text: 'Short-video compression, 720p conversion, thumbnail extraction and metadata — bounded to 50 MB / 60 s for Lambda limits.' },
  { icon: Layers, title: 'Batch uploads', text: 'Drop many files at once. Each file becomes a queued job processed asynchronously via SQS.' },
  { icon: Zap, title: 'Serverless scale', text: 'Lambda scales with demand and scales to zero when idle. No servers to manage, pay per use.' },
  { icon: Lock, title: 'Secure by default', text: 'Cognito auth, presigned S3 URLs, per-user isolation, HTTPS everywhere, least-privilege IAM.' },
  { icon: Cpu, title: 'Observable', text: 'Job status in DynamoDB, CloudWatch metrics, dashboards and alarms for errors and queue backlog.' },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen">
      <Navbar />
      <main>
        <section className="mx-auto max-w-7xl px-4 py-20 text-center sm:px-6">
          <span className="inline-flex items-center gap-2 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 dark:bg-brand-900/30 dark:text-brand-300"><Cloud className="h-3.5 w-3.5" /> AWS Serverless · S3 · Lambda · SQS · DynamoDB</span>
          <h1 className="mx-auto mt-6 max-w-3xl text-4xl font-extrabold tracking-tight sm:text-6xl">Media processing that scales itself.</h1>
          <p className="mx-auto mt-4 max-w-2xl text-lg text-slate-600 dark:text-slate-400">Upload images and videos. Get resized, compressed, converted and watermarked results — processed asynchronously in the cloud, with live job tracking.</p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/register" className="btn-primary !px-6 !py-3">Start processing <ArrowRight className="h-4 w-4" /></Link>
            <Link to="/login" className="btn-secondary !px-6 !py-3">Sign in</Link>
          </div>
          <p className="mt-4 text-xs text-slate-500">Images up to 10 MB · Videos up to 50 MB / 60 s · Free Tier friendly</p>
        </section>

        <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
          <h2 className="text-center text-2xl font-bold">Everything you need to ship media faster</h2>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="card"><Icon className="h-6 w-6 text-brand-600" /><h3 className="mt-3 font-semibold">{title}</h3><p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{text}</p></div>
            ))}
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
          <div className="card !p-8">
            <h2 className="text-2xl font-bold">How it works</h2>
            <ol className="mt-6 grid gap-6 md:grid-cols-4">
              {['Sign in with Cognito', 'Upload directly to S3 via a presigned URL', 'SQS queues a job; Lambda processes it', 'Download results from your library'].map((step, i) => (
                <li key={step}><span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-sm font-bold text-white">{i + 1}</span><p className="mt-3 text-sm font-medium">{step}</p></li>
              ))}
            </ol>
            <h3 className="mt-10 font-semibold">Supported formats</h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {['JPG', 'JPEG', 'PNG', 'WebP', 'GIF', 'MP4', 'MOV', 'WebM', 'MKV'].map((f) => (
                <span key={f} className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold dark:bg-slate-800">{f}</span>
              ))}
            </div>
            <p className="mt-4 flex items-center gap-2 text-sm text-slate-500"><ShieldCheck className="h-4 w-4 text-emerald-600" /> Outputs: thumbnail 300×300, medium 800×800, large 1600×1600 (aspect preserved).</p>
            <p className="mt-2 flex items-center gap-2 text-sm text-slate-500"><CheckCircle2 className="h-4 w-4 text-emerald-600" /> Failed jobs land in a dead-letter queue and can be retried — nothing is silently lost.</p>
          </div>
        </section>
      </main>
      <footer className="border-t border-slate-200 py-8 text-center text-sm text-slate-500 dark:border-slate-800">Serverless Media Processor — Cloud Computing project · eu-central-1</footer>
    </div>
  );
}
