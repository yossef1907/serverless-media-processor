"""SQS-triggered media processing Lambda.

Trigger: SQS event source mapping on the processing queue. Each message
is either:
  * the API's job message: {"jobId", "userId", "bucket", "key"}, or
  * an S3 object-created notification (Records[].s3.bucket/object).

Flow: download original from S3 -> process (Pillow / ffmpeg) ->
upload outputs to processed/<userId>/<jobId>/ -> update DynamoDB ->
clean /tmp.

Delivery semantics: SQS is at-least-once. Duplicate delivery is safe:
a job already COMPLETED is skipped, and the DynamoDB conditional put
prevents duplicate job records. Permanent processing failures
(unsupported file, video too long) mark the job FAILED and the message
is consumed; malformed messages raise so SQS redrives them to the DLQ
after 3 attempts. Temporary AWS errors also raise for redelivery.
"""
import json
import os
import shutil
import tempfile
import urllib.parse

from shared import config, jobs
from shared.s3util import get_object_bytes, put_object_bytes
from shared.validation import ValidationError, media_type
from functions.processing.processor import process_image, process_video

TMP_PREFIX = "smp-"


def _parse_record(record: dict) -> dict:
    """Normalise an SQS record to {jobId, userId, bucket, key}."""
    body = record.get("body") or ""
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Message body is not valid JSON: {exc}") from exc

    if isinstance(payload, dict) and "jobId" in payload and "key" in payload:
        return {"jobId": payload["jobId"], "userId": payload.get("userId"),
                "bucket": payload.get("bucket") or config.ORIGINAL_BUCKET,
                "key": payload["key"]}
    # S3 sends a s3:TestEvent message when a bucket notification is
    # first configured — it is not a real upload; ignore it instead
    # of failing, retrying 3x and landing in the DLQ (seen live).
    if isinstance(payload, dict) and payload.get("Event") == "s3:TestEvent":
        return {"jobId": "", "userId": "", "bucket": "", "key": "",
                "test_event": True}
    # S3 event notification delivered via SQS.
    records = payload.get("Records") or []
    if records and records[0].get("s3"):
        s3 = records[0]["s3"]
        # S3 URL-encodes the key (spaces as %20 or +, slashes as %2F).
        # The old hand-rolled replace only handled %2F and +, so a
        # filename with spaces (e.g. "Suez Canal ... .png") kept its
        # %20s and the later S3 GetObject looked for a key that does
        # not exist. unquote_plus decodes all of them.
        key = urllib.parse.unquote_plus(s3["object"]["key"])
        parts = key.split("/")
        # uploads/<userId>/<jobId>/<filename>
        if len(parts) >= 4 and parts[0] == "uploads":
            return {"jobId": parts[2], "userId": parts[1],
                    "bucket": s3["bucket"]["name"], "key": key}
    raise ValueError(f"Unrecognised message payload: {body[:200]}")


