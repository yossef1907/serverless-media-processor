"""Lifecycle cleanup Lambda (scheduled, e.g. daily via EventBridge).

Deletes expired media objects to control storage cost:
- ``uploads/`` originals older than ORIGINAL_RETENTION_DAYS (default 90)
- ``processed/`` outputs older than PROCESSED_RETENTION_DAYS (default 90)
- ``tmp/`` objects older than TMP_RETENTION_DAYS (default 30)

SAFETY: the function does nothing unless CLEANUP_ENABLED=true.
With CLEANUP_ENABLED unset/false it only logs what *would* be deleted
(dry run). It only ever deletes objects under the three prefixes above
in the two media buckets, never the frontend bucket, and never
DynamoDB records (job history is kept). Batch-deletes in chunks of
1000 (S3 DeleteObjects limit).
"""
import os
from datetime import datetime, timedelta, timezone

import boto3

from shared import config
from shared.s3util import list_keys, s3_client

CLEANUP_ENABLED = os.environ.get("CLEANUP_ENABLED", "false").lower() == "true"
ORIGINAL_RETENTION_DAYS = int(os.environ.get("ORIGINAL_RETENTION_DAYS", "90"))
PROCESSED_RETENTION_DAYS = int(os.environ.get("PROCESSED_RETENTION_DAYS", "90"))
TMP_RETENTION_DAYS = int(os.environ.get("TMP_RETENTION_DAYS", "30"))


def _expired_keys(bucket: str, prefix: str, retention_days: int,
                  client) -> list[str]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    expired = []
    for key in list_keys(bucket, prefix):
        try:
            head = client.head_object(Bucket=bucket, Key=key)
            if head["LastModified"] < cutoff:
                expired.append(key)
        except Exception as exc:  # noqa: BLE001 - one bad key must not stop cleanup
            print(f"cleanup: could not inspect {bucket}/{key}: {exc}")
    return expired


def _delete_batch(bucket: str, keys: list[str], client, dry_run: bool) -> int:
    if not keys:
        return 0
    if dry_run:
        print(f"cleanup DRY RUN: would delete {len(keys)} keys from "
              f"{bucket}: {keys[:5]}{'...' if len(keys) > 5 else ''}")
        return len(keys)
    deleted = 0
    for i in range(0, len(keys), 1000):
        chunk = keys[i:i + 1000]
        resp = client.delete_objects(
            Bucket=bucket,
            Delete={"Objects": [{"Key": k} for k in chunk], "Quiet": True})
        deleted += len(resp.get("Deleted", []))
    return deleted


def cleanup(dry_run: bool = True, client=None) -> dict:
    """Run one cleanup pass. Returns {bucket/prefix: deleted-or-would-delete}."""
    client = client or s3_client()
    plan = [
        (config.ORIGINAL_BUCKET, "uploads/", ORIGINAL_RETENTION_DAYS),
        (config.ORIGINAL_BUCKET, "tmp/", TMP_RETENTION_DAYS),
        (config.PROCESSED_BUCKET, "processed/", PROCESSED_RETENTION_DAYS),
    ]
    result = {}
    for bucket, prefix, days in plan:
        if not bucket:
            continue
        expired = _expired_keys(bucket, prefix, days, client)
        count = _delete_batch(bucket, expired, client, dry_run=dry_run)
        result[f"{bucket}/{prefix}"] = count
        print(f"cleanup: {bucket}/{prefix} older than {days}d: {count} "
              f"{'would delete' if dry_run else 'deleted'}")
    return result


def lambda_handler(event, context):
    dry_run = not CLEANUP_ENABLED
    if dry_run:
        print("cleanup: CLEANUP_ENABLED is not 'true' — dry run only, "
              "nothing will be deleted.")
    result = cleanup(dry_run=dry_run)
    return {"statusCode": 200,
            "body": {"dryRun": dry_run, "result": result}}


if __name__ == "__main__":  # local manual run: python -m functions.cleanup.handler
    import json
    print(json.dumps(cleanup(dry_run=not CLEANUP_ENABLED), indent=2))
