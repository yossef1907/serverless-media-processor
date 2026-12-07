# Manual integration checklist (live AWS — run AFTER deployment)

The mocked integration tests in `test_api_mocked.py` run in CI without
AWS. This checklist is the **live** verification to run once, against
the deployed stack, before the university demo. Tick each item only
with observed evidence (URL, job id, screenshot). Do not mark items
complete from the mocked tests alone.

## Prerequisites
- [ ] Stack deployed (`deploy.sh` finished, outputs noted)
- [ ] Frontend synced to the frontend bucket, CloudFront URL loads over HTTPS
- [ ] A Cognito test user exists (created in the hosted UI / console)

## 1. Authentication
- [ ] Register a new user in the app; confirmation email received
- [ ] Log in; dashboard loads; log out; protected routes redirect to login

## 2. Upload -> process -> download (image)
- [ ] Upload a JPG (~1 MB) with sizes thumbnail+medium+large, format WebP, quality 80
- [ ] Job appears as UPLOADED/PENDING, then PROCESSING, then COMPLETED
- [ ] DynamoDB item shows outputs (3 files), processedSizeBytes, durationMs
- [ ] Processed files exist in the processed bucket under `processed/<userId>/<jobId>/`
- [ ] Download links work; thumbnails are 300 px max-dim, medium 800 px

## 3. Batch upload
- [ ] Upload 5 images at once; 5 jobs created; SQS queue drains to 0
- [ ] CloudWatch shows concurrent Lambda executions > 1

## 4. Video (bounded)
- [ ] Upload a short MP4 (< 50 MB, < 60 s); thumbnail + compressed.mp4 produced
- [ ] Upload a > 60 s video (or > 50 MB) — job ends FAILED with a clear message

## 5. Failure handling
- [ ] Upload a corrupt `.jpg` (rename a .txt) — job FAILED with error message
- [ ] Retry the failed job from the Jobs page — status goes RETRYING -> PENDING
- [ ] Check the DLQ is empty after normal operation

## 6. Security spot-checks
- [ ] API call without Authorization header -> 401
- [ ] User A cannot GET user B's job id -> 404
- [ ] Direct S3 URL of another user's object is denied (no public access)
- [ ] `.exe` upload rejected by the API with 400

## 7. Monitoring
- [ ] CloudWatch dashboard shows Lambda invocations/errors, SQS depth
- [ ] Trigger the processor-errors alarm safely (upload a corrupt file)
      and confirm it enters ALARM state, then returns to OK
- [ ] Billing console shows spend within Free Tier / $5 budget alert armed

## 8. Load test (approved, conservative)
- [ ] Run the Locust plan (20 jobs max) per `tests/performance/locustfile.py`
- [ ] Record: total/failed requests, avg + p95 latency, Lambda
      invocations, peak concurrent executions, queue drain time
- [ ] Paste the Locust output + CloudWatch screenshots into
      `docs/screenshots/` and the report — with the real numbers only