def _process_one(msg: dict) -> None:
    if msg.get("test_event"):
        return  # S3 notification test message — nothing to process
    job_id, user_id = msg["jobId"], msg["userId"]
    job = jobs.get_job(job_id)
    if job is None:
        # S3-event path where the API record is missing (should not
        # normally happen): create the job from the S3 key.
        key_parts = msg["key"].split("/")
        filename = key_parts[-1] if key_parts else msg["key"]
        kind = media_type(filename) or "image"
        job = jobs.create_job({
            "jobId": job_id, "userId": user_id or "unknown",
            "originalFilename": filename, "mediaType": kind,
            "originalSizeBytes": 0, "originalKey": msg["key"],
        })
    if job["status"] == "COMPLETED":
        return  # duplicate delivery: already done, skip (idempotent)
    if job["status"] == "PROCESSING":
        # A concurrent invocation may be handling it — but a job that
        # has sat in PROCESSING for >10 min (Lambda timeout is 5 min)
        # is stale: its worker died or its message was consumed, and
        # without this the job would sit at PROCESSING forever (seen
        # live with two video jobs). Reprocess stale jobs; skip fresh ones.
        from datetime import datetime, timezone
        started = job.get("processingStartedAt")
        stale = started is None  # no start timestamp: treat as stale
        if started:
            try:
                started_dt = datetime.fromisoformat(
                    str(started).replace("Z", "+00:00"))
                stale = ((datetime.now(timezone.utc) - started_dt)
                         .total_seconds() >= 600)
            except ValueError:
                stale = False  # unparseable timestamp: assume in flight
        if not stale:
            return
    if job["status"] == "FAILED":
        return  # a previous attempt already failed permanently; use retry

    options = job.get("processingOptions") or {}
    # A stale PROCESSING job resumes here (PROCESSING -> PROCESSING
    # is an idempotent no-op); a fresh job goes UPLOADED -> PENDING
    # -> PROCESSING. Transitioning PROCESSING -> PENDING is not
    # allowed, so skip PENDING when resuming.
    if job["status"] != "PROCESSING":
        jobs.transition_status(job_id, "PENDING")
    jobs.transition_status(job_id, "PROCESSING")

    tmpdir = tempfile.mkdtemp(prefix=TMP_PREFIX)
    try:
        data = get_object_bytes(msg["bucket"], msg["key"])
        kind = job.get("mediaType") or media_type(msg["key"]) or "image"
        outputs = []
        total_processed = 0

        if options.get("conversion"):
            # Conversion Center job: any supported registry conversion.
            from functions.processing.converter import run_conversion
            for out in run_conversion(data, job.get("originalFilename") or msg["key"],
                                      options["conversion"], tmpdir):
                out_key = (f"processed/{job['userId']}/{job_id}/"
                           f"{out['label']}.{out['extension']}")
                put_object_bytes(config.PROCESSED_BUCKET, out_key,
                                 out["data"], out["content_type"])
                total_processed += len(out["data"])
                entry = {"label": out["label"], "key": out_key,
                         "sizeBytes": len(out["data"]),
                         "contentType": out["content_type"]}
                if "width" in out:
                    entry["width"] = out["width"]
                if "height" in out:
                    entry["height"] = out["height"]
                outputs.append(entry)
        elif kind == "image":
            for out in process_image(data, options):
                out_key = (f"processed/{job['userId']}/{job_id}/"
                           f"{out['label']}.{out['extension']}")
                put_object_bytes(config.PROCESSED_BUCKET, out_key,
                                 out["data"], out["content_type"])
                total_processed += len(out["data"])
                outputs.append({
                    "label": out["label"], "key": out_key,
                    "sizeBytes": len(out["data"]),
                    "contentType": out["content_type"],
                    "width": out["width"], "height": out["height"],
                })
        elif kind == "video":
            local = os.path.join(tmpdir, "input")
            with open(local, "wb") as fh:
                fh.write(data)
            result = process_video(local, options)
            thumb_key = (f"processed/{job['userId']}/{job_id}/"
                         "thumbnail.jpg")
            put_object_bytes(config.PROCESSED_BUCKET, thumb_key,
                             result["thumbnail"], "image/jpeg")
            total_processed += len(result["thumbnail"])
            outputs.append({"label": "thumbnail", "key": thumb_key,
                            "sizeBytes": len(result["thumbnail"]),
                            "contentType": "image/jpeg"})
            with open(result["compressed_path"], "rb") as fh:
                compressed = fh.read()
            ext = result.get("format", "mp4")
            comp_key = (f"processed/{job['userId']}/{job_id}/"
                        f"compressed.{ext}")
            put_object_bytes(config.PROCESSED_BUCKET, comp_key, compressed,
                             f"video/{ext}")
            total_processed += len(compressed)
            outputs.append({"label": "compressed", "key": comp_key,
                            "sizeBytes": len(compressed),
                            "contentType": f"video/{ext}"})
            meta = result["metadata"]
            outputs.append({"label": "metadata", "key": "",
                            "sizeBytes": 0, "contentType": "application/json",
                            "width": meta.get("width"),
                            "height": meta.get("height")})
        else:
            raise ValidationError(f"Unsupported media type: {kind}")

        jobs.transition_status(job_id, "COMPLETED", outputs=outputs,
                               processedSizeBytes=total_processed)
    except ValidationError as exc:
        # Permanent failure: record it and consume the message.
        jobs.mark_failed(job_id, str(exc))
    except FileNotFoundError as exc:
        # ffmpeg/ffprobe binary missing: the FFmpeg Lambda layer is
        # not attached. Retrying cannot fix that, and without this
        # the job would sit at PROCESSING forever (the SQS redelivery
        # sees PROCESSING and returns early). Fail loudly instead.
        jobs.mark_failed(
            job_id,
            f"Video processing needs ffmpeg/ffprobe ({exc}) — attach "
            "the FFmpeg Lambda layer (deployment guide §6).")
    except jobs.InvalidTransitionError:
        raise  # state raced with another invocation: redeliver safely
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def lambda_handler(event, context):
    """SQS batch handler. Returns batchItemFailures for poison messages."""
    failures = []
    for record in event.get("Records", []):
        try:
            _process_one(_parse_record(record))
        except Exception as exc:
            # Malformed message or transient AWS error: let SQS retry;
            # after 3 receives the DLQ redrive policy takes over.
            print(f"Record failed, will retry via SQS: {exc}")
            failures.append(
                {"itemIdentifier": record.get("messageId")})
    return {"batchItemFailures": failures}
