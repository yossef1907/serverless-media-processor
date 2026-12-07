"""Locust load test — SAFE plan, 20 jobs maximum.

NOT RUN against AWS in this repository (no AWS account is connected;
see PROJECT_STATUS.md). Run only after deployment, with explicit
approval, against the deployed API URL:

    ID_TOKEN='<Cognito id token>' API_URL='https://<api>.execute-api.eu-central-1.amazonaws.com/dev' \
        locust -f tests/performance/locustfile.py --headless -u 5 -r 1 --run-time 5m

Plan (conservative, Free Tier safe):
- 5 concurrent users, spawn rate 1/s, max 20 uploads total (guarded by
  a shared counter — the run stops uploading after 20 jobs).
- Each upload is a small generated JPEG (~50 KB) via the presigned-URL
  flow: POST /uploads, PUT to S3, then poll GET /jobs/{id}.
- No video uploads in the load test (video processing is the expensive
  path; test it separately with 1-2 files).

What to record: total requests, success/failure counts, avg + p95
response time, Lambda invocation count and concurrent executions and
SQS ApproximateNumberOfMessagesVisible (from CloudWatch, after the run).
Do NOT invent results: if the run has not happened, the report must say so.
"""
import io
import os
import threading

from locust import HttpUser, between, task

API_URL = os.environ.get("API_URL", "")
ID_TOKEN = os.environ.get("ID_TOKEN", "")
MAX_JOBS = int(os.environ.get("MAX_JOBS", "20"))

_counter = 0
_lock = threading.Lock()


def _make_jpeg_bytes() -> bytes:
    from PIL import Image
    img = Image.new("RGB", (800, 600), (40, 90, 140))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


class MediaUser(HttpUser):
    host = API_URL
    wait_time = between(1, 3)

    def on_start(self):
        self.headers = {"Authorization": f"Bearer {ID_TOKEN}"}
        if not ID_TOKEN:
            raise RuntimeError("ID_TOKEN env var is required (Cognito id token)")

    @task(3)
    def upload_and_poll(self):
        global _counter
        with _lock:
            if _counter >= MAX_JOBS:
                return
            _counter += 1
        with self.client.post(
                "/uploads",
                json={"filename": "load-test.jpg",
                      "contentType": "image/jpeg",
                      "sizeBytes": 60000},
                headers=self.headers, catch_response=True) as resp:
            if resp.status_code != 201:
                resp.failure(f"POST /uploads -> {resp.status_code}")
                return
            data = resp.json()
        # Direct S3 PUT (bypasses the API, as in production).
        import requests
        put = requests.put(data["uploadUrl"], data=_make_jpeg_bytes(),
                           headers={"Content-Type": "image/jpeg"},
                           timeout=30)
        if put.status_code not in (200, 204):
            return
        # Poll job status a few times (near-real-time feedback path).
        for _ in range(6):
            with self.client.get(f"/jobs/{data['jobId']}",
                                 headers=self.headers,
                                 catch_response=True) as poll:
                if poll.status_code == 200 and \
                        poll.json().get("job", {}).get("status") == "COMPLETED":
                    poll.success()
                    return
            import time
            time.sleep(2)

    @task(1)
    def list_jobs(self):
        self.client.get("/jobs?limit=10", headers=self.headers)

    @task(1)
    def get_stats(self):
        self.client.get("/stats", headers=self.headers)
