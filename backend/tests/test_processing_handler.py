"""Integration-style tests: SQS handler end-to-end against moto S3+DynamoDB.

Covers the full upload -> queue -> process -> DynamoDB -> S3 outputs
path (mocked AWS), duplicate-delivery idempotency, permanent-failure
handling, and malformed-message redrive (batchItemFailures).
"""
import io
import json

import boto3
import pytest
from PIL import Image

from functions.processing import handler
from shared import jobs
from tests.test_processing import make_jpeg


def _sqs_event(job_id, user_id="user-1", key=None, bucket="smp-original-test"):
    return {"Records": [{
        "messageId": "msg-1",
        "body": json.dumps({
            "jobId": job_id, "userId": user_id,
            "bucket": bucket,
            "key": key or f"uploads/{user_id}/{job_id}/photo.jpg"}),
    }]}


def _seed_job(jobs_table, job_id="job-1", user_id="user-1"):
    return jobs.create_job({
        "jobId": job_id, "userId": user_id, "originalFilename": "photo.jpg",
        "mediaType": "image", "originalSizeBytes": 1234,
        "originalKey": f"uploads/{user_id}/{job_id}/photo.jpg",
        "processingOptions": {"sizes": ["thumbnail", "medium"],
                              "format": "jpeg", "quality": 80,
                              "watermark_text": None},
    }, table=jobs_table)


def test_handler_processes_image_end_to_end(jobs_table, s3_buckets):
    _seed_job(jobs_table)
    s3_buckets.put_object(Bucket="smp-original-test",
                          Key="uploads/user-1/job-1/photo.jpg",
                          Body=make_jpeg(1600, 1200))
    result = handler.lambda_handler(_sqs_event("job-1"), None)
    assert result == {"batchItemFailures": []}

    stored = jobs.get_job("job-1", table=jobs_table)
    assert stored["status"] == "COMPLETED"
    assert stored["processedSizeBytes"] > 0
    assert stored["processingDurationMs"] is not None
    labels = {o["label"] for o in stored["outputs"]}
    assert labels == {"thumbnail", "medium"}

    s3 = boto3.client("s3", region_name="eu-central-1")
    for out in stored["outputs"]:
        head = s3.head_object(Bucket="smp-processed-test", Key=out["key"])
        assert head["ContentLength"] == out["sizeBytes"]
        assert out["key"].startswith("processed/user-1/job-1/")


def test_duplicate_delivery_is_skipped(jobs_table, s3_buckets):
    _seed_job(jobs_table)
    s3_buckets.put_object(Bucket="smp-original-test",
                          Key="uploads/user-1/job-1/photo.jpg",
                          Body=make_jpeg(800, 600))
    event = _sqs_event("job-1")
    handler.lambda_handler(event, None)
    first = jobs.get_job("job-1", table=jobs_table)
    handler.lambda_handler(event, None)  # redelivery
    second = jobs.get_job("job-1", table=jobs_table)
    assert second["status"] == "COMPLETED"
    assert second["outputs"] == first["outputs"]
    assert second["processedSizeBytes"] == first["processedSizeBytes"]


def test_corrupt_image_marks_job_failed_not_retry(jobs_table, s3_buckets):
    _seed_job(jobs_table)
    s3_buckets.put_object(Bucket="smp-original-test",
                          Key="uploads/user-1/job-1/photo.jpg",
                          Body=b"not an image at all")
    result = handler.lambda_handler(_sqs_event("job-1"), None)
    assert result == {"batchItemFailures": []}  # consumed, not redriven
    stored = jobs.get_job("job-1", table=jobs_table)
    assert stored["status"] == "FAILED"
    assert "decode" in stored["errorMessage"].lower()


def test_malformed_message_goes_to_batch_failures(jobs_table):
    event = {"Records": [{"messageId": "bad-1", "body": "not json{{{"}]}
    result = handler.lambda_handler(event, None)
    assert result == {"batchItemFailures": [{"itemIdentifier": "bad-1"}]}


def test_s3_event_notification_shape(jobs_table, s3_buckets):
    _seed_job(jobs_table)
    s3_buckets.put_object(Bucket="smp-original-test",
                          Key="uploads/user-1/job-1/photo.jpg",
                          Body=make_jpeg(800, 600))
    s3_event = {"Records": [{
        "messageId": "msg-2",
        "body": json.dumps({"Records": [{
            "s3": {"bucket": {"name": "smp-original-test"},
                   "object": {"key": "uploads/user-1/job-1/photo.jpg"}}}]})
    }]}
    result = handler.lambda_handler(s3_event, None)
    assert result == {"batchItemFailures": []}
    assert jobs.get_job("job-1", table=jobs_table)["status"] == "COMPLETED"
