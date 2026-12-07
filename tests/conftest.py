"""Root conftest for tests/ — puts backend/ on sys.path (moto mocks only)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "backend"))

os.environ.setdefault("AWS_REGION", "eu-central-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("JOBS_TABLE", "Jobs")
os.environ.setdefault("ORIGINAL_BUCKET", "smp-original-test")
os.environ.setdefault("PROCESSED_BUCKET", "smp-processed-test")
os.environ.setdefault("ALLOWED_ORIGIN", "https://example.test")
