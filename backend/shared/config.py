"""Configuration for Serverless Media Processor Lambdas.

All configuration comes from environment variables (set by the SAM
template). No secrets, credentials, passwords or API keys are stored
here or anywhere in source code. AWS credentials are supplied by the
Lambda execution role at runtime.
"""
import os


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


# --- Storage ---------------------------------------------------------------
ORIGINAL_BUCKET = _get("ORIGINAL_BUCKET")
PROCESSED_BUCKET = _get("PROCESSED_BUCKET")
FRONTEND_BUCKET = _get("FRONTEND_BUCKET")

# --- Database / queue ------------------------------------------------------
JOBS_TABLE = _get("JOBS_TABLE")
PROCESSING_QUEUE_URL = _get("PROCESSING_QUEUE_URL")

# --- Auth / API ------------------------------------------------------------
USER_POOL_ID = _get("USER_POOL_ID")
USER_POOL_CLIENT_ID = _get("USER_POOL_CLIENT_ID")
ALLOWED_ORIGIN = _get("ALLOWED_ORIGIN", "*")
AWS_REGION = _get("AWS_REGION") or _get("AWS_DEFAULT_REGION", "eu-north-1")

# --- Limits (must match validation.py and the SAM template) -----------------
MAX_IMAGE_MB = _get_int("MAX_IMAGE_MB", 10)
MAX_VIDEO_MB = _get_int("MAX_VIDEO_MB", 50)
MAX_VIDEO_SECONDS = _get_int("MAX_VIDEO_SECONDS", 60)
PRESIGNED_URL_EXPIRY_SECONDS = _get_int("PRESIGNED_URL_EXPIRY_SECONDS", 3600)

# --- Processing defaults ----------------------------------------------------
DEFAULT_QUALITY = _get_int("DEFAULT_QUALITY", 80)
THUMBNAIL_SIZE = _get_int("THUMBNAIL_SIZE", 300)
MEDIUM_SIZE = _get_int("MEDIUM_SIZE", 800)
LARGE_SIZE = _get_int("LARGE_SIZE", 1600)

# --- Monitoring ------------------------------------------------------------
PROCESSOR_FUNCTION_NAME = _get("PROCESSOR_FUNCTION_NAME")

ENVIRONMENT = _get("ENVIRONMENT", "dev")
