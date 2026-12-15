# Serverless Media Processor

Intelligent cloud-based media processing platform — upload images and short videos,
get them resized, compressed, converted, thumbnailed and watermarked automatically,
using serverless AWS infrastructure. No server to manage; the system scales to zero
when idle.

> **Deployment status (8 December 2026): LIVE in eu-north-1.**
> Stack `smp-media-processor` is `CREATE_COMPLETE`, frontend at
> https://drj4egdbpz7ev.cloudfront.net, API at
> https://h096fzatrj.execute-api.eu-north-1.amazonaws.com/dev.
> Deployed manually from AWS CloudShell — the GitHub Actions OIDC deploy
> path was abandoned after repeated `sts:AssumeRoleWithWebIdentity`
> failures (see `docs/deployment/AWS_NEW_ACCOUNT_VERIFICATION.md`).
> Video processing needs the FFmpeg Lambda layer (deployment guide §6);
> without it video jobs fail with a clear message instead of hanging.

## Features

- **Authentication** — registration, login, logout (Amazon Cognito, JWT); protected
  dashboard; per-user media history and isolation.
- **Upload** — single and batch upload, drag-and-drop, progress, validation,
  presigned S3 PUT URLs (large files never pass through the API).
- **Image processing (Pillow)** — resize (thumbnail 300 / medium 800 / large 1600 px,
  aspect preserved), compression (quality 1–100), JPEG/PNG/WebP conversion, text watermark.
- **Video processing (FFmpeg)** — compression (H.264, CRF 28, output resolution 144p–4K, default 720p), thumbnail at 1 s,
  metadata extraction. Limits: 50 MB / 60 s. Requires an FFmpeg Lambda layer (see the
  deployment guide, step 6); image-only processing works without it.
- **Batch processing** — SQS queue + dead-letter queue, controlled concurrency
  (reserved concurrency 10, batch size 5), retries, idempotent jobs (jobId).
- **Job tracking** — UPLOADED → PENDING → PROCESSING → COMPLETED, with FAILED →
  RETRYING → PENDING; original/processed sizes, timings, outputs, error messages.
- **Results** — preview, download via short-lived presigned URLs, compression savings,
  processing history, analytics and a monitoring page (real API data only).
- **Conversion Center** (`/convert`) — a full file-conversion platform on the same
  pipeline: 317 conversions across documents, images, video, audio, PDF tools,
  spreadsheets, archives and AI, driven by one registry
  (`backend/shared/conversions.py`, served by `GET /conversions`). **205 run today**
  in Lambda — image formats incl. AVIF, video/audio formats and resolution via
  FFmpeg, PDF tools via PyMuPDF (split, rotate, protect, watermark, extract
  text/images/tables, PDF→images), document text conversions (DOCX↔TXT, TXT→PDF,
  CSV↔XLSX↔JSON/XML), archives (ZIP/7Z/TAR/GZ), plus batch upload, conversion
  history with before/after sizes, and **Download selected as ZIP**
  (`POST /downloads/zip`). 105 conversions are labelled `needs_engine`
  (they need an additional engine: LibreOffice, Tesseract OCR, rembg,
  Polly/Transcribe, GPU AI) and 7 are `planned` (need
  multi-file jobs) — the UI labels each honestly instead of offering what
  cannot run. Full matrix: [docs/CONVERSIONS.md](docs/CONVERSIONS.md). Upscaling carries
  an honest note: it cannot restore detail that was never in the file.

## Architecture

```
Browser (React) → CloudFront (HTTPS) → S3 Frontend
       → Cognito (JWT) → API Gateway → API Lambda → presigned PUT → S3 Original
       → S3 event → SQS (+ DLQ) → Processor Lambda (Pillow/FFmpeg)
       → S3 Processed + DynamoDB Jobs → API GET / presigned download
CloudWatch dashboard + 2 alarms → SNS; IAM least-privilege per function
```

Defined in `infrastructure/template.yaml` (690 lines, AWS SAM; `cfn-lint` exits 0 with
no findings). Region: **eu-north-1** (Stockholm — project account Region). Diagram:
`docs/architecture/architecture.png` (Mermaid source: `docs/architecture/architecture.mmd`).
Full details: `docs/report/Final_Report.pdf` (12 pages).

