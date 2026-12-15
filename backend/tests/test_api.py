"""Unit tests: API routing — auth, ownership, validation, stats, retry.

Presigned URLs and SQS are stubbed (no real AWS calls); DynamoDB runs
against moto. These tests prove: unauthenticated requests fail, users
cannot see each other's jobs, invalid uploads are rejected, and the
retry flow only accepts FAILED jobs.
"""
from unittest import mock

import pytest

from functions.upload import api
from functions.upload.api import ApiError, route
from shared import jobs


def _create(user="user-1", filename="photo.jpg", table=None):
    with mock.patch.object(api, "presigned_put_url",
                           return_value="https://s3.test/upload"):
        status, payload = api.create_upload(
            {"filename": filename, "contentType": "image/jpeg",
             "sizeBytes": 2048}, user, table=table)
    assert status == 201
    return payload


def test_create_upload_returns_presigned_url(jobs_table):
    payload = _create(table=jobs_table)
    assert payload["uploadUrl"] == "https://s3.test/upload"
    assert payload["key"].startswith("uploads/user-1/")
    assert payload["key"].endswith("/photo.jpg")
    stored = jobs.get_job(payload["jobId"], table=jobs_table)
    assert stored["status"] == "UPLOADED"


def test_create_upload_requires_auth(jobs_table):
    with pytest.raises(ApiError) as exc:
        api.create_upload({"filename": "a.jpg", "contentType": "image/jpeg",
                           "sizeBytes": 10}, None, table=jobs_table)
    assert exc.value.status == 401


def test_create_upload_rejects_bad_file(jobs_table):
    with pytest.raises(ApiError) as exc:
        api.create_upload({"filename": "evil.exe",
                           "contentType": "application/octet-stream",
                           "sizeBytes": 10}, "user-1", table=jobs_table)
    assert exc.value.status == 400


def test_create_upload_rejects_oversize(jobs_table):
    with pytest.raises(ApiError) as exc:
        api.create_upload({"filename": "big.jpg", "contentType": "image/jpeg",
                           "sizeBytes": 11 * 1024 * 1024},
                          "user-1", table=jobs_table)
    assert exc.value.status == 400


def test_cross_user_job_access_denied(jobs_table):
    payload = _create(table=jobs_table)
    with pytest.raises(ApiError) as exc:
        api.get_job_endpoint(payload["jobId"], "user-2", table=jobs_table)
    assert exc.value.status == 404  # indistinguishable from missing
    with pytest.raises(ApiError):
        api.download_job(payload["jobId"], "user-2", table=jobs_table)


def test_list_and_get_jobs(jobs_table):
    p1 = _create(table=jobs_table)
    _create(filename="second.png", table=jobs_table)
    status, payload = api.list_jobs("user-1", {}, table=jobs_table)
    assert status == 200 and payload["count"] == 2
    status, payload = api.get_job_endpoint(p1["jobId"], "user-1",
                                           table=jobs_table)
    assert payload["job"]["originalFilename"] == "photo.jpg"


def test_stats_aggregates(jobs_table):
    p = _create(table=jobs_table)
    jobs.transition_status(p["jobId"], "PENDING", table=jobs_table)
    jobs.transition_status(p["jobId"], "PROCESSING", table=jobs_table)
    jobs.transition_status(p["jobId"], "COMPLETED", table=jobs_table,
                           processedSizeBytes=1024)
    status, stats = api.get_stats("user-1", table=jobs_table)
    assert stats["totalJobs"] == 1
    assert stats["completedJobs"] == 1
    assert stats["originalBytes"] == 2048
    assert stats["savedBytes"] == 1024
    assert stats["savedPercent"] == 50.0


def test_stats_savings_completed_only_and_signed(jobs_table):
    """In-flight jobs must not invent savings; a conversion that
    grows the file reports negative savings honestly."""
    done = _create(table=jobs_table)
    jobs.transition_status(done["jobId"], "PENDING", table=jobs_table)
    jobs.transition_status(done["jobId"], "PROCESSING", table=jobs_table)
    jobs.transition_status(done["jobId"], "COMPLETED", table=jobs_table,
                           processedSizeBytes=4096)
    _create(filename="inflight.png", table=jobs_table)
    status, stats = api.get_stats("user-1", table=jobs_table)
    assert stats["totalJobs"] == 2
    assert stats["originalBytes"] == 2048
    assert stats["processedBytes"] == 4096
    assert stats["savedBytes"] == -2048
    assert stats["savedPercent"] == -100.0


