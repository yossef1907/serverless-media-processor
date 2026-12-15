"""API business logic for Serverless Media Processor.

Pure routing/handling functions (no API Gateway event shape here) so
they are unit-testable. ``handler.py`` adapts the Lambda event to
these functions. All endpoints require a Cognito ``sub`` (userId)
passed in by the caller; ownership is enforced on every job access —
a user can only see/retry/download their own jobs.
"""
import json
import uuid

import boto3

from shared import config, jobs
from shared.s3util import presigned_get_url, presigned_put_url
from shared.validation import (
    ValidationError,
    validate_conversion_spec,
    validate_processing_options,
    validate_upload,
)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _require_user(user_id):
    if not user_id:
        raise ApiError(401, "Unauthorized: missing Cognito identity")
    return user_id


def _get_job_or_404(job_id: str, user_id: str, table=None) -> dict:
    item = jobs.get_job(job_id, table=table)
    if item is None or item.get("userId") != user_id:
        # Same response for missing and foreign jobs: no user enumeration.
        raise ApiError(404, "Job not found")
    return item


def create_upload(body: dict, user_id: str, table=None) -> tuple[int, dict]:
    """POST /uploads — validate, create the job, return a presigned PUT URL."""
    _require_user(user_id)
    if not isinstance(body, dict):
        raise ApiError(400, "Request body must be a JSON object")
    try:
        meta = validate_upload(body.get("filename"),
                               body.get("contentType", ""),
                               body.get("sizeBytes"),
                               conversion=validate_conversion_spec(
                                   (body.get("processingOptions") or {}).get("conversion")))
        options = validate_processing_options(body.get("processingOptions"))
    except ValidationError as exc:
        raise ApiError(400, str(exc)) from exc

    job_id = str(uuid.uuid4())
    key = (f"uploads/{user_id}/{job_id}/{meta['filename']}")
    try:
        upload_url = presigned_put_url(config.ORIGINAL_BUCKET, key,
                                       meta["content_type"])
    except Exception as exc:  # e.g. bucket not configured
        raise ApiError(500, f"Could not create upload URL: {exc}") from exc

    job = {
        "jobId": job_id,
        "userId": user_id,
        "originalFilename": meta["original_filename"],
        "mediaType": meta["media_type"],
        "originalSizeBytes": meta["size_bytes"],
        "originalKey": key,
        "processingOptions": options,
    }
    try:
        jobs.create_job(job, table=table)
    except jobs.JobExistsError:
        raise ApiError(409, "A job with this id already exists")
    return 201, {
        "jobId": job_id,
        "uploadUrl": upload_url,
        "key": key,
        "bucket": config.ORIGINAL_BUCKET,
        "expiresInSeconds": config.PRESIGNED_URL_EXPIRY_SECONDS,
        "mediaType": meta["media_type"],
        "processingOptions": options,
    }


def list_jobs(user_id: str, query: dict | None = None,
              table=None) -> tuple[int, dict]:
    """GET /jobs — newest first; optional ?status= and ?limit= filters."""
    _require_user(user_id)
    query = query or {}
    status = query.get("status")
    if status and status not in jobs.STATUSES:
        raise ApiError(400, f"Unknown status filter: {status}")
    try:
        limit = int(query.get("limit", 50))
    except (TypeError, ValueError):
        raise ApiError(400, "limit must be an integer")
    items = jobs.list_jobs_for_user(user_id, limit=limit, table=table,
                                    status=status)
    return 200, {"jobs": [_public_job(i) for i in items],
                 "count": len(items)}


def get_job_endpoint(job_id: str, user_id: str,
                     table=None) -> tuple[int, dict]:
    """GET /jobs/{id}."""
    _require_user(user_id)
    return 200, {"job": _public_job(_get_job_or_404(job_id, user_id,
                                                    table=table))}