## Technologies

| Layer | Stack |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, aws-amplify v6, Recharts, lucide-react |
| Backend | Python 3.12, Boto3, Pillow, FFmpeg (Lambda layer for video) |
| Cloud | S3, Lambda, SQS + DLQ, DynamoDB, API Gateway, Cognito, CloudFront, CloudWatch, IAM, SNS |
| IaC / CI-CD | AWS SAM (CloudFormation), GitHub Actions with OIDC (no long-lived keys) |
| Testing | pytest + moto, vitest, Locust (20-job load test run against the live stack — passed, see Testing) |

## Prerequisites

- Node.js 20+ and npm; Python 3.12; git.
- For deployment only: AWS CLI v2, SAM CLI, and an AWS account (Free Tier eligible
  or student credits). The live stack was deployed manually from AWS CloudShell
  (see deployment status at the top).
- FFmpeg installed locally for video tests (`ffmpeg --version`).

## Local installation

```bash
git clone <repo-url> && cd serverless-media-processor
cp .env.example .env        # placeholders only — never commit a real .env

# Backend tests
python -m venv /tmp/smp-venv && /tmp/smp-venv/bin/pip install \
    -r backend/requirements.txt pytest moto
/tmp/smp-venv/bin/python -m pytest backend/tests tests -q

# Frontend
cd frontend && npm install && npm run dev     # http://localhost:5173
npm run build                                  # production build
npm test                                       # vitest
```

## Configuration

All configuration is via environment variables; **never hardcode credentials**.
See `.env.example` (placeholders only — fill from CloudFormation outputs after deploy):

| Variable | Purpose |
|---|---|
| `AWS_REGION` | `eu-north-1` |
| `VITE_API_URL` | API Gateway base URL from stack outputs |
| `VITE_COGNITO_USER_POOL_ID` / `VITE_COGNITO_CLIENT_ID` | Cognito IDs from stack outputs |
| `VITE_REGION` | `eu-north-1` |
| `ALLOWED_ORIGIN` | CloudFront URL (after first deploy); `http://localhost:5173` for local dev |
| `MAX_IMAGE_MB` / `MAX_VIDEO_MB` / `MAX_VIDEO_SECONDS` | 10 / 50 / 60 |
| `CLEANUP_ENABLED` | `false` (dry-run) by default |

When `VITE_API_URL` / Cognito values are absent, the frontend shows an explicit
"Backend not connected" state — no fake data, no demo login.

## AWS deployment

Full guide: [docs/deployment/DEPLOYMENT_GUIDE.md](docs/deployment/DEPLOYMENT_GUIDE.md).
Summary (requires AWS access; live deployment was done manually from CloudShell):

```bash
aws configure                       # or set up GitHub OIDC (guide step 1)
aws sts get-caller-identity         # must print your Account ID
STACK_NAME=smp-team1 ./infrastructure/scripts/deploy.sh dev
# note the stack outputs: FrontendUrl, ApiUrl, UserPoolId, UserPoolClientId,
# bucket names, JobsTable, ProcessingQueueUrl
cd frontend && npm ci && npm run build
aws s3 sync dist s3://<FrontendBucket> --delete
# redeploy with AllowedOrigin=https://<cloudfront-domain>.cloudfront.net
```

Then verify with `tests/integration/INTEGRATION_CHECKLIST.md` (register, upload,
watch the job complete, download outputs, 5-file batch, dashboard + alarms) and,
only with team approval, the 20-job Locust plan
(`tests/performance/locustfile.py`). Rollback: a failed `sam deploy` rolls the
CloudFormation changeset back automatically; a bad frontend sync is rolled back by
re-running the workflow from the previous good commit (frontend bucket has versioning).

## Authentication setup

Cognito is created by the SAM template (User Pool + app client). After deploy, set
`VITE_COGNITO_USER_POOL_ID` and `VITE_COGNITO_CLIENT_ID` from the stack outputs,
rebuild the frontend and redeploy it. Users register in the app; the API authorizer
validates the JWT on every route and scopes all data by the Cognito `sub`.

## Testing

Test results (unit suites local; load/alarm runs against the live stack):

