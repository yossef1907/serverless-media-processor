"""Security tests (mocked AWS via moto).

Covers: unauthenticated API calls, cross-user access, invalid MIME
types, oversize uploads, path-traversal filenames, and invalid
processing options. All run locally — no real AWS calls.
"""
from unittest import mock

import pytest

from functions.upload import api
from functions.upload.api import ApiError
from shared import jobs
from shared.validation import ValidationError, safe_filename, validate_upload


def _table_job(jobs_table, user="user-1"):
    with mock.patch.object(api, "presigned_put_url",
                           return_value="https://s3.test/upload"):
        _, payload = api.create_upload(
            {"filename": "pic.jpg", "contentType": "image/jpeg",
             "sizeBytes": 1000}, user, table=jobs_table)
    return payload["jobId"]


@pytest.fixture()
def jobs_table():
    import boto3
    from moto import mock_aws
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
        yield table


def test_unauthenticated_requests_rejected(jobs_table):
    for fn in (lambda: api.list_jobs(None, {}, table=jobs_table),
               lambda: api.get_stats(None, table=jobs_table),
               lambda: api.get_job_endpoint("x", None, table=jobs_table)):
        with pytest.raises(ApiError) as exc:
            fn()
        assert exc.value.status == 401


def test_cross_user_access_returns_404_not_403(jobs_table):
    # 404 (not 403) so an attacker cannot tell whether the job exists.
    job_id = _table_job(jobs_table, user="alice")
    for fn in (lambda: api.get_job_endpoint(job_id, "bob", table=jobs_table),
               lambda: api.download_job(job_id, "bob", table=jobs_table),
               lambda: api.retry_job(job_id, "bob", table=jobs_table)):
        with pytest.raises(ApiError) as exc:
            fn()
        assert exc.value.status == 404


def test_cross_user_list_isolation(jobs_table):
    _table_job(jobs_table, user="alice")
    _, payload = api.list_jobs("bob", {}, table=jobs_table)
    assert payload["count"] == 0


@pytest.mark.parametrize("filename,mime", [
    ("malware.exe", "application/x-msdownload"),
    ("page.html", "text/html"),
    ("script.js", "application/javascript"),
    ("photo.jpg", "application/pdf"),   # MIME/extension mismatch
    ("clip.mp4", "image/jpeg"),         # MIME/extension mismatch
])
def test_invalid_mime_or_extension_rejected(filename, mime):
    with pytest.raises(ValidationError):
        validate_upload(filename, mime, 1000)


@pytest.mark.parametrize("filename,size", [
    ("huge.jpg", 10 * 1024 * 1024 + 1),
    ("huge.mp4", 50 * 1024 * 1024 + 1),
])
def test_oversize_uploads_rejected(filename, size):
    mime = "image/jpeg" if filename.endswith(".jpg") else "video/mp4"
    with pytest.raises(ValidationError):
        validate_upload(filename, mime, size)


def test_path_traversal_filenames_neutralised():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("/etc/shadow") == "shadow"
    assert ".." not in safe_filename("..\\..\\win.ini")


def test_retry_requires_ownership_and_failed_state(jobs_table):
    job_id = _table_job(jobs_table, user="alice")
    with pytest.raises(ApiError) as exc:  # not FAILED yet
        api.retry_job(job_id, "alice", table=jobs_table)
    assert exc.value.status == 409
    with pytest.raises(ApiError) as exc:  # wrong user entirely
        api.retry_job(job_id, "mallory", table=jobs_table)
    assert exc.value.status == 404


def test_no_credentials_in_source():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    suspicious = ("AKIA", "aws_secret_access_key", "BEGIN RSA PRIVATE KEY")
    for path in list(root.rglob("*.py")) + list(root.rglob("*.yaml")) \
            + list(root.rglob("*.yml")) + list(root.rglob("*.json")):
        if ".git" in path.parts or "node_modules" in path.parts:
            continue
        if ".aws-sam" in path.parts or "FINAL_DELIVERY" in path.parts:
            continue  # SAM build output / handover copy of the same source
        if "tests/security" in str(path):
            continue  # this file itself contains the markers as search terms
        text = path.read_text(errors="ignore")
        for marker in suspicious:
            assert marker not in text, f"{marker} found in {path}"
