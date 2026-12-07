# Monthly Cost Estimate — Serverless Media Processor

**Region:** eu-central-1 (Frankfurt)
**Date of estimate:** 7 December 2026
**Calculator:** https://calculator.aws/ — build the same workload there and verify
every price before presenting. AWS prices change; this estimate uses AWS list prices
for eu-central-1 as understood at the time of writing.

## Assumptions (state these whenever you quote the total)

| Assumption | Value |
|---|---|
| Monthly uploads | 1,000 |
| Average image size | 2 MB |
| API requests | ~3,000 / month (uploads + job polling + stats) |
| Processor Lambda invocations | 1,000 / month, average 2 s at 512 MB (~1,000 GB-s) |
| API Lambda invocations | ~3,000 / month, short-lived |
| Storage | ~5 GB total (originals + processed outputs, retained ~1 month) |
| CloudFront egress | ~5 GB / month |
| SQS requests | ~1,000 / month |
| DynamoDB | ~1,000 writes, ~5,000 reads / month, < 1 GB stored |
| Cognito monthly active users | < 50,000 |
| CloudWatch | 1 dashboard, 2 alarms, ~0.5 GB log ingestion / month |

No promotional or student credits are assumed — **none were verified** in this
environment. If the team has student credits, they offset the bill below, but do
not assume them until the AWS Billing console confirms them.

## Estimate

| Service | Monthly usage | Free Tier allowance (first 12 mo where applicable) | Estimated cost within Free Tier | Estimated cost after Free Tier |
|---|---|---|---|---|
| Amazon S3 | 5 GB stored; 1,000 PUT; 5,000 GET | 5 GB storage; 2,000 PUT; 20,000 GET | $0.00 | ~$0.13 |
| AWS Lambda | 4,000 requests; ~1,000 GB-s | 1 M requests; 400,000 GB-s / mo | $0.00 | ~$0.02 |
| Amazon SQS | 1,000 requests | 1 M requests / mo | $0.00 | ~$0.00 |
| Amazon DynamoDB (on-demand) | 1,000 writes; 5,000 reads; < 1 GB | 25 GB storage; on-demand free tier | $0.00 | ~$0.00 |
| Amazon API Gateway (REST) | 3,000 requests | 1 M calls / mo (12 mo) | $0.00 | ~$0.01 |
| Amazon CloudFront | 5 GB egress; ~5,000 requests | 1 TB egress; 10 M requests / mo (12 mo) | $0.00 | ~$0.43 |
| Amazon Cognito | < 50,000 MAU | 50,000 MAU | $0.00 | $0.00 |
| Amazon CloudWatch | 1 dashboard; 2 alarms; ~0.5 GB logs | 10 alarms; logs not free beyond a small allowance | ~$3.20 | ~$3.20 |
| AWS Budgets / SNS | 1 budget; 1 topic | Budgets free for the first budgets; SNS topic free at this volume | $0.00 | $0.00 |
| **Total** | **1,000 uploads / mo** | | **~$3.20 / mo** | **~$3.80 / mo** |

## Why the Free Tier total is not $0.00

CloudWatch dashboards cost $3.00 per dashboard per month and alarms $0.10 per
alarm per month, and neither is covered by the Free Tier. That is the whole
$3.20 in the "within Free Tier" column. This is an honest detail that many
estimates omit; the dashboard can be deleted after the demonstration (saving
$3.00/month) and monitoring can rely on alarms and logs alone.

## Budget guardrail

The SAM template creates an AWS Budget of **$5.00/month** with alerts at 80% of
actual spend and 100% of forecast spend, delivered to the SNS alerts topic.
**A budget alert is not a hard spending cap** — it only notifies. At the assumed
workload the estimated bill (~$3.20–$3.80) sits inside the $5 budget with headroom.
At 10× the workload the total would still be only a few dollars, because the
dominant cost is the fixed dashboard, not per-request usage.

## Cost optimisation (applied in this design)

- No always-on resources: Lambda, API Gateway and SQS bill only when used.
- No NAT Gateway, no EC2, no MediaConvert — the three most common accidental
  costs are absent by design.
- Direct-to-S3 uploads: large files never transit the API.
- Reserved concurrency 10 caps runaway processing cost.
- Upload limits (images 10 MB, video 50 MB / 60 s) bound the largest single job.
- S3 lifecycle rules expire temporary files (30 days) and old originals (90 days,
  optional); the cleanup Lambda defaults to dry-run.
- Processor memory/timeout are parameters that can be tuned down after measuring
  real durations.

## What is NOT in this estimate

- The one-off cost of a load test (small, but non-zero — run only the approved
  20-job plan, with team approval).
- Data transfer out beyond CloudFront (negligible at this workload).
- Any cost of the FFmpeg Lambda layer (free if built from a public layer; only
  the Lambda execution time is billed, already counted above).
- Taxes, which vary by account.

## How to verify

1. Open https://calculator.aws/ and create an estimate with the assumptions above.
2. After deployment, open the AWS Billing console and Cost Explorer and compare
   actual spend against this table for the first week.
3. Confirm Free Tier eligibility / remaining student credits in the Billing console
   before the demonstration — do not assume credits exist.
