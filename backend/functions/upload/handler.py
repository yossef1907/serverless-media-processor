"""API Lambda entry point (API Gateway REST + Cognito authorizer).

Adapts the API Gateway proxy event to ``api.route`` and back.
The Cognito user id (``sub`` claim) comes from the authorizer context —
never from the request body. CORS is restricted to ALLOWED_ORIGIN.
"""
import json
import logging
import traceback

from shared import config
from functions.upload.api import ApiError, route

logger = logging.getLogger(__name__)


def _cors_headers() -> dict:
    return {
        "Access-Control-Allow-Origin": config.ALLOWED_ORIGIN,
        "Access-Control-Allow-Headers":
            "Content-Type,Authorization,X-Amz-Date,X-Api-Key",
        "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        "Content-Type": "application/json",
    }


def _response(status: int, body: dict) -> dict:
    # default=str is a safety net so a stray Decimal (DynamoDB Number)
    # can never turn a successful response into a 500 again.
    return {"statusCode": status, "headers": _cors_headers(),
            "body": json.dumps(body, default=str)}


def _user_id(event: dict):
    ctx = event.get("requestContext") or {}
    auth = ctx.get("authorizer") or {}
    claims = auth.get("claims") or {}
    return claims.get("sub") or claims.get("username") or \
        auth.get("principalId")


def lambda_handler(event, context):
    method = (event.get("httpMethod") or "GET").upper()
    if method == "OPTIONS":  # CORS preflight
        return {"statusCode": 200, "headers": _cors_headers(), "body": ""}

    path = event.get("path") or "/"
    # API Gateway stage prefix (e.g. /dev/jobs) is stripped by the SAM
    # template's proxy resource; tolerate it anyway.
    for prefix in ("/dev", "/prod"):
        if path.startswith(prefix + "/"):
            path = path[len(prefix):]
            break
    query = event.get("queryStringParameters") or {}
    raw_body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        import base64
        raw_body = base64.b64decode(raw_body).decode("utf-8", "replace")
    try:
        body = json.loads(raw_body) if raw_body else {}
    except json.JSONDecodeError:
        return _response(400, {"error": "Request body must be valid JSON"})

    try:
        status, payload = route(method, path, query, body, _user_id(event))
        return _response(status, payload)
    except ApiError as exc:
        return _response(exc.status, {"error": exc.message})
    except Exception:  # pragma: no cover - defensive
        # Log the real traceback to CloudWatch — previously this was
        # swallowed, so a 500 gave no clue in the logs at all.
        logger.exception("Unhandled error in API handler")
        traceback.print_exc()
        return _response(500, {"error": "Internal server error"})
