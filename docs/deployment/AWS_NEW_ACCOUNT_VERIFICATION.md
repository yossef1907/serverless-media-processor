# AWS new-experience verification — GitHub OIDC setup

Date: 2026-12-07
Account: 820381491134
Project: Serverless Media Processor (`yossef1907/serverless-media-processor`, branch `main`)
Script under review: `infrastructure/scripts/setup-github-oidc.sh`
Status: **DO NOT RUN the script yet. DO NOT activate Advanced Features. DO NOT upgrade yet.**

This note is documentary verification only. No AWS API call was made from
this environment (no AWS credentials are held here), and no AWS resource
was created, changed, or deleted while writing it.

## 0. Correction — live diagnostic, 2026-12-07 (read this first)

Yossef ran the read-only diagnostic in CloudShell:

```
aws sts get-caller-identity
→ Account 820381491134, assumed-role AccountFullAccessRole

aws iam list-open-id-connect-providers
→ {"OpenIDConnectProviderList": []}
```

Two corrections to the analysis below:

1. **Region is `eu-north-1` (Stockholm), not `eu-central-1`.** The
   template, deploy policy, workflows, scripts, and docs were all
   migrated to `eu-north-1` on 2026-12-07. Deploying to
   `eu-central-1` would likely have been denied by the managed
   `RegionFloor` SCP.
2. **The SCP-deny prediction for `iam:*Provider*` is now in doubt.**
   `aws iam list-open-id-connect-providers` **succeeded** and
   returned an empty list. If `DenyIAMRestrictedActions`
   (`iam:*Provider*`) applied to this caller, that list call should
   have been denied. It was not. The provider simply does not exist
   yet. The create call has **not** been run, so this is not proof
   that `CreateOpenIDConnectProvider` will succeed — but it is
   strong evidence that the OIDC path may work without activating
   Advanced Features. The next safe test is the single create
   command in §7 step 2a: if it is denied, nothing is created and
   Path A (manual deploy) remains the route; if it succeeds, the
   GitHub OIDC route is open and no activation or upgrade is needed.

In a traditional AWS account the script would work: creating an IAM OIDC
provider, a customer-managed policy, and a role is a free IAM operation
and needs no Support Plan. In the **new AWS experience (Sign up for AWS
(new), Builder ID / Projects)** that Yossef's account appears to be, the
script will almost certainly fail at step 1. AWS's own managed
Service Control Policy (SCP) for projects contains an explicit deny,
`DenyIAMRestrictedActions`, covering `iam:*Provider*` — which includes
`iam:CreateOpenIDConnectProvider`. An explicit SCP deny beats an
administrator identity policy, so neither the project owner's admin
access nor the CLI can override it. Upgrading to the Paid Plan alone
does **not** remove that deny (the Paid Plan SCP contains the same
statement). Removing or editing that SCP is only possible after
activating Advanced Features, and activation first requires the Paid
Plan upgrade and is irreversible.

The account-compatible way to get a live deployment for this university
project is therefore **manual deployment from CloudShell / a local
`aws login` session using the project owner's temporary credentials**
(Path A below). No OIDC role, no stored access keys, no activation,
no upgrade.

## 2. What "Feature unavailable — Activate advanced features" means

The new experience creates accounts with preconfigured defaults. AWS
says:

- "If you need fine-grained control over your users or role-based
  permissions, do not use Sign up for AWS (new)."
- "AWS provides you and your team members with administrator access to
  your projects. … You can create IAM roles and IAM users if necessary,
  but they can only be used for programmatic access, not console access."
- "When you use our new AWS experience, AWS manages the organization
  management policies including the resource control policies (RCPs)
  and the service control policies (SCPs). If you want to create your
  own, use Sign up for AWS (advanced)."

The IAM Policy Simulator showing "Feature unavailable" is the same
family of limitation: those console tools are gated behind Advanced
Features. It is **not** evidence that IAM itself, or the CLI, is
unavailable — it is evidence that this account type gates
fine-grained / custom identity management behind activation.

