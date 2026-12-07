# GitHub Actions OIDC Setup — Serverless Media Processor

**Status: NOT deployed. Nothing in this guide creates AWS resources or
spends money. It is the exact manual setup the account owner does once,
in the AWS console, before the first push to `main`.**

## 1. Repository identity — read this first

| Item | Value |
|---|---|
| Repository name | `serverless-media-processor` |
| Deployment branch | `main` |
| Stack name | `smp-media-processor` |
| AWS Region | `eu-north-1` |
| IaC | AWS SAM only (`infrastructure/template.yaml`) — **no Terraform** |
| GitHub owner | `yossef1907` |
| Repository URL | `https://github.com/yossef1907/serverless-media-processor` |
| AWS account ID | `820381491134` |
| Deploy role (suggested name) | `smp-github-deploy-role` |
| Deploy role ARN (once created) | `arn:aws:iam::820381491134:role/smp-github-deploy-role` |

Owner and account ID were supplied by Yossef on 2026-12-07 and are
already filled into the trust policy and deploy policy below — no
placeholders remain in those files. The trust policy will only accept
runs from
`repo:yossef1907/serverless-media-processor:ref:refs/heads/main`.

## 2. What the workflow does (`.github/workflows/deploy.yml`)

- Trigger: push to `main`, or manual `workflow_dispatch` (dev/staging/prod).
- Permissions (top of the file, exactly as required):
  ```yaml
  permissions:
    id-token: write
    contents: read
  ```
- Auth: `aws-actions/configure-aws-credentials@v4` with
  `role-to-assume: ${{ secrets.AWS_DEPLOY_ROLE_ARN }}`.
  Identity provider: `token.actions.githubusercontent.com`,
  audience: `sts.amazonaws.com`. **No permanent AWS access keys,
  no hardcoded credentials, no secrets in the repo.**
- Steps: backend tests → `sam validate --lint` → `sam build`
  (Zip packaging — **no Docker**) → `sam deploy` → read stack outputs
  → build frontend with the real `ApiUrl` / `UserPoolId` /
  `UserPoolClientId` / `FrontendUrl` → `aws s3 sync` → CloudFront
  invalidation (`/*`).
- Rollback: a failed `sam deploy` rolls the CloudFormation changeset
  back automatically; re-run the workflow from the previous good
  commit to roll back the frontend.

## 3. AWS setup (do once, in the AWS console — ~10 minutes)

Faster alternative (same steps, same files, no console clicking): from a
terminal signed in to AWS account `820381491134`, run
`bash infrastructure/scripts/setup-github-oidc.sh` — it verifies the
account first, skips anything already created, and prints the role ARN.
Use `--print-only` to review the exact AWS CLI commands before running
them. The console steps below do exactly the same thing.

### Step 1 — Create the OIDC identity provider
IAM → Identity providers → Add provider → OpenID Connect:
- Provider URL: `https://token.actions.githubusercontent.com`
- Audience: `sts.amazonaws.com`

If the provider already exists, skip this step.

### Step 2 — Create the deploy role
IAM → Roles → Create role → Web identity →
Identity provider: `token.actions.githubusercontent.com`,
Audience: `sts.amazonaws.com`.

Trust policy — use
`infrastructure/policies/github-oidc-trust-policy.json` as-is (owner
and account ID already filled in). Name the role
`smp-github-deploy-role`. The `sub` condition pins the role to the
`main` branch of this one repository only.

Do **not** attach `AdministratorAccess` or any AWS managed deploy
policy.

### Step 3 — Attach the least-privilege policies
Create two customer-managed policies — AWS caps one managed policy
at 6,144 characters, and the combined policy exceeded that quota —
from `infrastructure/policies/deploy-role-policy-core.json`
(CloudFormation, S3, IAM, Lambda, API Gateway, SQS, DynamoDB) and
`infrastructure/policies/deploy-role-policy-platform.json`
(Cognito, CloudFront, CloudWatch, SNS, EventBridge, STS) — account
ID already filled in, and attach both to the role created in Step 2.

That policy was derived from the actual SAM template
(infrastructure/template.yaml, 21 resources) — see §4. It allows
only the actions CloudFormation/SAM need to create, update and delete
this one stack (`smp-media-processor`, `eu-north-1`), plus the
frontend `s3 sync` and CloudFront invalidation the workflow runs.
If you change `STACK_NAME`, update every `smp-media-processor-*`
resource prefix in the policy to match the new stack name.

### Step 4 — GitHub repository settings
Create the GitHub repository (see §5), then in
Settings → Secrets and variables → Actions:
- Secret: `AWS_DEPLOY_ROLE_ARN` =
  `arn:aws:iam::820381491134:role/smp-github-deploy-role`
- Variable: `AWS_REGION` = `eu-north-1`
- Variable: `STACK_NAME` = `smp-media-processor`
- Variable: `ALLOWED_ORIGIN` = `http://localhost:5173` for the
  first deploy. After the first deploy, set it to the `FrontendUrl`
  CloudFront URL from the stack outputs and push again (or re-run
  the workflow) so CORS points at the live site.

### Step 5 — Deploy (only after Steps 1–4)
Push to `main`. Watch Actions → Deploy. On success the workflow
prints the public CloudFront URL and the API URL. Verify with
`docs/deployment/DEPLOYMENT_GUIDE.md` steps 4–8 before the demo.
Do not treat any URL as live until that verification passes.