def download_job(job_id: str, user_id: str, table=None) -> tuple[int, dict]:
    """GET /jobs/{id}/download — short-lived presigned GET URLs per output.

    Also covers the original file. Only for COMPLETED jobs (or the
    original of any job the user owns).
    """
    _require_user(user_id)
    item = _get_job_or_404(job_id, user_id, table=table)
    files = []
    if item.get("originalKey"):
        files.append({
            "label": "original",
            "filename": item["originalFilename"],
            "sizeBytes": item.get("originalSizeBytes"),
            "url": presigned_get_url(config.ORIGINAL_BUCKET,
                                     item["originalKey"]),
        })
    for out in item.get("outputs") or []:
        if not out.get("key"):
            # Inline outputs (e.g. a video job's metadata entry) have
            # no S3 object — presigning an empty key makes boto3 raise
            # and turns the whole download into a 500.
            continue
        files.append({
            "label": out.get("label", "processed"),
            "filename": out.get("key", "").rsplit("/", 1)[-1],
            "sizeBytes": out.get("sizeBytes"),
            "contentType": out.get("contentType"),
            "url": presigned_get_url(config.PROCESSED_BUCKET, out["key"]),
        })
    return 200, {"jobId": job_id, "status": item["status"], "files": files}


def get_stats(user_id: str, table=None) -> tuple[int, dict]:
    """GET /stats — dashboard aggregates computed from the user's jobs."""
    _require_user(user_id)
    items = jobs.list_jobs_for_user(user_id, limit=100, table=table)
    total = len(items)
    by_status = {s: 0 for s in sorted(jobs.STATUSES)}
    original_bytes = processed_bytes = 0
    for item in items:
        by_status[item["status"]] = by_status.get(item["status"], 0) + 1
        # Savings only make sense for finished jobs: counting an
        # in-flight job's original with 0 processed would invent
        # savings that never happened.
        if item["status"] == "COMPLETED":
            original_bytes += int(item.get("originalSizeBytes") or 0)
            processed_bytes += int(item.get("processedSizeBytes") or 0)
    # Signed on purpose: conversions can grow files, and clamping to
    # 0 would hide that instead of reporting it honestly.
    saved = original_bytes - processed_bytes
    return 200, {
        "totalJobs": total,
        "completedJobs": by_status.get("COMPLETED", 0),
        "pendingJobs": by_status.get("PENDING", 0) + by_status.get("UPLOADED", 0),
        "processingJobs": by_status.get("PROCESSING", 0),
        "failedJobs": by_status.get("FAILED", 0),
        "byStatus": by_status,
        "originalBytes": original_bytes,
        "processedBytes": processed_bytes,
        "savedBytes": saved,
        "savedPercent": round(100 * saved / original_bytes, 1)
        if original_bytes else 0.0,
    }


