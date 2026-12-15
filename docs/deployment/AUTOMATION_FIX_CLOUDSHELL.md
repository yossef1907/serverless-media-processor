# Automation fix — prepared CloudShell sequence (NOT executed)

> **Status: PREPARED, not executed.** Nothing in this document has been run.
> Deployment is still **manual from AWS CloudShell**. GitHub Actions OIDC
> (`sts:AssumeRoleWithWebIdentity`) still fails and the cause is **unproven**.
> Automation is **not fixed yet**. This file is the exact ready-to-paste
> sequence to diagnose/fix it, one command at a time, plus the manual
> fallback that is known to work.
>
> Fixed facts used below: repo `yossef1907/serverless-media-processor`,
> branch `main`, region `eu-north-1`, stack `smp-media-processor`,
> SAM only (no Terraform), no long-lived AWS keys.

## What the repo review found (read-only, no AWS calls)

- `.github/workflows/deploy.yml`
  - `permissions: id-token: write, contents: read` — present and the YAML parses.
  - No `environment:` on the deploy job (correct — an environment would change
    the OIDC `sub` claim; the file itself warns about this).
  - Role comes from secret `AWS_DEPLOY_ROLE_ARN`; audience defaults to
    `sts.amazonaws.com` in `aws-actions/configure-aws-credentials@v4`.
  - `AWS_REGION` / `STACK_NAME` variables have safe defaults
    (`eu-north-1` / `smp-media-processor`).
  - **Gap 1 (critical): `FfmpegLayerArn` is never passed.** The template
    default is `""`, and `infrastructure/parameters/dev.json` also has it
    empty. An Actions deploy as-is would therefore **remove the FFmpeg layer**
    from the processor Lambda and break video processing. Fix in §5 below
    *before* letting Actions deploy.
  - **Gap 2:** if variable `ALLOWED_ORIGIN` is unset the workflow falls back
    to `http://localhost:5173` and would break production CORS. If
    `NOTIFICATION_EMAIL` is unset it passes an empty value, which disables
    the SNS alarm subscription (template condition `HasNotificationEmail`).
    Both variables must be set (§4).
  - Header comments are stale: they reference `.github/OIDC_SETUP.md`
    (does not exist) and `infrastructure/policies/deploy-role-policy.json`
    (split into `deploy-role-policy-core.json` +
    `deploy-role-policy-platform.json`). Cosmetic only.
- `.github/workflows/ci.yml` — no AWS credentials; backend tests
  (`backend/tests` only), SAM YAML parse + `cfn-lint`, frontend build + lint.
  It does not run the frontend test suite or the top-level `tests/`.
- `infrastructure/policies/github-oidc-trust-policy.json` — principal is the
  account OIDC provider; `aud` must equal `sts.amazonaws.com`
  (`StringEquals`); `sub` is `repo:yossef1907/serverless-media-processor:*`
  (`StringLike`, wildcard). Note: the header comment in
  `infrastructure/scripts/setup-github-oidc.sh` says the subject is pinned to
  `ref:refs/heads/main`, but the actual policy file is the wildcard above.
  The wildcard is broader than needed but cannot itself cause an
  `AssumeRoleWithWebIdentity` denial for this repo.
- Deploy policies: `deploy-role-policy-core.json` (14 statements) and
  `deploy-role-policy-platform.json` (12 statements), split because one
  managed policy is capped at 6,144 characters. No `AdministratorAccess`.
- `infrastructure/scripts/setup-github-oidc.sh` — **skips anything that
  already exists without updating it**: if the provider, a policy, or the
  role already exists with wrong audience/thumbprint/trust/policy content,
  re-running the script will *not* repair it. That is a plausible place for
  drift, but it is **not proven** to be the cause. §1–§3 check the live
  state directly instead of trusting the script.
- `infrastructure/parameters/dev.json` — `AllowedOrigin` is the live
  CloudFront URL and `NotificationEmail` is set, but `FfmpegLayerArn` is
  `""` in the repo copy. The live layer is
  `arn:aws:lambda:eu-north-1:820381491134:layer:ffmpeg:2`
  (ffmpeg-only; do not add ffprobe — size limit). Note `deploy.yml` does
  **not** read `dev.json`; only the manual `deploy.sh` does.

