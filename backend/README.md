# Backend — Serverless Media Processor

Python 3.12 AWS Lambda functions (Boto3 + Pillow), deployed by the SAM
template in `infrastructure/template.yaml`. No always-on server: the API
is Lambda + API Gateway, processing is SQS-triggered Lambda.

## Layout

```
backend/
├── shared/
│   ├── config.py       # env vars only — no secrets, ever
│   ├── validation.py   # extensions / MIME / size / filename / options
│   ├── jobs.py         # DynamoDB helpers, status machine, idempotency
│   └── s3util.py       # presigned PUT/GET, object helpers
├── functions/
│   ├── upload/         # API Lambda: handler.py (event adapter) + api.py (routes)
│   ├── processing/     # SQS Lambda: handler.py + processor.py (Pillow/ffmpeg)
│   ├── job_status/     # standalone GET /jobs/{id} Lambda (optional wiring)
│   └── cleanup/        # scheduled lifecycle cleanup (dry-run unless enabled)
├── requirements.txt    # boto3, Pillow (ffmpeg is a Lambda layer, see guide)
└── tests/              # pytest, moto mocks — 64 tests
```

## API (all routes require a Cognito `sub`; CORS via `ALLOWED_ORIGIN`)

| Method | Path | Description |
|---|---|---|
| POST | /uploads | Validate + create job + presigned PUT URL |
| GET | /jobs | List own jobs (newest first, `?status=&limit=`) |
| GET | /jobs/{id} | Job detail |
| GET | /jobs/{id}/download | Presigned GET URLs for original + outputs |
| GET | /stats | Dashboard aggregates (counts, bytes saved) |
| POST | /jobs/{id}/retry | FAILED -> RETRYING -> PENDING + re-queue |

Job statuses: `UPLOADED -> PENDING -> PROCESSING -> COMPLETED`, with
`FAILED -> RETRYING -> PENDING`. Re-asserting the current status is a
no-op; `create_job` uses a conditional put on `jobId`, so duplicate SQS
deliveries never duplicate work (COMPLETED jobs are skipped outright).

## Processing

- Images (Pillow): thumbnail 300 / medium 800 / large 1600 max-dim,
  aspect kept, JPEG/PNG/WebP conversion, quality 1–100, text watermark.
  Limits: jpg/jpeg/png/webp/gif, max 10 MB.
- Video (ffmpeg only, via a Lambda layer in AWS): metadata probe via `ffmpeg -i`,
  thumbnail at 1 s, H.264 CRF 28, output resolution 144p–4K (default 720p). Limits: mp4/mov/webm,
  max 50 MB / 60 s — longer files fail with a clear message.
- Outputs: `processed/<userId>/<jobId>/<label>.<ext>` in the processed
  bucket; `/tmp` is cleaned after every invocation.

## Run tests locally

```bash
python -m venv /tmp/smp-venv && /tmp/smp-venv/bin/pip install \
    -r backend/requirements.txt pytest moto
/tmp/smp-venv/bin/python -m pytest backend/tests -q
# 64 passed (2026-12-07)
```

## Deploy

See `docs/deployment/DEPLOYMENT_GUIDE.md`. In short: no AWS credentials
exist in this environment, so nothing is deployed yet — provide
credentials / GitHub OIDC, then `./infrastructure/scripts/deploy.sh`.