def test_system_stats_route_exists(jobs_table):
    """GET /stats/system routes (no metrics configured in tests, so
    only generatedAt is returned — the endpoint itself must exist)."""
    status, payload = route("GET", "/stats/system", {}, {}, "user-1",
                            table=jobs_table)
    assert status == 200
    assert payload["generatedAt"]


def test_system_stats_with_fake_clients(monkeypatch, jobs_table):
    """CloudWatch + SQS numbers flow through with the Monitoring
    page's field names."""
    from shared import config

    class FakeCW:
        def get_metric_statistics(self, **kw):
            stat = kw["Statistics"][0]
            return {"Datapoints": [{stat: 7}]}

    class FakeSQS:
        def get_queue_attributes(self, **kw):
            return {"Attributes": {
                "ApproximateNumberOfMessages": "3",
                "ApproximateNumberOfMessagesNotVisible": "1",
                "ApproximateAgeOfOldestMessage": "42"}}

    monkeypatch.setattr(config, "PROCESSOR_FUNCTION_NAME", "test-processor")
    monkeypatch.setattr(config, "PROCESSING_QUEUE_URL",
                        "https://sqs.test/queue")
    status, payload = api.get_system_stats(
        "user-1", table=jobs_table, cloudwatch=FakeCW(), sqs=FakeSQS())
    assert status == 200
    assert payload["lambdaInvocations"] == 7
    assert payload["lambdaErrors"] == 7
    assert payload["sqsMessagesAvailable"] == 3
    assert payload["sqsMessagesInFlight"] == 1
    assert payload["sqsOldestMessageAgeSeconds"] == 42


def test_retry_only_failed_jobs(jobs_table):
    p = _create(table=jobs_table)
    with pytest.raises(ApiError) as exc:
        api.retry_job(p["jobId"], "user-1", table=jobs_table)
    assert exc.value.status == 409
    jobs.transition_status(p["jobId"], "PENDING", table=jobs_table)
    jobs.transition_status(p["jobId"], "PROCESSING", table=jobs_table)
    jobs.transition_status(p["jobId"], "FAILED", table=jobs_table,
                           errorMessage="boom")
    # No PROCESSING_QUEUE_URL patch: retry still completes via PENDING
    # transition when the queue send is skipped (queue URL unset in test
    # env would skip; here it is set, so stub the SQS client).
    with mock.patch("boto3.client") as mock_client:
        status, payload = api.retry_job(p["jobId"], "user-1",
                                        table=jobs_table)
    assert status == 200
    assert payload["job"]["status"] == "PENDING"


def test_unknown_route_404(jobs_table):
    with pytest.raises(ApiError) as exc:
        route("DELETE", "/jobs", {}, {}, "user-1", table=jobs_table)
    assert exc.value.status == 404


def test_download_returns_presigned_urls(jobs_table):
    p = _create(table=jobs_table)
    with mock.patch.object(api, "presigned_get_url",
                           return_value="https://s3.test/download"):
        status, payload = api.download_job(p["jobId"], "user-1",
                                           table=jobs_table)
    assert status == 200
    assert payload["files"][0]["label"] == "original"
    assert payload["files"][0]["url"] == "https://s3.test/download"


def test_download_skips_inline_metadata_output(jobs_table):
    """Completed video jobs carry a metadata output with no S3 key
    (inline JSON). Download must skip it instead of presigning an
    empty key — boto3 rejects Key='' and the whole endpoint 500s
    with 'Internal server error'."""
    p = _create(table=jobs_table)
    item = jobs.get_job(p["jobId"], table=jobs_table)
    item["status"] = "COMPLETED"
    item["outputs"] = [
        {"label": "thumbnail", "key": "processed/user-1/x/thumbnail.jpg",
         "sizeBytes": 1000},
        {"label": "compressed", "key": "processed/user-1/x/compressed.mp4",
         "sizeBytes": 2000},
        {"label": "metadata", "key": "", "sizeBytes": 0},
    ]
    jobs_table.put_item(Item=item)
    with mock.patch.object(api, "presigned_get_url",
                           return_value="https://s3.test/download") as presign:
        status, payload = api.download_job(p["jobId"], "user-1",
                                           table=jobs_table)
    assert status == 200
    assert {f["label"] for f in payload["files"]} == {
        "original", "thumbnail", "compressed"}
    assert all(f["url"] == "https://s3.test/download"
               for f in payload["files"])
    assert all(call.args[1] != "" for call in presign.call_args_list)
