"""Unit tests: DynamoDB job store — creation, transitions, idempotency."""
import pytest

from shared import jobs


def _job(job_id="job-1", user="user-1"):
    return {"jobId": job_id, "userId": user, "originalFilename": "a.jpg",
            "mediaType": "image", "originalSizeBytes": 1234,
            "originalKey": f"uploads/{user}/{job_id}/a.jpg"}


def test_create_and_get_job(jobs_table):
    item = jobs.create_job(_job(), table=jobs_table)
    assert item["status"] == "UPLOADED"
    assert item["createdAt"] and item["updatedAt"]
    assert jobs.get_job("job-1", table=jobs_table)["userId"] == "user-1"


def test_create_duplicate_job_id_rejected(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    with pytest.raises(jobs.JobExistsError):
        jobs.create_job(_job(), table=jobs_table)


def test_valid_status_transitions(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    jobs.transition_status("job-1", "PENDING", table=jobs_table)
    jobs.transition_status("job-1", "PROCESSING", table=jobs_table)
    item = jobs.transition_status("job-1", "COMPLETED", table=jobs_table,
                                  outputs=[], processedSizeBytes=999)
    assert item["status"] == "COMPLETED"
    assert item["processedSizeBytes"] == 999
    assert item["processingDurationMs"] is not None
    assert item["processingDurationMs"] >= 0


def test_invalid_transition_rejected(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    with pytest.raises(jobs.InvalidTransitionError):
        jobs.transition_status("job-1", "COMPLETED", table=jobs_table)
    with pytest.raises(jobs.InvalidTransitionError):
        jobs.transition_status("job-1", "PROCESSING", table=jobs_table)


def test_completed_is_terminal(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    for s in ("PENDING", "PROCESSING", "COMPLETED"):
        jobs.transition_status("job-1", s, table=jobs_table)
    with pytest.raises(jobs.InvalidTransitionError):
        jobs.transition_status("job-1", "FAILED", table=jobs_table)


def test_failed_can_retry(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    jobs.transition_status("job-1", "PENDING", table=jobs_table)
    jobs.transition_status("job-1", "PROCESSING", table=jobs_table)
    jobs.transition_status("job-1", "FAILED", table=jobs_table,
                           errorMessage="boom")
    item = jobs.transition_status("job-1", "RETRYING", table=jobs_table)
    assert item["errorMessage"] is None  # cleared on retry
    jobs.transition_status("job-1", "PENDING", table=jobs_table)


def test_idempotent_reassert_same_status(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    first = jobs.transition_status("job-1", "PENDING", table=jobs_table)
    second = jobs.transition_status("job-1", "PENDING", table=jobs_table)
    assert first["status"] == second["status"] == "PENDING"


def test_transition_unknown_job_raises(jobs_table):
    with pytest.raises(KeyError):
        jobs.transition_status("missing", "PENDING", table=jobs_table)


def test_list_jobs_isolated_per_user(jobs_table):
    jobs.create_job(_job("job-1", "user-1"), table=jobs_table)
    jobs.create_job(_job("job-2", "user-1"), table=jobs_table)
    jobs.create_job(_job("job-3", "user-2"), table=jobs_table)
    mine = jobs.list_jobs_for_user("user-1", table=jobs_table)
    assert {j["jobId"] for j in mine} == {"job-1", "job-2"}
    assert jobs.list_jobs_for_user("user-2", table=jobs_table)[0]["jobId"] \
        == "job-3"


def test_mark_failed_never_overwrites_completed(jobs_table):
    jobs.create_job(_job(), table=jobs_table)
    for s in ("PENDING", "PROCESSING", "COMPLETED"):
        jobs.transition_status("job-1", s, table=jobs_table)
    result = jobs.mark_failed("job-1", "late error", table=jobs_table)
    assert result["status"] == "COMPLETED"


def test_mark_failed_missing_job_is_safe(jobs_table):
    assert jobs.mark_failed("nope", "x", table=jobs_table) == {}
