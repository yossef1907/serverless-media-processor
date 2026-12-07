# Serverless Media Processor — Project Status (Phase 0, 2026-12-07)
Owner: Yossef | Timezone: Africa/Cairo | Region chosen: eu-central-1 (Frankfurt, close to Cairo; us-east-1 noted as cheaper alternative)
## Phase 0 findings (verified, not assumed)
- OS: Linux htch-runtime 7.0.0-44 x86_64, Python 3.12.3, Node v24.22.1, npm 10.9.4, git 2.43.0, ffmpeg 8.1.2, Pillow 10.2.0, curl/jq/unzip/zip present, 149G disk free.
- NOT installed: aws CLI, sam CLI, terraform, docker. No ~/.aws, no AWS env credentials.
- No existing repo, no GitHub integration visible, no AWS connector in this environment.
- BLOCKER for live deployment (Req 1, 7, 8): No AWS account credentials / OIDC provided. DO NOT fabricate a public URL, deployment date, screenshots of a live AWS console, or load-test results from AWS. Build everything deployable, validate locally (SAM validate via cfn-lint if available, unit tests, frontend build), and document the exact manual step: provide AWS credentials / GitHub OIDC, run `sam deploy --guided`, then verify.
- Budget guardrails: Free Tier only, eu-central-1, no NAT Gateway, no EC2, no MediaConvert by default, Lambda concurrency cap, image max 10 MB, video max 50 MB / 60s, S3 lifecycle 30d temp / 90d originals optional.
## Architecture decisions (binding for all builders)
- IaC: AWS SAM (template.yaml), Python 3.12 Lambdas, Boto3.
- Services: S3 (frontend, original, processed), CloudFront, Cognito User Pool, API Gateway REST + Cognito authorizer, Lambda (ApiHandler, Processor), SQS + DLQ, DynamoDB Jobs (PK jobId, GSI userId-createdAt), CloudWatch dashboard + 2 alarms, IAM least-privilege per function, Budgets $5/mo alert (threshold only, not a hard cap).
- Flow: Cognito -> API presigned PUT -> S3 original (uploads/<userId>/<jobId>/) -> S3 event -> SQS -> Processor Lambda -> S3 processed (processed/<userId>/<jobId>/) -> DynamoDB status -> API GET jobs / presigned GET.
- No S3 event loop: processed bucket/prefix separate, event filter prefix uploads/ suffix image/video only.
- Job statuses: UPLOADED, PENDING, PROCESSING, COMPLETED, FAILED, RETRYING. Idempotency: jobId = S3 key derived, DynamoDB conditional put, SQS FIFO not required; dedupe by jobId.
- Image outputs: thumbnail 300x300, medium 800x800, large 1600x1600 (max-dim, keep aspect), format conversion jpeg/png/webp, quality param, watermark text (Pillow). Video: ffmpeg thumbnail at 1s + ffprobe metadata + compression via libx264 crf 28 max 720p, only if <=50MB/60s; else FAILED with clear message.
- Frontend: React + TypeScript + Vite + Tailwind, Cognito via aws-amplify, pages: Landing, Login/Register, Dashboard, Upload, Jobs, Library, Analytics, Monitoring, Settings. No hardcoded API URL in committed code except via VITE_ env; provide .env.example.
- Secrets: NEVER hardcode credentials. .env.example only placeholders. No real passwords in docs.
- Tests: pytest unit tests must actually pass locally (Pillow processing, validation, status transitions, idempotency). Load test: Locust file + documented safe 20-job plan, NO invented results — report must say "not run against AWS — blocked, no account" and include local processing timings only if measured.
- Report: 8-12 pages, placeholders [University Name], [Names], [IDs], [Instructor Name], [Academic Year] — do not invent.
