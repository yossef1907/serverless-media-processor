"""DynamoDB job store for Serverless Media Processor.

Table: Jobs (PAY_PER_REQUEST)
  PK  jobId        (string, UUID)
  GSI userId-createdAt  (userId partition, createdAt sort)

Job statuses: UPLOADED -> PENDING -> PROCESSING -> COMPLETED
                                  |-> FAILED -> RETRYING -> PENDING ...
Terminal: COMPLETED, FAILED (FAILED may transition to RETRYING only).

Idempotency: ``create_job`` uses a conditional put
(``attribute_not_exists(jobId)``) so a duplicate SQS delivery or a
retried API call can never create a second job record for the same
jobId. The processing Lambda also skips work when the stored job is
already COMPLETED.
"""
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

from shared import config

STATUSES = {"UPLOADED", "PENDING", "PROCESSING", "COMPLETED", "FAILED",
            "RETRYING"}
TERMINAL_STATUSES = {"COMPLETED", "FAILED"}

# Allowed transitions; anything else is rejected (except idempotent
# re-assertion of the current status, which is a no-op for at-least-once
# SQS delivery).
ALLOWED_TRANSITIONS = {
    "UPLOADED": {"PENDING", "FAILED"},
    "PENDING": {"PROCESSING", "FAILED"},
    "PROCESSING": {"COMPLETED", "FAILED", "RETRYING"},
    "FAILED": {"RETRYING"},
    "RETRYING": {"PENDING", "FAILED"},
    "COMPLETED": set(),
}


class JobExistsError(Exception):
    """Raised when create_job is called for an existing jobId."""


class InvalidTransitionError(ValueError):
    """Raised when a status transition is not allowed."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def dynamodb_table(table_name: str | None = None):
    name = table_name or config.JOBS_TABLE
    if not name:
        raise RuntimeError("JOBS_TABLE environment variable is not set")
    return boto3.resource("dynamodb",
                          region_name=config.AWS_REGION).Table(name)


def create_job(job: dict, table=None) -> dict:
    """Create a job record. Conditional put: fails if jobId exists.

    ``job`` must contain jobId, userId, originalFilename, mediaType,
    originalSizeBytes, originalKey. Other fields are defaulted.
    """
    table = table or dynamodb_table()
    now = _now_iso()
    item = {
        "jobId": job["jobId"],
        "userId": job["userId"],
        "status": "UPLOADED",
        "originalFilename": job["originalFilename"],
        "mediaType": job["mediaType"],
        "originalSizeBytes": int(job["originalSizeBytes"]),
        "originalKey": job["originalKey"],
        "processedSizeBytes": None,
        "outputs": [],
        "errorMessage": None,
        "processingOptions": job.get("processingOptions") or {},
        "createdAt": now,
        "updatedAt": now,
        "processingStartedAt": None,
        "processingDurationMs": None,
    }
    try:
        table.put_item(Item=item,
                       ConditionExpression="attribute_not_exists(jobId)")
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == \
                "ConditionalCheckFailedException":
            raise JobExistsError(f"Job {job['jobId']} already exists") from exc
        raise
    return item


def get_job(job_id: str, table=None) -> dict | None:
    table = table or dynamodb_table()
    resp = table.get_item(Key={"jobId": job_id})
    return resp.get("Item")


def transition_status(job_id: str, new_status: str, table=None, **extra) -> dict:
    """Move a job to ``new_status`` if the transition is allowed.

    Idempotent: re-asserting the current status is a no-op returning the
    current item. Extra keyword args are stored as attributes
    (e.g. errorMessage=..., outputs=[...]). Returns the updated item.
    """
    if new_status not in STATUSES:
        raise ValueError(f"Unknown status: {new_status}")
    table = table or dynamodb_table()
    item = get_job(job_id, table=table)
    if item is None:
        raise KeyError(f"Job {job_id} not found")
    current = item["status"]
    if new_status == current:
        return item  # idempotent re-delivery
    if new_status not in ALLOWED_TRANSITIONS.get(current, set()):
        raise InvalidTransitionError(
            f"Cannot move job {job_id} from {current} to {new_status}")

    updates = {"status": new_status, "updatedAt": _now_iso()}
    if new_status == "PROCESSING" and not item.get("processingStartedAt"):
        updates["processingStartedAt"] = updates["updatedAt"]
    if new_status == "RETRYING":
        updates["errorMessage"] = None
    updates.update(extra)
    if new_status in ("COMPLETED", "FAILED") and item.get("processingStartedAt"):
        started = datetime.fromisoformat(
            item["processingStartedAt"].replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        updates["processingDurationMs"] = int(
            (now - started).total_seconds() * 1000)

    names, values, sets = {}, {}, []
    for key, value in updates.items():
        names[f"#{key}"] = key
        values[f":{key}"] = value
        sets.append(f"#{key} = :{key}")
    table.update_item(
        Key={"jobId": job_id},
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )
    item.update(updates)
    return item


def list_jobs_for_user(user_id: str, limit: int = 50, table=None,
                       status: str | None = None) -> list[dict]:
    """Jobs for one user, newest first (via the userId-createdAt GSI)."""
    from boto3.dynamodb.conditions import Key
    table = table or dynamodb_table()
    kwargs = {
        "IndexName": "userId-createdAt-index",
        "KeyConditionExpression": Key("userId").eq(user_id),
        "ScanIndexForward": False,
        "Limit": max(1, min(int(limit), 100)),
    }
    resp = table.query(**kwargs)
    items = resp.get("Items", [])
    if status:
        items = [i for i in items if i.get("status") == status]
    return items


def mark_failed(job_id: str, message: str, table=None) -> dict:
    """Best-effort failure marking (never raises for a missing job)."""
    try:
        item = get_job(job_id, table=table)
        if item is None:
            return {}
        if item["status"] == "COMPLETED":
            return item  # never overwrite a completed job
        if item["status"] == "FAILED":
            return item
        return transition_status(job_id, "FAILED", table=table,
                                 errorMessage=str(message)[:1000])
    except (InvalidTransitionError, KeyError):
        return {}