Sources: AWS, "Compare sign-up options" and "Activate advanced AWS
features" (docs.aws.amazon.com/accounts/latest/reference/).

## 3. Question 1 — Can the OIDC provider / role / policy be created via CLI without activating Advanced Features?

**Almost certainly no, for the OIDC provider. Probably yes, for the
role and policy on their own — but that does not help, because the
role is useless without the provider.**

Evidence:

1. AWS documents that an OIDC provider can be created "using the AWS
   Management Console, the AWS Command Line Interface, the Tools for
   Windows PowerShell, or the IAM API." That is true in general.
2. In the new experience, AWS publishes the managed SCPs applied to
   every project. In both the Free Tier SCP and the Paid Plan SCP
   there is a statement:

   ```json
   {
     "Sid": "DenyIAMRestrictedActions",
     "Effect": "Deny",
     "Action": [
       "iam:*Alias*",
       "iam:*Organizations*",
       "iam:*Provider*",
       "iam:SetSecurityTokenServicePreferences",
       "iam:*LoginProfile*",
       "iam:CreateGroup",
       "iam:AttachGroupPolicy",
       "iam:AddUserToGroup",
       "iam:PutGroupPolicy",
       "iam:UpdateGroup",
       "iam:UpdateServerCertificate",
       "iam:UpdateSigningCertificate",
       "iam:UploadServerCertificate",
       "iam:UploadSigningCertificate",
       "iam:TagServerCertificate",
       "iam:UntagServerCertificate"
     ],
     "Resource": "*"
   }
   ```

   `iam:*Provider*` matches `CreateOpenIDConnectProvider`,
   `GetOpenIDConnectProvider`, `ListOpenIDConnectProviders`,
   `DeleteOpenIDConnectProvider`, and
   `UpdateOpenIDConnectProviderThumbprint`. An explicit SCP deny
   cannot be overridden by an identity policy, even
   `AdministratorAccess`.

3. The same SCPs do **not** deny `iam:CreateRole`,
   `iam:CreatePolicy`, or `iam:AttachRolePolicy` for a role named
   `smp-github-deploy-role` (the only role deny in the first SCP is
   for `arn:*:iam::*:role/managed/*`, which this role is not).
   So steps 2–4 of the script would probably pass in isolation.
   Step 1 is the blocker, and without the provider the role's trust
   policy can never be satisfied — GitHub's token would have no
   provider to validate against.

4. The Free Tier SCP is headed: "This policy cannot be modified.
   To access additional services, upgrade your account." The Paid
   Plan SCP is headed the same way, for additional services. Neither
   heading removes `DenyIAMRestrictedActions`.

Uncertainty, stated plainly: this is a documentary finding from
AWS's published SCPs. It has **not** been tested live against
account 820381491134, because no AWS credentials are available here
and Yossef asked not to create resources before the implications
are understood. The safe live test is the read-only diagnostic in
§6 — if `aws iam list-open-id-connect-providers` returns
`AccessDenied … with an explicit deny in a service control policy`,
that confirms it; if it succeeds, the finding is wrong for this
account and the script can be reconsidered.

## 4. Question 2 — Does the setup require upgrading to the Paid Plan?

**No, not for the IAM operations themselves. Yes, as a prerequisite
for the only route that removes the blocker.**

- Creating an OIDC provider, role, or customer-managed policy costs
  $0. IAM is free. No AWS Support Plan is required to call these
  APIs.
- AWS: "You must upgrade your account before you activate advanced
  features."
- Upgrading to the Paid Plan: "You cannot reverse the upgrade
  process." The Free Plan gives "$100 sign up credit" and "you must
  upgrade to a Paid Plan" when credits run out or the account is
  over 6 months. The Paid Plan is pay-as-you-go — there is no fixed
  monthly fee quoted for the upgrade itself — but after upgrading
  you pay standard pay-as-you-go prices for usage beyond your
  credit balance, and the account no longer closes automatically
  when credits are depleted.