def get_system_stats(user_id: str, table=None, cloudwatch=None,
                     sqs=None) -> tuple[int, dict]:
    """GET /stats/system — live CloudWatch + SQS numbers for Monitoring.

    Processor Lambda metrics (last 24 h) plus the processing queue
    depth. Every metric is fetched defensively: a failed lookup yields
    ``None`` for that field rather than failing the whole endpoint.
    ``cloudwatch``/``sqs`` clients are injectable for unit tests.
    """
    _require_user(user_id)
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    stats: dict = {"generatedAt": now.isoformat().replace("+00:00", "Z")}
    fn_name = config.PROCESSOR_FUNCTION_NAME
    queue_url = config.PROCESSING_QUEUE_URL

    cw = cloudwatch or boto3.client("cloudwatch",
                                    region_name=config.AWS_REGION)
    if fn_name:
        for key, metric, stat in (
                ("lambdaInvocations", "Invocations", "Sum"),
                ("lambdaErrors", "Errors", "Sum"),
                ("lambdaDurationAvgMs", "Duration", "Average"),
                ("lambdaThrottles", "Throttles", "Sum")):
            try:
                resp = cw.get_metric_statistics(
                    Namespace="AWS/Lambda", MetricName=metric,
                    Dimensions=[{"Name": "FunctionName", "Value": fn_name}],
                    StartTime=now - timedelta(hours=24), EndTime=now,
                    Period=86400, Statistics=[stat])
                points = resp.get("Datapoints", [])
                stats[key] = int(points[0][stat]) if points else 0
            except Exception:
                stats[key] = None

    if queue_url:
        try:
            client = sqs or boto3.client("sqs",
                                         region_name=config.AWS_REGION)
            attrs = client.get_queue_attributes(
                QueueUrl=queue_url,
                AttributeNames=["ApproximateNumberOfMessages",
                                "ApproximateNumberOfMessagesNotVisible",
                                "ApproximateAgeOfOldestMessage"]
            ).get("Attributes", {})
            stats["sqsMessagesAvailable"] = int(
                attrs.get("ApproximateNumberOfMessages", 0))
            stats["sqsMessagesInFlight"] = int(
                attrs.get("ApproximateNumberOfMessagesNotVisible", 0))
            stats["sqsOldestMessageAgeSeconds"] = int(
                attrs.get("ApproximateAgeOfOldestMessage", 0))
        except Exception:
            stats["sqsMessagesAvailable"] = None
            stats["sqsMessagesInFlight"] = None
            stats["sqsOldestMessageAgeSeconds"] = None
    return 200, stats


def get_conversions(user_id: str, table=None) -> tuple[int, dict]:
    """GET /conversions — the registry catalog the Conversion Center
    renders its pickers from, so the UI only offers conversions the
    backend can actually run."""
    _require_user(user_id)
    from shared.conversions import catalog
    return 200, catalog()


def create_download_zip(body: dict, user_id: str, table=None) -> tuple[int, dict]:
    """POST /downloads/zip — one ZIP of the processed outputs of up to
    20 completed jobs, returned as a short-lived presigned URL.

    "Download All as ZIP" from the Conversion Center / Media Library.
    """
    _require_user(user_id)
    if not isinstance(body, dict):
        raise ApiError(400, "Request body must be a JSON object")
    job_ids = body.get("jobIds") or []
    if not isinstance(job_ids, list) or not job_ids or len(job_ids) > 20:
        raise ApiError(400, "jobIds must be a list of 1-20 job ids")
    import io as _io
    import zipfile as _zipfile
    import boto3 as _boto3

    s3 = _boto3.client("s3", region_name=config.AWS_REGION)
    buf = _io.BytesIO()
    count = 0
    with _zipfile.ZipFile(buf, "w", _zipfile.ZIP_DEFLATED) as zf:
        for job_id in job_ids:
            item = _get_job_or_404(job_id, user_id, table=table)
            if item.get("status") != "COMPLETED":
                continue
            for out in item.get("outputs") or []:
                key = out.get("key")
                if not key:
                    continue
                try:
                    obj = s3.get_object(Bucket=config.PROCESSED_BUCKET,
                                        Key=key)
                    payload = obj["Body"].read()
                except Exception:
                    continue
                name = key.rsplit("/", 1)[-1]
                zf.writestr(f"{item.get('originalFilename', job_id)}-{name}",
                            payload)
                count += 1
    if count == 0:
        raise ApiError(400, "No processed files to zip — jobs must be COMPLETED")
    zip_key = f"processed/{user_id}/downloads/{uuid.uuid4()}.zip"
    s3.put_object(Bucket=config.PROCESSED_BUCKET, Key=zip_key,
                  Body=buf.getvalue(), ContentType="application/zip")
    return 200, {
        "url": presigned_get_url(config.PROCESSED_BUCKET, zip_key),
        "filename": "converted-files.zip",
        "fileCount": count,
    }