## How to use this document

Open AWS CloudShell in region **eu-north-1**, signed in as the account owner.
Paste **one command at a time**, read its output, and only continue when it
matches the "Expected" note. If anything differs, stop and use the fix
command given for that step — do not skip ahead. Never paste a secret value
into chat, a file, or a commit; the only secret involved is the GitHub
secret *name* `AWS_DEPLOY_ROLE_ARN` (§4).

---

## 0. Confirm identity and region

```bash
aws sts get-caller-identity
```

Expected: `"Account": "820381491134"`. If it is a different account, stop —
you are signed in to the wrong account.

```bash
aws configure get region
```

Expected: `eu-north-1`. If empty or different, every command below passes
`--region eu-north-1` explicitly where it matters (IAM is global, so IAM
commands have no region flag).

## 1. (a) Verify the OIDC provider exists, with correct audience/thumbprints

```bash
aws iam list-open-id-connect-providers
```

Expected: one entry ending in
`oidc-provider/token.actions.githubusercontent.com`. If the list is empty,
create it (then re-run the list command):

```bash
aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1
```

Then inspect it:

```bash
aws iam get-open-id-connect-provider --open-id-connect-provider-arn arn:aws:iam::820381491134:oidc-provider/token.actions.githubusercontent.com
```

Expected: `"Url": "token.actions.githubusercontent.com"`,
`"ClientIDList"` contains exactly `sts.amazonaws.com`, and
`"ThumbprintList"` contains `6938fd4d98bab03faadb97b34396831e3780aea1`
(the thumbprint already recorded in `setup-github-oidc.sh`; AWS also
validates the TLS chain itself).

If `sts.amazonaws.com` is missing from `ClientIDList`, add it:

```bash
aws iam add-client-id-to-open-id-connect-provider --open-id-connect-provider-arn arn:aws:iam::820381491134:oidc-provider/token.actions.githubusercontent.com --client-id sts.amazonaws.com
```

If the thumbprint above is missing, set the list (this replaces the list —
include any other thumbprint already shown that you still need):

```bash
aws iam update-open-id-connect-provider-thumbprint --open-id-connect-provider-arn arn:aws:iam::820381491134:oidc-provider/token.actions.githubusercontent.com --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1
```

## 2. (b) Verify the deploy role trust policy (subject/audience)

```bash
aws iam get-role --role-name smp-github-deploy-role --query "Role.AssumeRolePolicyDocument"
```

Expected: one `Allow` statement with
`Action: sts:AssumeRoleWithWebIdentity`, principal
`arn:aws:iam::820381491134:oidc-provider/token.actions.githubusercontent.com`,
condition `token.actions.githubusercontent.com:aud` = `sts.amazonaws.com`,
and condition `token.actions.githubusercontent.com:sub` matching
`repo:yossef1907/serverless-media-processor:*` (repo copy) — a tighter
`repo:yossef1907/serverless-media-processor:ref:refs/heads/main` is also
correct for push-to-main deploys, but then manual `workflow_dispatch` runs
from another ref would be denied.

If the role does not exist, or the trust document differs, write the repo
trust policy to a file first (one paste):

```bash
cat > /tmp/github-oidc-trust-policy.json <<'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::820381491134:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
        },
        "StringLike": {
          "token.actions.githubusercontent.com:sub": "repo:yossef1907/serverless-media-processor:*"
        }
      }
    }
  ]
}
EOF
```

If the role is missing, create it:

```bash
aws iam create-role --role-name smp-github-deploy-role --assume-role-policy-document file:///tmp/github-oidc-trust-policy.json
```

If the role exists but its trust document is wrong, replace the trust
document (this is the repair `setup-github-oidc.sh` does *not* do):

```bash
aws iam update-assume-role-policy --role-name smp-github-deploy-role --policy-document file:///tmp/github-oidc-trust-policy.json
```

Re-run the `get-role` command above and confirm the document now matches.