## 4. AWS services and IAM actions required by the deployment

Derived from `infrastructure/template.yaml`. Full list (146 unique actions, 26 statements) is split across `deploy-role-policy-core.json` (14 statements) and `deploy-role-policy-platform.json` (12 statements); summary:

| AWS service | Why the deploy role needs it | Key actions |
|---|---|---|
| CloudFormation | `sam deploy` creates/updates the stack | Create/Update/DeleteStack, Create/ExecuteChangeSet, DescribeStacks/Events/Resources, GetTemplateSummary, ValidateTemplate |
| S3 | SAM artifact bucket (`--resolve-s3`), 3 stack buckets, frontend `s3 sync` | Create/DeleteBucket, Get/Put/DeleteObject, PutBucketPolicy/Encryption/Versioning/Lifecycle/Cors/Notification/PublicAccessBlock, ListBucket |
| IAM | SAM creates the 3 Lambda execution roles | Create/DeleteRole, Put/DeleteRolePolicy, Attach/DetachRolePolicy (only `AWSLambdaBasicExecutionRole`), PassRole, TagRole |
| Lambda | 3 Zip functions (api, processor, cleanup) | Create/DeleteFunction, UpdateFunctionCode/Configuration, Add/RemovePermission, PublishVersion, PutFunctionConcurrency |
| API Gateway | REST API + Cognito authorizer + 6 routes | GET/POST/PUT/PATCH/DELETE on `/restapis/*` |
| SQS | Processing queue + DLQ + queue policy | Create/DeleteQueue, Get/SetQueueAttributes, Add/RemovePermission, TagQueue |
| DynamoDB | Jobs table (PAY_PER_REQUEST, GSI, PITR) | Create/Delete/Describe/UpdateTable, Describe/UpdateContinuousBackups, TagResource |
| Cognito IdP | User pool + app client | Create/Delete/Describe/UpdateUserPool, Create/Delete/Describe/UpdateUserPoolClient |
| CloudFront | Distribution + OAC + invalidation | Create/Delete/Get/UpdateDistribution, Create/Delete/Get/UpdateOriginAccessControl, CreateInvalidation |
| CloudWatch Logs | Lambda log groups | Create/DeleteLogGroup, PutRetentionPolicy |
| CloudWatch | Dashboard + 2 alarms | Put/Delete/GetDashboard, Put/DeleteMetricAlarm, DescribeAlarms |
| SNS | Alerts topic + email subscription | Create/DeleteTopic, Get/SetTopicAttributes, Subscribe/Unsubscribe |
| EventBridge | Daily cleanup schedule rule | Put/DeleteRule, Put/RemoveTargets, DescribeRule |
| STS | Identity check | GetCallerIdentity |

Explicitly **not** included: `AdministratorAccess`, `iam:*`,
`s3:*`, `ec2:*`, `rds:*`, MediaConvert, NAT Gateway, or any
`*:*` wildcard action. The few `Resource: "*"` entries are only
for list/describe actions that AWS does not allow scoping
(`ValidateTemplate`, `ListStacks`, `ListQueues`, `ListTables`,
`ListUserPools`, `ListDistributions`, `ListTopics`,
`DescribeLogGroups`, `ListDashboards`, `DescribeAlarms`,
`ListFunctions`, `ListAllMyBuckets`, `GetCallerIdentity`).

## 5. Publishing the repository to GitHub

From the project root (git is initialised locally; the remote is
already set to `https://github.com/yossef1907/serverless-media-processor.git`):

```bash
git status            # clean tree expected (see .gitignore)
git log --oneline     # 3 commits on main
# Create the EMPTY repo on GitHub first (no README/license — the
# repo already has them), then push (needs your GitHub sign-in):
git push -u origin main
```

What is / is not committed:
- Committed: source, SAM template, workflows, policies, docs, tests,
  `.env.example` files (placeholders only).
- Never committed: `.env`, `*.pem`, `*.key`, credentials, `node_modules/`,
  `frontend/dist/`, `.aws-sam/`, `__pycache__/`, `FINAL_DELIVERY/`
  (build output — the ZIP is regenerated, not versioned).
- No Terraform files exist in this repository.

## 6. If the first deploy fails with AccessDenied

1. Copy the exact denied action + resource ARN from the Actions log.
2. Check it against `deploy-role-policy-core.json` /
   `deploy-role-policy-platform.json` — is the resource
   outside `smp-media-processor-*` / `eu-north-1` / your account?
   If so, the stack name, region or account placeholder is wrong;
   fix the placeholder, do not widen the policy to `*`.
3. If the action is genuinely required by SAM/CloudFormation for
   this template and missing, add that one action, scoped to the
   same resource prefix, and note it in the policy header.
4. Never fix a denial by attaching `AdministratorAccess`.
5. `Could not assume role with OIDC: Not authorized to perform
   sts:AssumeRoleWithWebIdentity` with a correct role ARN and
   secret usually means the token's `sub` claim does not match
   the trust policy. Jobs that use a GitHub `environment:` get
   `sub = repo:<owner>/<repo>:environment:<name>` instead of
   `repo:<owner>/<repo>:ref:refs/heads/main`. This workflow
   deliberately has no `environment:` on the deploy job for
   exactly that reason — do not add one without also updating
   `github-oidc-trust-policy.json` (and the role in AWS) to
   allow the environment sub.