def retry_job(job_id: str, user_id: str, table=None) -> tuple[int, dict]:
    """POST /jobs/{id}/retry — FAILED -> RETRYING -> PENDING + re-queue."""
    _require_user(user_id)
    item = _get_job_or_404(job_id, user_id, table=table)
    if item["status"] != "FAILED":
        raise ApiError(409,
                       f"Only FAILED jobs can be retried (current: "
                       f"{item['status']})")
    jobs.transition_status(job_id, "RETRYING", table=table)
    try:
        if config.PROCESSING_QUEUE_URL:
            boto3.client("sqs",
                         region_name=config.AWS_REGION).send_message(
                QueueUrl=config.PROCESSING_QUEUE_URL,
                MessageBody=json.dumps({
                    "jobId": job_id,
                    "userId": user_id,
                    "bucket": config.ORIGINAL_BUCKET,
                    "key": item["originalKey"],
                    "retry": True,
                }),
            )
        jobs.transition_status(job_id, "PENDING", table=table)
    except Exception as exc:
        raise ApiError(500, f"Could not re-queue job: {exc}") from exc
    return 200, {"job": _public_job(jobs.get_job(job_id, table=table))}


def _public_job(item: dict) -> dict:
    """Job representation returned to the frontend (no internal fields).

    DynamoDB returns Numbers as ``decimal.Decimal`` — cast them to
    plain ints here, otherwise ``json.dumps`` in the handler raises
    ``TypeError: Object of type Decimal is not JSON serializable``
    and every list/get call fails with a 500 (seen live on /jobs).
    """
    def _int(value):
        return int(value) if value is not None else None

    return {
        "jobId": item["jobId"],
        "status": item["status"],
        "originalFilename": item.get("originalFilename"),
        "mediaType": item.get("mediaType"),
        "originalSizeBytes": _int(item.get("originalSizeBytes")),
        "processedSizeBytes": _int(item.get("processedSizeBytes")),
        "outputs": [
            {**out, "sizeBytes": _int(out.get("sizeBytes"))}
            if isinstance(out, dict) else out
            for out in (item.get("outputs") or [])
        ],
        "errorMessage": item.get("errorMessage"),
        "processingOptions": item.get("processingOptions") or {},
        "createdAt": item.get("createdAt"),
        "updatedAt": item.get("updatedAt"),
        "processingStartedAt": item.get("processingStartedAt"),
        "processingDurationMs": _int(item.get("processingDurationMs")),
    }


# --- Router ---------------------------------------------------------------
def route(method: str, path: str, query: dict | None, body: dict | None,
          user_id: str, table=None) -> tuple[int, dict]:
    """Dispatch (method, path) to the endpoint functions above."""
    parts = [p for p in (path or "/").split("/") if p]
    try:
        if method == "POST" and parts == ["uploads"]:
            return create_upload(body or {}, user_id, table=table)
        if method == "GET" and parts == ["jobs"]:
            return list_jobs(user_id, query, table=table)
        if method == "GET" and parts == ["stats"]:
            return get_stats(user_id, table=table)
        if method == "GET" and parts == ["stats", "system"]:
            return get_system_stats(user_id, table=table)
        if method == "GET" and parts == ["conversions"]:
            return get_conversions(user_id, table=table)
        if method == "POST" and parts == ["downloads", "zip"]:
            return create_download_zip(body or {}, user_id, table=table)
        if method == "GET" and len(parts) == 2 and parts[0] == "jobs":
            return get_job_endpoint(parts[1], user_id, table=table)
        if method == "GET" and len(parts) == 3 and parts[0] == "jobs" \
                and parts[2] == "download":
            return download_job(parts[1], user_id, table=table)
        if method == "POST" and len(parts) == 3 and parts[0] == "jobs" \
                and parts[2] == "retry":
            return retry_job(parts[1], user_id, table=table)
        raise ApiError(404, f"No route for {method} /{'/'.join(parts)}")
    except ApiError:
        raise
    except Exception as exc:  # never leak internals to the client
        raise ApiError(500, "Internal server error") from exc