## 3. (c) Check the role policies are attached

```bash
aws iam list-attached-role-policies --role-name smp-github-deploy-role
```

Expected: both `smp-github-deploy-policy-core` and
`smp-github-deploy-policy-platform`. For each one missing, attach it
(one command each):

```bash
aws iam attach-role-policy --role-name smp-github-deploy-role --policy-arn arn:aws:iam::820381491134:policy/smp-github-deploy-policy-core
```

```bash
aws iam attach-role-policy --role-name smp-github-deploy-role --policy-arn arn:aws:iam::820381491134:policy/smp-github-deploy-policy-platform
```

If an attach fails with `NoSuchEntity` (policy itself missing), create that
policy from the repo file — this needs the repo checked out in CloudShell
(§6, first commands), then, one at a time:

```bash
aws iam create-policy --policy-name smp-github-deploy-policy-core --policy-document file://infrastructure/policies/deploy-role-policy-core.json
```

```bash
aws iam create-policy --policy-name smp-github-deploy-policy-platform --policy-document file://infrastructure/policies/deploy-role-policy-platform.json
```

Then re-run the two attach commands. (If a policy exists but its content
has drifted from the repo file, update it with
`aws iam create-policy-version --policy-arn <arn> --policy-document file://<repo-file> --set-as-default`;
compare first with `aws iam get-policy-version` — do not do this blindly.)

Also confirm there are no long-lived keys or extra inline policies on the
role (expected: empty lists):

```bash
aws iam list-role-policies --role-name smp-github-deploy-role
```

## 4. (d) Set the GitHub variables and secret

In GitHub: repo `yossef1907/serverless-media-processor` →
**Settings → Secrets and variables → Actions**.

Variables (tab "Variables") — set all four; the last two have no safe
default in the workflow (see Gap 2 above):

| Variable | Value |
|---|---|
| `AWS_REGION` | `eu-north-1` |
| `STACK_NAME` | `smp-media-processor` |
| `NOTIFICATION_EMAIL` | the alarm notification email already recorded in `infrastructure/parameters/dev.json` |
| `ALLOWED_ORIGIN` | `https://drj4egdbpz7ev.cloudfront.net` |
| `FFMPEG_LAYER_ARN` | `arn:aws:lambda:eu-north-1:820381491134:layer:ffmpeg:2` (needed by the §5 workflow fix) |

Secret (tab "Secrets") — name only here; its value is the role ARN already
documented in `deploy.yml` / `setup-github-oidc.sh`, entered directly in
the GitHub UI, never in chat or a commit:

| Secret | Value |
|---|---|
| `AWS_DEPLOY_ROLE_ARN` | the `smp-github-deploy-role` ARN from §2 |

Check for typos: a wrong secret *name* or a role ARN from another account
produces the same `AssumeRoleWithWebIdentity` failure. There must be no
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` secrets — OIDC only.

## 5. (e) Ensure `FfmpegLayerArn` is set for deploy

First confirm what the live stack currently has (read-only):

```bash
aws cloudformation describe-stacks --stack-name smp-media-processor --region eu-north-1 --query "Stacks[0].Parameters"
```

Expected: `FfmpegLayerArn` =
`arn:aws:lambda:eu-north-1:820381491134:layer:ffmpeg:2`,
`AllowedOrigin` = `https://drj4egdbpz7ev.cloudfront.net`,
`Environment` = `dev`, and `NotificationEmail` set. Whatever this prints
is the truth to preserve — any deploy that omits a parameter resets it to
the template default.

For GitHub Actions, `deploy.yml` must pass the layer explicitly. Prepared
patch (not yet applied — apply, review, and commit it as its own change,
then the next push to `main` is the first real automation test):

```diff
             --parameter-overrides \
               Environment="$ENVIRONMENT" \
               AllowedOrigin="$ALLOWED_ORIGIN" \
-              NotificationEmail="${{ vars.NOTIFICATION_EMAIL }}"
+              NotificationEmail="${{ vars.NOTIFICATION_EMAIL }}" \
+              FfmpegLayerArn="${{ vars.FFMPEG_LAYER_ARN }}"
```