| Suite | Result |
|---|---|
| Backend pytest suite | **115 passed** |
| Frontend `npm run build` | **Exit 0** (tsc + Vite; one chunk-size warning, 754 kB JS) |
| Frontend `npm test` (vitest) | **10 passed / 10** |
| `cfn-lint infrastructure/template.yaml` | **Exit 0, no findings** (690 lines) |
| Locust load test (20 jobs) | **PASSED — 375 requests, 0 failures, 20/20 jobs COMPLETED, avg 219 ms** |
| CloudWatch queue-backlog alarm test | **PASSED — alarm fired after 351 s (threshold 300 s); original ALARM email unseen, email path proven by a test publish** |

## CI/CD

`.github/workflows/ci.yml` runs on every push/PR: backend tests, SAM template
validation, `cfn-lint`, frontend build and lint. `.github/workflows/deploy.yml`
runs on push to `main` (or manual dispatch): tests, frontend build, `sam deploy`,
S3 sync + CloudFront invalidation. Authentication is GitHub Actions **OIDC** —
no long-lived AWS keys; one-time setup (IAM OIDC provider + role, secret
`AWS_DEPLOY_ROLE_ARN`) is in the deployment guide, step 1.

## Monitoring

CloudWatch dashboard `<stack>-monitoring-<env>` (Lambda invocations/errors/duration/
throttles, SQS depth/in-flight/oldest-message age, DynamoDB consumed capacity) and
two alarms → SNS: processor errors (≥ 1 in 5 min) and queue backlog (oldest message
> 300 s). Verify after deploy by uploading a corrupt `.jpg` and watching the alarm
enter ALARM state and return to OK (deployment guide, step 7). The stack is
live and the alarm test passed (fired after 351 s vs the 300 s threshold);
**no CloudWatch dashboard/alarm screenshot has been captured yet**.

## Cost management

Region eu-north-1; assumed workload 1,000 uploads/month, avg 2 MB image.
Full breakdown: [docs/cost_estimation/COST_ESTIMATE.md](docs/cost_estimation/COST_ESTIMATE.md)
and report Section 15. Estimated **~$3.20/month within the Free Tier**
(CloudWatch dashboard $3.00 + alarms are not Free Tier) and **~$3.80/month after
the Free Tier**. Verify prices at https://calculator.aws/ — prices change.
No template budget is created (removed at the team's request); cost control is via the AWS Settings spend limit and manual billing checks.
Cost guards: no EC2, no NAT Gateway, no MediaConvert; reserved concurrency 10;
upload size/duration limits; S3 lifecycle rules; cleanup Lambda dry-run by default.

## Teardown

**Only with explicit team confirmation — do not tear down before grading.**

```bash
STACK_NAME=smp-team1 ./infrastructure/scripts/teardown.sh
```

The script asks twice and never deletes bucket contents without a typed `DELETE`
confirmation. See the deployment guide, section 11.

## Project layout

```
serverless-media-processor/
├── frontend/            React + TypeScript + Vite app (src/pages, src/components, ...)
├── backend/             Python Lambda functions (upload, processing, job_status, cleanup) + shared/
├── infrastructure/      template.yaml (SAM), parameters/, policies/, scripts/deploy.sh, teardown.sh
├── tests/               unit, integration (mocked + live checklist), security, performance (Locust)
├── docs/                architecture, diagrams, deployment, report, presentation, cost_estimation
├── .github/workflows/   ci.yml, deploy.yml
├── FINAL_DELIVERY/      Handover package + HANDOVER_SUMMARY.md
├── PROJECT_STATUS.md    Verified environment findings and blockers (2026-12-07)
└── serverless-media-processor-FINAL.zip   Final handover archive
```

## Deliverables

- Academic report: `docs/report/Final_Report.docx` and `Final_Report.pdf` (12 pages).
- Presentation: `docs/presentation/Final_Presentation.pptx` (13 slides).
- Diagrams: `docs/architecture/` and `docs/diagrams/` (Mermaid + PNG).
- Traceability matrix: `docs/TRACEABILITY_MATRIX.md`.
- Handover summary: `FINAL_DELIVERY/HANDOVER_SUMMARY.md`.
