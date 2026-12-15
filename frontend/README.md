# Serverless Media Processor — Frontend

React + TypeScript + Vite + Tailwind SaaS dashboard for the Serverless Media Processor
(AWS: S3, Lambda, SQS, DynamoDB, Cognito, API Gateway, CloudFront, CloudWatch).

## Setup

```bash
cp .env.example .env.local   # fill in real deployment outputs — placeholders only in the repo
npm install
npm run dev                  # http://localhost:5173
npm run build                # production build (tsc + vite)
npm test                     # vitest — validation / formatting smoke tests
```

## Configuration (no hardcoded backend URL)

| Variable | Purpose |
|---|---|
| `VITE_API_URL` | API Gateway base URL, e.g. `https://<api-id>.execute-api.eu-north-1.amazonaws.com/prod` |
| `VITE_COGNITO_USER_POOL_ID` | Cognito User Pool ID |
| `VITE_COGNITO_CLIENT_ID` | Cognito User Pool app client ID |
| `VITE_REGION` | AWS region (`eu-north-1`) |
| `VITE_FRONTEND_URL` | Public frontend URL (CloudFront) |

When `VITE_API_URL` / Cognito values are absent, pages show a clear
"Backend not connected / Authentication not configured" state — no fake
data, no demo login, no fabricated URL.

## Pages

Landing, Login, Register, Dashboard, Upload Center (drag-drop batch,
presigned S3 PUT with progress, validation: images ≤10 MB, video ≤50 MB/60 s),
Jobs (filter/search/retry), Media Library (presigned downloads, original vs
processed size/savings), Analytics, Monitoring (real `GET /stats/system`
CloudWatch-backed data only — unavailable state if the API is missing),
Settings (profile, default preset/format/quality/watermark), Conversion
Center (`/convert` — 317 conversions: 205 supported, 105 `needs_engine`,
7 `planned`). That is 11 page components in `src/pages/`.

## Notes

- Auth: AWS Amplify v6 (`aws-amplify/auth`), JWT sent as `Bearer` on API calls.
- Uploads go directly to S3 via presigned PUT — large files never pass through the API.
- Light/dark mode toggle in the navbar; responsive layout with mobile bottom nav.
- Limits mirror `PROJECT_STATUS.md`: image 10 MB, video 50 MB / 60 s.
- Live backend deployed in eu-north-1 (manually from AWS CloudShell;
  GitHub Actions OIDC deploy is not working yet — see
  `../docs/deployment/AUTOMATION_FIX_CLOUDSHELL.md`).
