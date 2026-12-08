# Deployment Guide — Serverless Media Processor

> **Status (2026-12-07): NOT YET DEPLOYED.** No AWS account credentials
> are connected in this environment (see `PROJECT_STATUS.md`). Everything
> below is ready to run; the only missing input is AWS access. Do not
> treat any URL in this guide as live until you have completed the
> verification steps and pasted the real outputs in.

## 0. What you need

- An AWS account (Free Tier eligible, or student credits). Region:
  **eu-north-1 (Stockholm)** — the project account's assigned Region
  is the cheaper alternative if you redeploy.
- AWS CLI v2 + SAM CLI installed locally (or use the GitHub Actions path).
- A short, **lowercase** stack name (it becomes part of S3 bucket names,
  e.g. `smp-team1`). Bucket names are derived from it; keep it under
  ~20 characters.
- The frontend built (owned by the frontend agent): `frontend/dist/`.

## 1. Connect AWS (one of the two)

**Option A — local deploy (simplest for the demo):**

```bash
aws configure            # paste Access Key ID + Secret (never commit them)
aws sts get-caller-identity   # must print your Account ID — no secrets shown
```

**Option B — GitHub Actions OIDC (recommended, no long-lived keys):**

1. In AWS IAM, create an OIDC identity provider for
   `token.actions.githubusercontent.com` (audience `sts.amazonaws.com`).
2. Create a role named `smp-github-deploy-role` with the trust policy
   in `infrastructure/policies/github-oidc-trust-policy.json`
   (`repo:yossef1907/serverless-media-processor:ref:refs/heads/main`)
   and attach the least-privilege policy in
   `infrastructure/policies/deploy-role-policy.json`
   (owner `yossef1907` and account `820381491134` already filled in).
3. In the GitHub repo, add secret `AWS_DEPLOY_ROLE_ARN` =
   `arn:aws:iam::820381491134:role/smp-github-deploy-role`
   and variables `AWS_REGION=eu-north-1`,
   `STACK_NAME=smp-media-processor`, `ALLOWED_ORIGIN=<CloudFront URL
   after first deploy>`.
4. Push to `main` — `.github/workflows/deploy.yml` runs tests, then
   `sam deploy`, then syncs the frontend.

## 2. Check costs first

