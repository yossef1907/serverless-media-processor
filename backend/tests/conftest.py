"""Pytest configuration for the backend.

Sets dummy AWS env vars (no real credentials — moto intercepts all
boto3 calls) and puts ``backend/`` on sys.path so ``shared`` and
``functions`` packages import as they do in the Lambda runtime.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("AWS_REGION", "eu-central-1")
os.environ.setdefault("AWS_DEFAULT_REGION", "eu-central-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("JOBS_TABLE", "Jobs")
os.environ.setdefault("ORIGINAL_BUCKET", "smp-original-test")
os.environ.setdefault("PROCESSED_BUCKET", "smp-processed-test")
os.environ.setdefault("ALLOWED_ORIGIN", "https://example.test")
os.environ.setdefault("PROCESSING_QUEUE_URL",
                      "https://sqs.eu-central-1.amazonaws.com/123/test-queue")


# --- Fixtures (moto mocks; no real AWS calls) ------------------------------
import boto3
import pytest
from moto import mock_aws


@pytest.fixture()
def aws_mock():
    with mock_aws():
        yield


@pytest.fixture()
def jobs_table(aws_mock):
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
                {"AttributeName": "createdAt", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }],
        BillingMode="PAY_PER_REQUEST",
    )
    return table


@pytest.fixture()
def s3_buckets(aws_mock):
    s3 = boto3.client("s3", region_name="eu-central-1")
    for bucket in ("smp-original-test", "smp-processed-test"):
        s3.create_bucket(
            Bucket=bucket,
            CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    return s3
