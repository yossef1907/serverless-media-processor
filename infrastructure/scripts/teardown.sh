#!/usr/bin/env bash
# Tear down Serverless Media Processor.
#
# DANGER: this deletes the CloudFormation stack AND, only with explicit
# confirmation, empties the media buckets (user uploads are data loss).
# The script NEVER deletes data without asking twice. Run it only after
# the team agrees the deployment is no longer needed for grading/demo.
#
# Usage:
#   STACK_NAME=smp-media-processor ./infrastructure/scripts/teardown.sh
set -euo pipefail

STACK_NAME="${STACK_NAME:-smp-media-processor}"
REGION="${AWS_REGION:-eu-central-1}"

command -v aws >/dev/null || { echo "ERROR: aws CLI not found."; exit 1; }

echo "This will DELETE the CloudFormation stack: $STACK_NAME ($REGION)"
read -r -p "Type the stack name to confirm stack deletion: " confirm
[ "$confirm" = "$STACK_NAME" ] || { echo "Aborted (name did not match)."; exit 1; }

echo "== Buckets in this stack (data is kept unless you confirm below) =="
BUCKETS=$(aws cloudformation describe-stack-resources --stack-name "$STACK_NAME" \
  --region "$REGION" --query 'StackResources[?ResourceType==`AWS::S3::Bucket`].PhysicalResourceId' \
  --output text 2>/dev/null || echo "")
echo "${BUCKETS:-<none found>}"

if [ -n "$BUCKETS" ]; then
  echo "Buckets must be empty before the stack can be deleted."
  read -r -p "EMPTY and permanently delete all objects in these buckets? [type DELETE to confirm] " del
  if [ "$del" = "DELETE" ]; then
    for b in $BUCKETS; do
      echo "Emptying s3://$b ..."
      aws s3 rm "s3://$b" --recursive --region "$REGION"
      # Also remove versioned objects
      aws s3api list-object-versions --bucket "$b" --region "$REGION" \
        --query '{Objects: Versions[].{Key:Key,VersionId:VersionId}}' --output json \
        > /tmp/smp-versions.json 2>/dev/null || true
      if grep -q '"Objects": \[' /tmp/smp-versions.json 2>/dev/null; then
        aws s3api delete-objects --bucket "$b" --region "$REGION" \
          --delete file:///tmp/smp-versions.json >/dev/null || true
      fi
    done
  else
    echo "Buckets kept. Stack deletion will fail while buckets are non-empty;"
    echo "empty them manually and re-run this script."
    exit 1
  fi
fi

echo "== Deleting stack $STACK_NAME =="
aws cloudformation delete-stack --stack-name "$STACK_NAME" --region "$REGION"
aws cloudformation wait stack-delete-complete --stack-name "$STACK_NAME" --region "$REGION"
echo "Teardown complete."