No template budget is created (removed at the team's request). Before
deploying, open the AWS Billing console / AWS Settings and confirm Free
Tier eligibility and your spend limit. The architecture avoids NAT
Gateways, EC2 and MediaConvert entirely; expected Free Tier usage is
documented in the report's cost section.

## 3. Deploy the stack

```bash
STACK_NAME=smp-team1 ./infrastructure/scripts/deploy.sh dev
```

The script asks for confirmation after the cost reminder, then runs
`sam build` and `sam deploy --guided` (first run). Answer the guided
prompts:

- `Stack Name`: `smp-team1` (lowercase, short)
- `AWS Region`: `eu-north-1`
- `Parameter Environment`: `dev`
- `Parameter AllowedOrigin`: `http://localhost:5173` for the first
  deploy (you will update it to the CloudFront URL in step 5 and
  redeploy)
- Confirm changeset creation; allow SAM to create IAM roles
  (`CAPABILITY_IAM`).

Note the stack outputs: `FrontendUrl`, `ApiUrl`, `UserPoolId`,
`UserPoolClientId`, bucket names, `JobsTable`, `ProcessingQueueUrl`.

## 4. Verify the infrastructure (no frontend yet)

```bash
aws cloudformation describe-stacks --stack-name smp-team1 \
  --query 'Stacks[0].StackStatus' --output text   # expect CREATE_COMPLETE
aws sqs get-queue-attributes --queue-url <ProcessingQueueUrl> \
  --attribute-names ApproximateNumberOfMessages
aws dynamodb describe-table --table-name smp-team1-jobs-dev \
  --query 'Table.TableStatus' --output text       # expect ACTIVE
```

## 5. Deploy the frontend + point CORS at CloudFront

```bash
cd frontend && npm ci && npm run build
aws s3 sync dist s3://<FrontendBucket> --delete
# In the AWS console or by redeploying with a parameter override:
#   AllowedOrigin = https://<CloudFront domain from FrontendUrl>
sam deploy --stack-name smp-team1 --region eu-north-1 \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
  --parameter-overrides Environment=dev \
    AllowedOrigin=https://<cloudfront-domain>.cloudfront.net
```

Wait for CloudFront propagation (a few minutes), then open the
`FrontendUrl` in a browser — the landing page must load over HTTPS.

## 6. Video processing: ffmpeg Lambda layer (optional but required for video)

The processing Lambda needs the `ffmpeg` binary. Image-only
processing works without this step. Without the layer, a video job
does not hang any more — the processor marks it FAILED with
"Video processing needs ffmpeg … attach the FFmpeg Lambda
layer", and a job that was already stuck at PROCESSING is reprocessed
if it is redelivered more than 10 minutes after it started.

**The layer must contain `ffmpeg` only — not `ffprobe`.** Lambda caps
function code + layers at 250 MB unzipped. The processor package is
~145 MB and the full ffmpeg+ffprobe static build is ~150 MB, so
together they are ~301 MB and the deploy fails with
"Function code combined with layers exceeds the maximum allowed size
of 262144000 bytes" (seen live 2026-12-08, stack rolled back).
Metadata probing uses `ffmpeg -i` instead, which prints the same
duration / dimensions / codec. Direct `publish-layer-version` also
fails for this zip (70 MB request limit, base64-inflated), so publish
from S3.

Build and publish the layer from CloudShell (static ffmpeg build,
x86_64, includes H.264, VP9 and Opus, so both MP4 and WebM work),
then wire its ARN into the stack:

```bash
cd /tmp && mkdir -p ffmpeg-layer/bin
curl -sL https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz -o ffmpeg.tar.xz
tar -xf ffmpeg.tar.xz
cp ffmpeg-*-amd64-static/ffmpeg ffmpeg-layer/bin/
cd ffmpeg-layer && zip -r ../ffmpeg-layer.zip bin && cd ..
aws s3 cp /tmp/ffmpeg-layer.zip s3://smp-media-processor-original-dev/layers/ffmpeg-layer.zip --region eu-north-1
LAYER_ARN=$(aws lambda publish-layer-version --layer-name ffmpeg \
  --content S3Bucket=smp-media-processor-original-dev,S3Key=layers/ffmpeg-layer.zip \
  --compatible-runtimes python3.12 \
  --region eu-north-1 --query 'LayerVersionArn' --output text)
echo "Layer: $LAYER_ARN"
```

Then set it as the `FfmpegLayerArn` parameter (in
`infrastructure/parameters/dev.json`, or pass it to `sam deploy`
with `--parameter-overrides FfmpegLayerArn=<arn>`) and redeploy —
the template attaches it to the processor Lambda. A later
`sam deploy` keeps the layer because the ARN now lives in the
stack parameters; do not attach it only in the console, or the
next deploy will drop it.

If you skip this step, video jobs will fail with a clear error message
and image jobs are unaffected — document that limitation in the demo.

## 7. End-to-end verification (do this before the demo)

Follow `tests/integration/INTEGRATION_CHECKLIST.md` and tick each item
only with observed evidence: register a user, upload an image, watch
the job go `UPLOADED -> PENDING -> PROCESSING -> COMPLETED`, download
the outputs, upload a 5-file batch, check the CloudWatch dashboard
(`<stack>-monitoring-dev`) and confirm both alarms exist
(`<stack>-processor-errors-dev`, `<stack>-queue-backlog-dev`).

Trigger the processor-errors alarm safely by uploading a corrupt `.jpg`
— confirm it enters ALARM state in CloudWatch, then returns to OK.

## 8. Load test (approved, conservative only)

Only after step 7 passes, and only with the team's approval:

```bash
ID_TOKEN='<Cognito id token from a logged-in browser session>' \
API_URL='https://<api>.execute-api.eu-north-1.amazonaws.com/dev' \
  locust -f tests/performance/locustfile.py --headless -u 5 -r 1 --run-time 5m
```

The plan caps at **20 jobs**. Record the real numbers (total/failed
requests, avg + p95 latency, Lambda invocations, peak concurrency,
queue drain time) — never invent them.

## 9. Enable cleanup (optional, after the demo)

The cleanup Lambda is deployed in **dry-run mode**
(`CLEANUP_ENABLED=false`) — it only logs what it would delete. To
actually delete expired media (originals > 90 d, processed > 90 d,
tmp > 30 d), set `CLEANUP_ENABLED=true` in the template and redeploy.

## 10. Rollback

- **Failed `sam deploy`**: CloudFormation rolls the changeset back
  automatically; the previous stack version keeps serving.
- **Bad frontend sync**: re-run the deploy workflow from the previous
  good commit; the frontend bucket has versioning enabled.
- **Bad Lambda code**: redeploy the previous git commit; or in the
  console, use the function's Versions to point the alias back.

## 11. Teardown (only with explicit team confirmation)

```bash
STACK_NAME=smp-team1 ./infrastructure/scripts/teardown.sh
```

The script asks twice and never deletes bucket contents without a
typed `DELETE` confirmation. Do **not** tear down before grading.

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `sam deploy` fails: bucket name already exists | Pick a different, unique `STACK_NAME` (bucket names derive from it) |
| S3 event does not trigger processing | Check the queue policy + that the key starts with `uploads/` and ends with a supported suffix |
| Job stuck in PROCESSING | Check CloudWatch Logs for the processor; check the DLQ after 3 redeliveries |
| 403 from API | Cognito token expired or wrong User Pool; log in again |
| CORS error in browser | `AllowedOrigin` must exactly match the CloudFront URL; redeploy after changing it |
| Video job FAILED | ffmpeg layer missing (step 6) or file > 50 MB / 60 s |
