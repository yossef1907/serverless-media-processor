# Requirement Traceability Matrix — Serverless Media Processor

**Date:** 7 December 2026
**Status key:** Completed | Partially Completed | Blocked
A requirement is marked Completed only with evidence listed in the Evidence column.
Nothing is marked Completed on the basis of an unexecuted step.

## Deployment blocker (applies to every Blocked row)

No AWS account credentials were available in this environment: no AWS CLI, no SAM
CLI, no Docker, no `~/.aws` directory, no AWS environment credentials, no GitHub
integration visible. See `PROJECT_STATUS.md`. The exact remaining action is:
provide AWS credentials or GitHub OIDC, then run
`STACK_NAME=smp-team1 ./infrastructure/scripts/deploy.sh dev` (see
`docs/deployment/DEPLOYMENT_GUIDE.md`).

| Requirement | Implementation | Verification evidence | Status |
|---|---|---|---|
| Public deployment (Req 1) | CloudFront + S3 frontend hosting defined in `infrastructure/template.yaml`; deploy script + guide ready | **None — no public URL exists.** Template validated only (cfn-lint exit 0). | **Blocked** |
| 3+ cloud services (Req 2) | 11 AWS services in the SAM template: S3, Lambda, SQS+DLQ, DynamoDB, API Gateway, Cognito, CloudFront, CloudWatch, IAM, Budgets, SNS | `infrastructure/template.yaml` (720 lines); report §7 | Completed |
| Authentication (Req 3a) | Cognito User Pool + app client; API Gateway Cognito authorizer; JWT on every route; per-user isolation by Cognito `sub` | Code: `backend/functions/upload/api.py`, `frontend/src` (aws-amplify); security tests in `tests/security/` (part of the 83 passing tests) | Completed (code); live login test **Blocked** (no deployment) |
| Encryption in transit (Req 3b) | HTTPS via CloudFront + API Gateway; no HTTP endpoint published | `infrastructure/template.yaml` (CloudFront distribution, API stage) | Completed (code) |
| Encryption at rest (Req 3c) | S3 SSE (AES-256, AWS-managed keys) on all buckets; DynamoDB encryption at rest; SQS encryption | `infrastructure/template.yaml` BucketEncryption / DynamoDB defaults | Completed (code) |
| Least-privilege IAM (Req 3d) | Separate roles/policies per Lambda (API, processor, job-status, cleanup) and deploy role | `infrastructure/template.yaml` Policies; `infrastructure/policies/deploy-role-policy.json` | Completed (code) |
| Application security (Req 3e) | Extension/MIME/size allow-list, safe filenames, validation in API *and* processor, blocked public buckets, OAC, short-lived presigned URLs, CORS single origin, API throttling, no secrets in code | `backend/shared/validation.py`; `tests/security/test_security.py` (in the 83 passing tests); `backend/tests/test_validation.py` | Completed (code + local tests) |
| Scalability (Req 4) | Lambda + SQS; reserved concurrency 10; BatchSize 5; VisibilityTimeout 330 s; idempotent jobs (conditional put); DLQ after 3 redeliveries | `infrastructure/template.yaml`; `backend/shared/jobs.py`; report §12 | Completed (design + code) |
| Load testing (Req 4) | Locust plan `tests/performance/locustfile.py` (20 jobs max, 5 users, 5 min) | **No results — not run.** Plan file only. | **Blocked** |
| Monitoring — CloudWatch dashboard (Req 5) | Dashboard `<stack>-monitoring-<env>` defined in the SAM template (Lambda, SQS, DynamoDB widgets) | Template only; **no screenshot exists** | Partially Completed (defined, not verified live) |
| Alerting — CloudWatch alarms (Req 5) | 2 alarms: processor errors (≥1/5 min), queue backlog (oldest message > 300 s) → SNS topic | Template only; verification procedure in `docs/deployment/DEPLOYMENT_GUIDE.md` §7; **no verified alarm state** | Partially Completed (defined, not verified live) |
| Automation — IaC (Req 6) | AWS SAM `infrastructure/template.yaml` (720 lines, 20+ resources) | `cfn-lint` exit 0, no findings — `FINAL_DELIVERY/testing_evidence/cfn-lint-2026-12-07.log` | Completed |
| Automation — CI/CD (Req 6) | `.github/workflows/ci.yml` (tests + lint + build) and `deploy.yml` (OIDC → sam deploy → S3 sync) | Workflow files; CI runs on push/PR (GitHub connection not yet made — see handover) | Completed (code); pipeline execution **Blocked** (no GitHub repo connected) |
| Academic report (Req 7) | `docs/report/Final_Report.docx` + `.pdf`, 11 pages, all 24 sections, placeholders for team details (nothing invented) | PDF page count verified with `pdfinfo`: 11 pages | Completed |
| Presentation | `docs/presentation/Final_Presentation.pptx`, 13 slides | Read-back verified with python-pptx: 13 slides | Completed |
| Architecture diagrams | `docs/architecture/architecture.mmd` + `.png`; `docs/diagrams/` (data-flow, deployment, workflow — Mermaid + PNG) | PNGs generated programmatically with matplotlib and visually inspected | Completed |
| Monthly cost estimate (Req 7) | `docs/cost_estimation/COST_ESTIMATE.md`; report §15; region eu-central-1; 1,000 uploads/mo; Free Tier vs after-Free-Tier split; calculator link https://calculator.aws/ | Estimate table; prices labelled as estimates to verify | Completed |
| Image processing | Pillow: resize 300/800/1600, compression, JPEG/PNG/WebP, watermark | `backend/functions/processing/processor.py`; `backend/tests/test_processing.py` (in the 83 passing tests) | Completed (code + local tests) |
| Video processing | FFmpeg: H.264 CRF 28 max 720p, thumbnail at 1 s, ffprobe metadata; limits 50 MB / 60 s | `backend/functions/processing/processor.py`; local ffmpeg tests | Partially Completed — works locally; **on AWS it needs an FFmpeg Lambda layer attached manually** (deployment guide §6) |
| Batch uploads + SQS jobs | Presigned batch upload; S3 event → SQS; per-job DynamoDB records; retry endpoint | `backend/functions/upload/api.py`, `backend/functions/processing/handler.py`; mocked integration test `tests/integration/test_api_mocked.py` | Completed (code + mocked tests); live batch test **Blocked** |
| Job status tracking | Statuses UPLOADED/PENDING/PROCESSING/COMPLETED/FAILED/RETRYING; sizes, timings, outputs, errors | `backend/shared/jobs.py`; `backend/tests/test_jobs.py` (in the 83 passing tests) | Completed (code + local tests) |
| Results / downloads | Presigned GET downloads; original vs processed sizes and savings; Media Library page | `backend/functions/upload/api.py` (`/jobs/{id}/download`); `frontend/src/pages/MediaLibrary.tsx` | Completed (code); live download test **Blocked** |
| Frontend (all 9 pages) | Landing, Login, Register, Dashboard, Upload, Jobs, Library, Analytics, Monitoring, Settings; light/dark mode | `frontend/src/pages/`; `npm run build` exit 0; vitest 10/10 | Completed (code + build + tests) |
| Unit tests | pytest: validation, processing, jobs, API, handler (moto mocks) | 83 passed — `FINAL_DELIVERY/testing_evidence/pytest-combined-2026-12-07.log` | Completed |
| Security tests | Auth, cross-user access, MIME, oversize, traversal | `tests/security/test_security.py` (in the 83 passing tests) | Completed (local) |
| README / handover | Root `README.md`; `FINAL_DELIVERY/HANDOVER_SUMMARY.md`; ZIP archive | This file; ZIP verified (see handover summary) | Completed |

## Summary counts

- Completed: 18 rows (code, tests, IaC, CI/CD config, report, presentation, diagrams, cost, README, handover)
- Partially Completed: 3 rows (CloudWatch dashboard, alarms, video-on-AWS layer)
- Blocked: 4 rows (public deployment, live load test, live login/batch/download tests, CI/CD pipeline execution)

## Remaining manual actions (in order)

1. Provide AWS credentials or GitHub OIDC (deployment guide §1).
2. Install AWS CLI + SAM CLI; run `./infrastructure/scripts/deploy.sh dev`.
3. Attach the FFmpeg Lambda layer for video (deployment guide §6).
4. Run `tests/integration/INTEGRATION_CHECKLIST.md` and tick each item only with observed evidence.
5. Run the approved 20-job Locust plan; record real numbers; add the graphs/screenshots to `docs/screenshots/` and `FINAL_DELIVERY/testing_evidence/`.
6. Verify both CloudWatch alarms (corrupt `.jpg` test) and capture the dashboard screenshot.
7. Fill in the team details on the report cover page and presentation title slide.
8. Add the SNS email subscription for alarm notifications.
9. Do **not** tear down before grading; teardown needs explicit team confirmation.
