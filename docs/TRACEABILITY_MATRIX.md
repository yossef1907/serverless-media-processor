# Requirement Traceability Matrix — Serverless Media Processor

**Date:** 8 December 2026
**Status key:** Completed | Partially Completed | Blocked
A requirement is marked Completed only with evidence listed in the Evidence column.
Nothing is marked Completed on the basis of an unexecuted step.

## Live deployment (8 December 2026)

The stack `smp-media-processor` is deployed in `eu-north-1` and live at
https://drj4egdbpz7ev.cloudfront.net (API
https://h096fzatrj.execute-api.eu-north-1.amazonaws.com/dev). It was deployed
manually from CloudShell with `sam deploy`: the GitHub Actions OIDC deploy path
was abandoned after repeated `sts:AssumeRoleWithWebIdentity` failures. What is
still **not** done live: video processing (FFmpeg layer not yet attached),
the 20-job load test, and the CloudWatch alarm test — none of those is claimed
as passed anywhere in this matrix.

| Requirement | Implementation | Verification evidence | Status |
|---|---|---|---|
| Public deployment (Req 1) | CloudFront + S3 frontend hosting defined in `infrastructure/template.yaml`; deployed manually from CloudShell | Live: https://drj4egdbpz7ev.cloudfront.net; stack `smp-media-processor`, `eu-north-1`, CREATE_COMPLETE; API https://h096fzatrj.execute-api.eu-north-1.amazonaws.com/dev | Completed |
| 3+ cloud services (Req 2) | 10 AWS services in the SAM template: S3, Lambda, SQS+DLQ, DynamoDB, API Gateway, Cognito, CloudFront, CloudWatch, IAM, SNS | `infrastructure/template.yaml` (719 lines); report §7 | Completed |
| Authentication (Req 3a) | Cognito User Pool + app client; API Gateway Cognito authorizer; JWT on every route; per-user isolation by Cognito `sub` | Code: `backend/functions/upload/api.py`, `frontend/src` (aws-amplify); security tests in `tests/security/` (part of the 90 passing tests); live registration/login observed 2026-12-08 (Dashboard reached) | Completed (code + live login) |
| Encryption in transit (Req 3b) | HTTPS via CloudFront + API Gateway; no HTTP endpoint published | `infrastructure/template.yaml` (CloudFront distribution, API stage) | Completed (code) |
| Encryption at rest (Req 3c) | S3 SSE (AES-256, AWS-managed keys) on all buckets; DynamoDB encryption at rest; SQS encryption | `infrastructure/template.yaml` BucketEncryption / DynamoDB defaults | Completed (code) |
| Least-privilege IAM (Req 3d) | Separate roles/policies per Lambda (API, processor, job-status, cleanup) and deploy role | `infrastructure/template.yaml` Policies; `infrastructure/policies/deploy-role-policy.json` | Completed (code) |
| Application security (Req 3e) | Extension/MIME/size allow-list, safe filenames, validation in API *and* processor, blocked public buckets, OAC, short-lived presigned URLs, CORS single origin, API throttling, no secrets in code | `backend/shared/validation.py`; `tests/security/test_security.py` (in the 90 passing tests); `backend/tests/test_validation.py` | Completed (code + local tests) |
| Scalability (Req 4) | Lambda + SQS; reserved concurrency 10; BatchSize 5; VisibilityTimeout 330 s; idempotent jobs (conditional put); DLQ after 3 redeliveries | `infrastructure/template.yaml`; `backend/shared/jobs.py`; report §12 | Completed (design + code) |
| Load testing (Req 4) | Locust plan `tests/performance/locustfile.py` (20 jobs max, 5 users, 5 min) | **No results — not run.** Plan file only; approved, awaiting execution on the live stack. | Partially Completed (plan ready; not yet run) |
| Monitoring — CloudWatch dashboard (Req 5) | Dashboard `<stack>-monitoring-<env>` defined in the SAM template (Lambda, SQS, DynamoDB widgets); `GET /stats/system` exposes processor metrics + SQS depth to the Monitoring page | Deployed with the stack; **no screenshot exists yet** | Partially Completed (deployed, not verified live) |
| Alerting — CloudWatch alarms (Req 5) | 2 alarms: processor errors (≥1/5 min), queue backlog (oldest message > 300 s) → SNS topic with email subscription (`NotificationEmail`) | Deployed with the stack; verification procedure in `docs/deployment/DEPLOYMENT_GUIDE.md` §7; **no verified alarm state** | Partially Completed (deployed, not verified live) |
| Automation — IaC (Req 6) | AWS SAM `infrastructure/template.yaml` (719 lines, 21 resources) | `cfn-lint` exit 0, no findings — `FINAL_DELIVERY/testing_evidence/cfn-lint-2026-12-07.log` | Completed |
| Automation — CI/CD (Req 6) | `.github/workflows/ci.yml` (tests + lint + build); `deploy.yml` exists but its OIDC deploy path was abandoned after repeated assume-role failures | CI runs on push (verified in GitHub Actions); deployment is manual from CloudShell (`sam deploy`) | Completed (CI runs; deployment manual) |
| Academic report (Req 7) | `docs/report/Final_Report.docx` + `.pdf`, all sections, team details filled in (Egyptian Chinese University; Yossef Ayman 192200339, Omar Rehabeldein 192200340, Ziad Mohamed 192200345, Rahma Abdelhakim 192200380; instructor Cherry Aly); academic year still a placeholder | Rebuilt 2026-12-08 from `build_report.py` with the live deployment, 90 tests, eu-north-1 and no template Budget | Completed |
| Presentation | `docs/presentation/Final_Presentation.pptx`, 13 slides | Read-back verified with python-pptx: 13 slides | Completed |
| Architecture diagrams | `docs/architecture/architecture.mmd` + `.png`; `docs/diagrams/` (data-flow, deployment, workflow — Mermaid + PNG) | PNGs generated programmatically with matplotlib and visually inspected | Completed |
| Monthly cost estimate (Req 7) | `docs/cost_estimation/COST_ESTIMATE.md`; report §15; region eu-north-1; 1,000 uploads/mo; Free Tier vs after-Free-Tier split; calculator link https://calculator.aws/ | Estimate table; prices labelled as estimates to verify | Completed |
| Image processing | Pillow: resize 300/800/1600, compression, JPEG/PNG/WebP, watermark | `backend/functions/processing/processor.py`; `backend/tests/test_processing.py` (in the 90 passing tests); image uploads COMPLETED live end to end | Completed (code + local tests + live) |
| Video processing | FFmpeg: H.264 CRF 28 max 720p, thumbnail at 1 s, ffprobe metadata; MP4/WebM output choice; limits 50 MB / 60 s | `backend/functions/processing/processor.py`; local ffmpeg tests | Partially Completed — works locally; **on AWS it needs an FFmpeg Lambda layer attached manually** (deployment guide §6). Two live videos sat at PROCESSING; the stale-job fix is pushed, the layer is not yet attached, re-upload required. |
| Batch uploads + SQS jobs | Presigned batch upload; S3 event → SQS; per-job DynamoDB records; retry endpoint | `backend/functions/upload/api.py`, `backend/functions/processing/handler.py`; mocked integration test `tests/integration/test_api_mocked.py`; live S3→SQS→processor chain proven by a direct CloudShell upload (processed in ~2 s, queue drained) | Completed (code + mocked tests + live chain); live 5-file batch test still pending |
| Job status tracking | Statuses UPLOADED/PENDING/PROCESSING/COMPLETED/FAILED/RETRYING; sizes, timings, outputs, errors | `backend/shared/jobs.py`; `backend/tests/test_jobs.py` (in the 90 passing tests); live jobs reached COMPLETED | Completed (code + local tests + live) |
| Results / downloads | Presigned GET downloads; original vs processed sizes and savings; Media Library page with real photo previews + per-file local downloads | `backend/functions/upload/api.py` (`/jobs/{id}/download`); `frontend/src/pages/MediaLibrary.tsx` | Completed (code); live download of the latest frontend build pending redeploy |
| Frontend (all 9 pages) | Landing, Login, Register, Dashboard, Upload, Jobs, Library, Analytics, Monitoring, Settings; light/dark mode; real 14-day upload trend; Monitoring via `GET /stats/system`; MP4/WebM video format choice | `frontend/src/pages/`; `npm run build` exit 0; vitest 10/10 | Completed (code + build + tests); trend/monitoring live once redeployed with the latest code |
| Unit tests | pytest: validation, processing, jobs, API, handler (moto mocks) | 90 passed (71 backend + 19 top-level) — re-run locally 2026-12-08; earlier log `FINAL_DELIVERY/testing_evidence/pytest-combined-2026-12-07.log` | Completed |
| Security tests | Auth, cross-user access, MIME, oversize, traversal | `tests/security/test_security.py` (in the 90 passing tests) | Completed (local) |
| README / handover | Root `README.md`; `FINAL_DELIVERY/HANDOVER_SUMMARY.md`; ZIP archive | This file; ZIP verified (see handover summary) | Completed |

## Summary counts

- Completed: 22 rows (including live deployment, live login, live image processing and live job tracking)
- Partially Completed: 4 rows (load test, CloudWatch dashboard, alarms, video-on-AWS layer)
- Blocked: 0 rows

## Remaining manual actions (in order)

1. Build and publish the FFmpeg Lambda layer in CloudShell, set `FfmpegLayerArn`, redeploy (deployment guide §6).
2. Re-upload the two videos (`Video Project 3.mp4`, `Elvator.mp4`) and confirm COMPLETED.
3. Rebuild the frontend, sync to S3, invalidate CloudFront (trend + Monitoring + video format go live).
4. Run `tests/integration/INTEGRATION_CHECKLIST.md` and tick each item only with observed evidence.
5. Run the approved 20-job Locust plan; record real numbers; add the graphs/screenshots to `docs/screenshots/` and `FINAL_DELIVERY/testing_evidence/`.
6. Verify both CloudWatch alarms (corrupt `.jpg` test) and capture the dashboard screenshot.
7. Fill in the academic year on the report cover page (and refresh the presentation, which predates deployment).
8. Do **not** tear down before grading; teardown needs explicit team confirmation.
