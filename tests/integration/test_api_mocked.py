"""Mocked integration tests (moto S3 + DynamoDB, no real AWS).

Proves the whole flow end to end: API creates a job + presigned URL,
the object lands in the original bucket, the SQS handler processes it,
and the API then reports COMPLETED with downloadable outputs.
"""
import io
import json
from unittest import mock

import boto3
import pytest
from moto import mock_aws
from PIL import Image

from functions.processing import handler as proc_handler
from functions.upload import api
from shared import jobs


def _make_jpeg(width=800, height=600):
    img = Image.new("RGB", (width, height), (10, 100, 160))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


@pytest.fixture()
def env():
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="eu-central-1")
        table = dynamodb.create_table(
            TableName="Jobs",
            KeySchema=[{"AttributeName": "jobId", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "jobId", "AttributeType": "S"},
                {"AttributeName": "userId", "AttributeType": "S"},
                {"AttributeName": "createdAt", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[{
                "IndexName": "userId-createdAt-index",
                "KeySchema": [
                    {"AttributeName": "userId", "KeyType": "HASH"},
                    {"AttributeName": "createdAt", "KeyType": "RANGE"}],
                "Projection": {"ProjectionType": "ALL"}}],
            BillingMode="PAY_PER_REQUEST")
        s3 = boto3.client("s3", region_name="eu-central-1")
        for bucket in ("smp-original-test", "smp-processed-test"):
            s3.create_bucket(
                Bucket=bucket,
                CreateBucketConfiguration={
                    "LocationConstraint": "eu-central-1"})
        yield {"table": table, "s3": s3}


def test_full_upload_process_retrieve_flow(env):
    table, s3 = env["table"], env["s3"]
    with mock.patch.object(api, "presigned_put_url",
                           return_value="https://s3.test/upload"):
        status, created = api.create_upload(
            {"filename": "holiday.jpg", "contentType": "image/jpeg",
             "sizeBytes": 50000,
             "processingOptions": {"sizes": ["thumbnail", "medium"],
                                   "format": "jpeg", "quality": 80}},
            "user-1", table=table)
    assert status == 201
    job_id = created["jobId"]

    # Simulate the browser PUT to the presigned URL.
    data = _make_jpeg()
    s3.put_object(Bucket="smp-original-test", Key=created["key"], Body=data)

    # Simulate the SQS delivery of the S3 event.
    event = {"Records": [{"messageId": "m1", "body": json.dumps({
        "jobId": job_id, "userId": "user-1",
        "bucket": "smp-original-test", "key": created["key"]})}]}
    assert proc_handler.lambda_handler(event, None) == {"batchItemFailures": []}

    status, payload = api.get_job_endpoint(job_id, "user-1", table=table)
    assert payload["job"]["status"] == "COMPLETED"
    assert len(payload["job"]["outputs"]) == 2
    assert payload["job"]["processedSizeBytes"] > 0

    with mock.patch.object(api, "presigned_get_url",
                           return_value="https://s3.test/dl"):
        status, dl = api.download_job(job_id, "user-1", table=table)
    assert status == 200
    assert all(f["url"] == "https://s3.test/dl" for f in dl["files"])
    assert {f["label"] for f in dl["files"]} == {"original", "thumbnail",
                                                 "medium"}


def test_failed_job_can_be_retried_end_to_end(env):
    table, s3 = env["table"], env["s3"]
    with mock.patch.object(api, "presigned_put_url",
                           return_value="https://s3.test/upload"):
        _, created = api.create_upload(
            {"filename": "broken.jpg", "contentType": "image/jpeg",
             "sizeBytes": 100}, "user-1", table=table)
    job_id = created["jobId"]
    s3.put_object(Bucket="smp-original-test", Key=created["key"],
                  Body=b"not an image")
    event = {"Records": [{"messageId": "m1", "body": json.dumps({
        "jobId": job_id, "userId": "user-1",
        "bucket": "smp-original-test", "key": created["key"]})}]}
    proc_handler.lambda_handler(event, None)
    assert jobs.get_job(job_id, table=table)["status"] == "FAILED"

    with mock.patch("boto3.client"):
        status, payload = api.retry_job(job_id, "user-1", table=table)
    assert status == 200 and payload["job"]["status"] == "PENDING"
