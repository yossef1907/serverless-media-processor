"""Job-status Lambda.

Lightweight read endpoint for frontend polling (GET /jobs/{id}).
Reuses the same ownership-checked logic as the API Lambda so the two
can never drift apart. Intended to be wired to API Gateway as an
alternative to the monolithic ApiHandler, or invoked directly.
"""
import json

from functions.upload.api import ApiError, get_job_endpoint


def _user_id(event: dict):
    ctx = event.get("requestContext") or {}
    auth = ctx.get("authorizer") or {}
    claims = auth.get("claims") or {}
    return claims.get("sub") or claims.get("username") or \
        auth.get("principalId")


def lambda_handler(event, context):
    path_params = event.get("pathParameters") or {}
    job_id = path_params.get("id") or path_params.get("jobId")
    if not job_id:
        return {"statusCode": 400,
                "body": json.dumps({"error": "job id is required"})}
    try:
        status, payload = get_job_endpoint(job_id, _user_id(event))
        return {"statusCode": status, "body": json.dumps(payload)}
    except ApiError as exc:
        return {"statusCode": exc.status,
                "body": json.dumps({"error": exc.message})}
    except Exception:
        return {"statusCode": 500,
                "body": json.dumps({"error": "Internal server error"})}