Until that patch is in and `FFMPEG_LAYER_ARN` is set (§4), do **not** rely
on an Actions deploy — it would strip the FFmpeg layer. The manual
fallback in §6 already passes the parameter explicitly.

## 6. (f) Manual deploy fallback (known-good path, CloudShell)

Use this whenever automation is unavailable. One command at a time.

Get/update the code (skip the clone if the folder already exists):

```bash
git clone https://github.com/yossef1907/serverless-media-processor.git
```

```bash
cd serverless-media-processor
```

```bash
git pull
```

```bash
sam --version
```

Expected: a SAM CLI version prints. (CloudShell normally provides it; if
not, stop and install it per the deployment guide — do not improvise.)

Build:

```bash
sam build --template-file infrastructure/template.yaml
```

Deploy — every parameter that must survive is passed explicitly,
including the FFmpeg layer (replace the email placeholder with the value
from `infrastructure/parameters/dev.json`):

```bash
sam deploy --stack-name smp-media-processor --region eu-north-1 --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --resolve-s3 --parameter-overrides Environment=dev AllowedOrigin=https://drj4egdbpz7ev.cloudfront.net NotificationEmail=<notification-email-from-dev.json> FfmpegLayerArn=arn:aws:lambda:eu-north-1:820381491134:layer:ffmpeg:2
```

Review the changeset SAM prints before confirming. If it proposes removing
the Lambda layer, changing bucket names, or replacing the Cognito user
pool, **stop** — a parameter above does not match the live stack (§5).

Read the outputs (needed for the frontend build):

```bash
aws cloudformation describe-stacks --stack-name smp-media-processor --region eu-north-1 --query "Stacks[0].Outputs[*].[OutputKey,OutputValue]" --output table
```

Build the frontend with the real output values (one export at a time;
values come from the table above — `ApiUrl`, `UserPoolId`,
`UserPoolClientId`, `FrontendUrl`):

```bash
cd frontend
```

```bash
export VITE_API_URL=<ApiUrl output>
```

```bash
export VITE_COGNITO_USER_POOL_ID=<UserPoolId output>
```

```bash
export VITE_COGNITO_CLIENT_ID=<UserPoolClientId output>
```

```bash
export VITE_REGION=eu-north-1
```

```bash
export VITE_FRONTEND_URL=https://drj4egdbpz7ev.cloudfront.net
```

```bash
npm ci
```

```bash
npm run build
```

Sync to the documented frontend bucket and invalidate CloudFront:

```bash
aws s3 sync dist s3://smp-media-processor-frontendbucket-paebah6a3xr7 --delete
```

```bash
aws cloudfront create-invalidation --distribution-id E3KJSXN1QVY56J --paths "/*"
```

## 7. (g) Verify success

Stack state (expected: `UPDATE_COMPLETE` or `CREATE_COMPLETE`):

```bash
aws cloudformation describe-stacks --stack-name smp-media-processor --region eu-north-1 --query "Stacks[0].StackStatus" --output text
```

Parameters preserved, especially the FFmpeg layer (same command as §5):

```bash
aws cloudformation describe-stacks --stack-name smp-media-processor --region eu-north-1 --query "Stacks[0].Parameters"
```

Frontend serves over HTTPS (expected: `HTTP/2 200`):

```bash
curl -I https://drj4egdbpz7ev.cloudfront.net
```

Then in the browser: hard-refresh the site, log in, upload one small image
and confirm the job reaches `COMPLETED` with downloadable outputs; upload
one short video (within 50 MB / 60 s) and confirm it also completes — that
proves the FFmpeg layer survived the deploy. Check the Conversion Center
still shows 317 total / 205 supported / 105 `needs_engine` / 7 `planned`.

For the automation path specifically: after §1–§5 are done and the §5
patch is committed, push to `main` (or run **Actions → Deploy → Run
workflow**) and watch the "Configure AWS credentials (OIDC)" step. Only a
green run of that step — followed by a green deploy that preserves the
parameters above — counts as automation fixed. Until then, deployment
remains manual and this document remains a prepared plan, not a result.