- **Upgrading alone does not fix the OIDC problem.** The Paid Plan
  SCP contains the same `DenyIAMRestrictedActions` /
  `iam:*Provider*` statement.
- Activating Advanced Features is the step that lets you "configure
  Resource Control Policies (RCPs) and Service Control Policies
  (SCPs) … Previously, AWS managed RCPs and SCPs on your behalf.
  You can modify those policies after you activate advanced
  features." Activation "cannot be reversed", and on activation
  "If you have a spend limit for any of your AWS accounts, it is
  removed. Any projects that are currently paused will be
  reactivated. You cannot create a spend limit if you activate
  advanced features."

So the chain would be: Upgrade (irreversible, pay-as-you-go) →
Activate Advanced Features (irreversible, spend limits removed,
you take over the Organization / management account) → edit the
SCP to remove `iam:*Provider*` from the deny → run the script.
That is a large, irreversible account change for a university
project whose deployment can be done another way. Do not do it
on the strength of the script alone.

## 5. Question 3 — Existing project permissions / alternative deployment role

### 5a. What the project owner already has

AWS: the project owner and team members get "administrator access
to your projects". That is an identity-policy-level grant. It does
not override an SCP explicit deny, and it does not create a
federated GitHub role by itself.

### 5b. Path A (recommended) — manual deploy, no new role, no keys

Deploy from CloudShell (included in the Free Tier service list)
or from a local terminal after `aws login`, using the project
owner's short-lived session credentials. No GitHub OIDC role is
needed, no access key is stored anywhere, no activation, no
upgrade.

```
# in CloudShell, in the eu-north-1 project account
git clone https://github.com/yossef1907/serverless-media-processor.git
cd serverless-media-processor
sam build --template-file infrastructure/template.yaml
sam deploy --stack-name smp-media-processor --region eu-north-1 \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
  --resolve-s3 --no-confirm-changeset \
  --parameter-overrides Environment=dev AllowedOrigin=http://localhost:5173
```

Then build the frontend with the real stack outputs
(`ApiUrl`, `UserPoolId`, `UserPoolClientId`, `FrontendUrl`),
sync `frontend/dist` to the frontend bucket, and invalidate
CloudFront — exactly the steps the Deploy workflow does after
`sam deploy`. Keep the GitHub Actions **CI** workflow (tests,
lint, frontend build) and leave the **Deploy** workflow
disabled / not re-run until OIDC is available, or keep it as
documentation of the intended CI/CD route.

Caveats to check before Path A:
- **Project region — confirmed `eu-north-1`.** Yossef confirmed
  the project Region is `eu-north-1` (Stockholm) on 2026-12-07,
  and the template / policy / workflows were migrated to it.
  The managed SCPs contain a `RegionFloor` deny for Regions
  other than the selected Region (plus `us-east-1` / `us-west-2`
  for global services).
- **Spend-limit SCPs.** If a spend limit is set, a separate set of
  SCPs denies many `Create*` calls (including
  `cloudformation:CreateStack`, `lambda:CreateFunction`,
  `dynamodb:CreateTable`, `cognito-idp:CreateUserPool`,
  `cloudfront:CreateDistribution`, `sqs:CreateQueue`,
  `sns:CreateTopic`, `apigateway:POST` on `/restapis`) **as the
  project nears its spend limit / is paused**. Those are not
  always-on denies, but a deploy attempted while paused will
  fail with SCP denies. Deploy while the project is active and
  well inside its limit.
- The app services themselves (Lambda, S3, DynamoDB, Cognito,
  CloudFront, SQS, SNS, EventBridge, CloudWatch, Budgets,
  CloudFormation, IAM) are all in the Free Tier service list for
  the new experience, so the stack itself is not an unsupported
  service.

### 5c. Path B (fallback) — programmatic IAM user + stored access key

