#!/usr/bin/env bash
# Deploy Serverless Media Processor with AWS SAM (guided on first run).
#
# Prerequisites:
#   - AWS CLI + SAM CLI installed, `aws sts get-caller-identity` working
#   - A lowercase, short stack name (it becomes part of S3 bucket names)
#   - Free Tier / student credits available; budget alert ($5) is created
#     by the template itself, but a budget alert is NOT a hard spending cap
#     — check the AWS Billing console after deploy.
#   - ffmpeg/ffprobe Lambda layer for video processing (see
#     docs/deployment/DEPLOYMENT_GUIDE.md step 6); image-only processing
#     works without it.
#
# Usage:
#   ./infrastructure/scripts/deploy.sh [dev|staging|prod]
#   STACK_NAME=smp-team1 ./infrastructure/scripts/deploy.sh dev
set -euo pipefail

ENVIRONMENT="${1:-dev}"
STACK_NAME="${STACK_NAME:-smp-media-processor}"
REGION="${AWS_REGION:-eu-central-1}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

command -v sam >/dev/null || { echo "ERROR: sam CLI not found. Install it first (see DEPLOYMENT_GUIDE.md)."; exit 1; }
command -v aws >/dev/null || { echo "ERROR: aws CLI not found."; exit 1; }

echo "== AWS identity (no secrets printed) =="
aws sts get-caller-identity --query 'Account' --output text
echo "Region: $REGION | Stack: $STACK_NAME | Environment: $ENVIRONMENT"

echo "== Budget check reminder =="
echo "The template creates a \$5/month AWS Budget with 80% (actual) and"
echo "100% (forecasted) alerts. It does NOT stop spending automatically."
echo "Review expected costs in docs/cost_estimation (or the report) and"
echo "confirm you are inside Free Tier / student credits before continuing."
read -r -p "Continue with deployment? [y/N] " answer
case "$answer" in
  y|Y) ;;
  *) echo "Aborted."; exit 1 ;;
esac

echo "== Build =="
sam build --template-file "$ROOT/infrastructure/template.yaml"

echo "== Deploy (guided on first run) =="
# NOTE: `sam deploy --parameter-overrides` takes Key=Value pairs, NOT a
# file:// JSON document. Convert infrastructure/parameters/<env>.json
# (CloudFormation ParameterKey/ParameterValue format) to Key=Value pairs,
# skipping empty values so SAM uses the template defaults for them.
PARAMS=""
if [ -f "$ROOT/infrastructure/parameters/${ENVIRONMENT}.json" ]; then
  PARAMS=$(python3 -c "
import json, sys
params = json.load(open(sys.argv[1]))
print(' '.join(f\"{p['ParameterKey']}={p['ParameterValue']}\" for p in params if p.get('ParameterValue')))
" "$ROOT/infrastructure/parameters/${ENVIRONMENT}.json")
fi
# shellcheck disable=SC2086
sam deploy \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND \
  --resolve-s3 \
  --parameter-overrides $PARAMS \
  ${SAM_DEPLOY_ARGS:-}

echo "== Outputs =="
aws cloudformation describe-stacks --stack-name "$STACK_NAME" --region "$REGION" \
  --query 'Stacks[0].Outputs[*].[OutputKey,OutputValue]' --output table

echo "== Next steps =="
echo "1. Note FrontendUrl + ApiUrl above."
echo "2. Build the frontend and sync it: see DEPLOYMENT_GUIDE.md step 5."
echo "3. Update AllowedOrigin to the CloudFront URL and redeploy if needed."
echo "4. Verify with the checklist in docs/deployment/DEPLOYMENT_GUIDE.md."
