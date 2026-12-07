#!/usr/bin/env bash
# setup-github-oidc.sh — one-time AWS setup for Serverless Media Processor
#
# Creates, in AWS account 820381491134 (eu-central-1):
#   1. GitHub Actions OIDC identity provider
#      (token.actions.githubusercontent.com, audience sts.amazonaws.com)
#   2. Customer-managed policy smp-github-deploy-policy from
#      infrastructure/policies/deploy-role-policy.json
#      (least-privilege, derived from the actual SAM template;
#       no AdministratorAccess, no permanent access keys)
#   3. Deploy role smp-github-deploy-role from
#      infrastructure/policies/github-oidc-trust-policy.json
#      (pinned to repo:yossef1907/serverless-media-processor:ref:refs/heads/main)
#   4. Attaches the policy to the role.
#
# This script creates NO application resources and spends NO money.
# It only creates the IAM provider / role / policy that the GitHub
# Actions deploy workflow needs. The actual deployment happens later,
# when code is pushed to main.
#
# Prerequisites: AWS CLI installed and configured with an identity
# that can create IAM OIDC providers, roles and policies in account
# 820381491134 (e.g. the account owner in the AWS console / CloudShell).
# Run from anywhere; the script resolves paths relative to itself.
#
# Usage:
#   bash infrastructure/scripts/setup-github-oidc.sh            # run it
#   bash infrastructure/scripts/setup-github-oidc.sh --print-only
#       # print the exact AWS CLI commands without running them
#
# After it succeeds, copy the printed role ARN into GitHub:
#   Settings -> Secrets and variables -> Actions
#   Secret   AWS_DEPLOY_ROLE_ARN = arn:aws:iam::820381491134:role/smp-github-deploy-role
#   Variable AWS_REGION           = eu-central-1
#   Variable STACK_NAME           = smp-media-processor
# Then create the empty GitHub repo and push: git push -u origin main
set -euo pipefail

AWS_ACCOUNT_ID="820381491134"
AWS_REGION="eu-central-1"
OIDC_URL="https://token.actions.githubusercontent.com"
OIDC_AUDIENCE="sts.amazonaws.com"
# GitHub OIDC TLS thumbprint — verified against AWS docs / guides
# (see https://aws.amazon.com/blogs/security/use-iam-roles-to-connect-github-actions-to-actions-in-aws/).
# AWS validates the TLS chain automatically; this is a legacy required field.
OIDC_THUMBPRINT="6938fd4d98bab03faadb97b34396831e3780aea1"
ROLE_NAME="smp-github-deploy-role"
POLICY_NAME="smp-github-deploy-policy"
ROLE_ARN="arn:aws:iam::${AWS_ACCOUNT_ID}:role/${ROLE_NAME}"
POLICY_ARN="arn:aws:iam::${AWS_ACCOUNT_ID}:policy/${POLICY_NAME}"
PROVIDER_ARN="arn:aws:iam::${AWS_ACCOUNT_ID}:oidc-provider/token.actions.githubusercontent.com"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TRUST_POLICY="${REPO_ROOT}/infrastructure/policies/github-oidc-trust-policy.json"
DEPLOY_POLICY="${REPO_ROOT}/infrastructure/policies/deploy-role-policy.json"

PRINT_ONLY=0
if [[ "${1:-}" == "--print-only" ]]; then PRINT_ONLY=1; fi

run() {
  if [[ "${PRINT_ONLY}" -eq 1 ]]; then
    printf '%s\n' "$*"
  else
    "$@"
  fi
}

if [[ "${PRINT_ONLY}" -eq 0 ]]; then
  command -v aws >/dev/null 2>&1 || { echo "ERROR: aws CLI not found. Install it first (~/aws-tools-venv has AWS CLI 1.46.3)." >&2; exit 1; }
  [[ -f "${TRUST_POLICY}" ]] || { echo "ERROR: missing ${TRUST_POLICY}" >&2; exit 1; }
  [[ -f "${DEPLOY_POLICY}" ]] || { echo "ERROR: missing ${DEPLOY_POLICY}" >&2; exit 1; }
  python3 -m json.tool "${TRUST_POLICY}" >/dev/null
  python3 -m json.tool "${DEPLOY_POLICY}" >/dev/null

  # Safety: refuse to run against the wrong AWS account.
  CALLER_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
  if [[ "${CALLER_ACCOUNT}" != "${AWS_ACCOUNT_ID}" ]]; then
    echo "ERROR: AWS CLI is signed in to account ${CALLER_ACCOUNT}, not ${AWS_ACCOUNT_ID}. Aborting — no resources created." >&2
    exit 1
  fi
  echo "AWS account verified: ${CALLER_ACCOUNT} (region ${AWS_REGION})"
fi

# 1. OIDC identity provider (skip if it already exists — one per account).
if [[ "${PRINT_ONLY}" -eq 1 ]]; then
  run aws iam create-open-id-connect-provider --url "${OIDC_URL}" --client-id-list "${OIDC_AUDIENCE}" --thumbprint-list "${OIDC_THUMBPRINT}"
else
  if aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[?contains(Arn, 'token.actions.githubusercontent.com')].Arn" --output text | grep -q "token.actions.githubusercontent.com"; then
    echo "OIDC provider already exists: ${PROVIDER_ARN} — skipping creation."
  else
    aws iam create-open-id-connect-provider --url "${OIDC_URL}" --client-id-list "${OIDC_AUDIENCE}" --thumbprint-list "${OIDC_THUMBPRINT}"
    echo "Created OIDC provider: ${PROVIDER_ARN}"
  fi
fi

# 2. Least-privilege deploy policy (skip if it already exists).
if [[ "${PRINT_ONLY}" -eq 1 ]]; then
  run aws iam create-policy --policy-name "${POLICY_NAME}" --policy-document "file://${DEPLOY_POLICY}"
else
  if aws iam get-policy --policy-arn "${POLICY_ARN}" >/dev/null 2>&1; then
    echo "Policy already exists: ${POLICY_ARN} — skipping creation. (If the SAM template changed, update it with: aws iam create-policy-version --policy-arn ${POLICY_ARN} --policy-document file://${DEPLOY_POLICY} --set-as-default)"
  else
    aws iam create-policy --policy-name "${POLICY_NAME}" --policy-document "file://${DEPLOY_POLICY}"
    echo "Created policy: ${POLICY_ARN}"
  fi
fi

# 3. Deploy role with the OIDC trust policy (skip if it already exists).
if [[ "${PRINT_ONLY}" -eq 1 ]]; then
  run aws iam create-role --role-name "${ROLE_NAME}" --assume-role-policy-document "file://${TRUST_POLICY}"
else
  if aws iam get-role --role-name "${ROLE_NAME}" >/dev/null 2>&1; then
    echo "Role already exists: ${ROLE_ARN} — skipping creation."
  else
    aws iam create-role --role-name "${ROLE_NAME}" --assume-role-policy-document "file://${TRUST_POLICY}"
    echo "Created role: ${ROLE_ARN}"
  fi
fi

# 4. Attach the policy to the role (idempotent).
run aws iam attach-role-policy --role-name "${ROLE_NAME}" --policy-arn "${POLICY_ARN}"

echo ""
echo "Done. Put this in GitHub as secret AWS_DEPLOY_ROLE_ARN:"
echo "  ${ROLE_ARN}"
echo "Then set GitHub variables AWS_REGION=${AWS_REGION} and STACK_NAME=smp-media-processor,"
echo "create the empty repo https://github.com/yossef1907/serverless-media-processor, and push:"
echo "  git push -u origin main"