AWS says IAM users "can only be used for programmatic access,
not console access" in the new experience, and `iam:CreateUser`
/ `iam:CreateAccessKey` / `iam:AttachUserPolicy` are **not** in
`DenyIAMRestrictedActions`. So a least-privilege IAM user
carrying only `infrastructure/policies/deploy-role-policy-core.json`
and `deploy-role-policy-platform.json`,
with an access key stored as GitHub secrets
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`, is probably
creatable without activation. The Deploy workflow would then
use those secrets instead of OIDC.

This is **not recommended as the first choice**: it reintroduces
exactly the long-lived keys the project spec forbids, the key
must be rotated and revoked after grading, and it still has to
be tested against the same SCPs. Use it only if the university
explicitly requires GitHub Actions deployment and Path A is
unacceptable, and document the key handling in the report.

### 5d. Path C (full OIDC, only with informed consent)

Upgrade to Paid Plan → Activate Advanced Features (irreversible)
→ in the Organizations console, edit the project SCP to remove
`iam:*Provider*` from `DenyIAMRestrictedActions` (or remove
that statement) → run `setup-github-oidc.sh` → add the GitHub
secret / variables → re-run Deploy. Only choose this if the
university requires OIDC federation specifically and Yossef
accepts the irreversible Org takeover, loss of spend limits,
and pay-as-you-go billing. Get that acceptance in writing
before starting.

### 5e. What does NOT work

- Creating the OIDC provider in the console instead of the CLI:
  the same SCP applies to console and CLI alike.
- Attaching `AdministratorAccess` to the caller: SCP denies win
  over identity policies.
- Creating the role first and the provider later: the role's
  trust policy references a provider ARN that does not exist;
  `AssumeRoleWithWebIdentity` will fail.
- Using a different AWS account (e.g. a new "advanced" sign-up):
  that is a different account ID, needs its own payment method
  and sign-up, and is out of scope without a separate decision.

## 6. Question 4 — Exact permissions the setup script itself needs

These are the permissions the **caller** (the human running the
script in CloudShell / a terminal) needs. They are in addition to
the permissions the **deploy role** will later have (146 actions,
26 statements, 14 services — see
`infrastructure/policies/deploy-role-policy.json`).

From a line-by-line audit of `setup-github-oidc.sh`:

| Step | AWS CLI call | IAM action required |
|---|---|---|
| Safety check | `aws sts get-caller-identity` | `sts:GetCallerIdentity` |
| 1 — check | `aws iam list-open-id-connect-providers` | `iam:ListOpenIDConnectProviders` |
| 1 — create | `aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1` | `iam:CreateOpenIDConnectProvider` |
| 2 — check | `aws iam get-policy --policy-arn arn:aws:iam::820381491134:policy/smp-github-deploy-policy-core` (and `...-platform`) | `iam:GetPolicy` |
| 2 — create | `aws iam create-policy --policy-name smp-github-deploy-policy-core --policy-document file://infrastructure/policies/deploy-role-policy-core.json` and the matching `-platform` policy | `iam:CreatePolicy` |
| 3 — check | `aws iam get-role --role-name smp-github-deploy-role` | `iam:GetRole` |
| 3 — create | `aws iam create-role --role-name smp-github-deploy-role --assume-role-policy-document file://infrastructure/policies/github-oidc-trust-policy.json` | `iam:CreateRole` |
| 4 — attach | `aws iam attach-role-policy --role-name smp-github-deploy-role --policy-arn arn:aws:iam::820381491134:policy/smp-github-deploy-policy-core` and `...-platform` | `iam:AttachRolePolicy` |

No other AWS API is called by the script. `--print-only` calls
none of them; it only prints the four create/attach commands.
The script creates no S3 bucket, Lambda, or any application
resource, and the IAM objects themselves are free.

The blocker is the second row of step 1: `iam:CreateOpenIDConnectProvider`
(and, for the existence check, `iam:ListOpenIDConnectProviders`)
is denied by the managed SCP `DenyIAMRestrictedActions`
(`iam:*Provider*`) in both the Free Tier and Paid Plan SCPs for
projects in the new experience.

## 7. Safe, account-compatible procedure (do this, in this order)

**Do not run the script, do not activate, do not upgrade — yet.**

1. **Confirm the account type and Region (read-only, $0).**
   In AWS Settings, note: project name, project Region, plan
   (Free / Paid), spend limit if any. In the IAM console, open
   **Identity providers** and note whether
   `token.actions.githubusercontent.com` is already listed. If
   it is, step 1 of the script is already done and the whole
   analysis changes — tell Muse immediately.

2. **Read-only CLI diagnostic (CloudShell, $0, creates nothing).**
   ```bash
   aws sts get-caller-identity
   aws iam list-open-id-connect-providers
   aws iam get-role --role-name smp-github-deploy-role || echo "role not present (expected)"
   aws iam get-policy --policy-arn arn:aws:iam::820381491134:policy/smp-github-deploy-policy-core || echo "policy not present (expected)"
   ```
   Copy the exact output / error for the second command. An error
   containing `with an explicit deny in a service control policy`
   confirms §3. An empty list confirms no provider exists.

3. **Review the script without running it.**
   ```bash
   bash infrastructure/scripts/setup-github-oidc.sh --print-only
   ```
   This prints the exact four AWS commands and creates nothing.

4. **Decide, with the evidence from steps 1–2:**
   - If the diagnostic shows the provider call is SCP-denied →
     use **Path A (manual deploy)** for the live URL, and keep
     GitHub Actions for CI only. This is the recommended route
     for this project.
   - If the diagnostic shows the provider already exists, or
     `list-open-id-connect-providers` succeeds → re-run the
     script (it skips existing objects) and continue with the
     GitHub secret / variables.
   - Only if OIDC is a hard university requirement → discuss
     **Path C** explicitly, including irreversible activation
     and pay-as-you-go billing, before any upgrade or activation.

5. **After a successful manual deploy (Path A),** capture the
   real CloudFront URL, Cognito login, upload/process/download
   evidence, CloudWatch dashboard / alarms, and the controlled
   load-test result, and update the report, presentation,
   traceability matrix, and handover folder with those real
   values only. Revoke any GitHub classic PAT used for pushing
   once pushing is finished.

## 8. Sources

- AWS, "Activate advanced AWS features",
  docs.aws.amazon.com/accounts/latest/reference/activate-advanced-features.html
- AWS, "Compare sign-up options" / "Compare access management",
  docs.aws.amazon.com/accounts/latest/reference/sign-up-for-aws.html
- AWS, "Managed policies for your organization" (SCPs and RCPs
  for projects), docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html
- AWS, "Upgrade your account in AWS Settings",
  docs.aws.amazon.com/accounts/latest/reference/upgrade-account.html
- AWS, "Supported AWS services for Sign up for AWS (new)"
  (Free Tier list includes IAM, CloudFormation, Lambda, S3,
  DynamoDB, Cognito, CloudFront, SQS, SNS, EventBridge,
  CloudWatch, Budgets)
- AWS IAM User Guide, "Create an OpenID Connect (OIDC) identity
  provider in IAM", docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_providers_create_oidc.html
- Local files audited: `infrastructure/scripts/setup-github-oidc.sh`,
  `infrastructure/policies/deploy-role-policy-core.json` and
  `deploy-role-policy-platform.json` (split 2026-12-08: the combined
  policy exceeded AWS's 6,144-character managed-policy quota and
  `CreatePolicy` failed with `LimitExceeded` on 2026-12-08),
  `infrastructure/policies/github-oidc-trust-policy.json`,
  `.github/workflows/deploy.yml` (Deploy run 47917218822 failed
  at "Configure AWS credentials (OIDC)": "Credentials could not
  be loaded", consistent with the role/secret not existing yet).
