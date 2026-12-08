"""S3 helpers: presigned upload/download URLs and object helpers.

Uploads go directly from the browser to S3 via presigned PUT URLs so
large media never passes through the API Lambda. Downloads use
short-lived presigned GET URLs (default 1 h). No credentials are ever
exposed to the frontend.
"""
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from shared import config


def s3_client(region_name=None):
    region = region_name or config.AWS_REGION
    # Force the REGIONAL S3 endpoint. Without endpoint_url, boto3
    # signs presigned URLs against the global s3.amazonaws.com
    # endpoint; S3 then answers the browser's PUT with a 307 redirect
    # to the regional endpoint — and that redirect response carries
    # no CORS headers, so browsers reject the upload as a network
    # error while jobs sit at UPLOADED forever (seen live 2026-12-08:
    # curl to a boto3 presigned URL returned 307 TemporaryRedirect
    # to <bucket>.s3.eu-north-1.amazonaws.com). Virtual-hosted
    # addressing keeps the familiar <bucket>.s3.<region> URL shape.
    return boto3.client(
        "s3",
        region_name=region,
        endpoint_url=f"https://s3.{region}.amazonaws.com",
        config=Config(s3={"addressing_style": "virtual"}),
    )


def presigned_put_url(bucket: str, key: str, content_type: str,
                      expires_in: int = None) -> str:
    """Presigned PUT URL for a direct browser upload to S3."""
    client = s3_client()
    return client.generate_presigned_url(
        "put_object",
        Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=expires_in or config.PRESIGNED_URL_EXPIRY_SECONDS,
    )


def presigned_get_url(bucket: str, key: str,
                      expires_in: int = None,
                      filename: str | None = None) -> str:
    """Short-lived presigned GET URL for downloading a processed file."""
    params = {"Bucket": bucket, "Key": key}
    if filename:
        params["ResponseContentDisposition"] = (
            f'attachment; filename="{filename}"')
    return s3_client().generate_presigned_url(
        "get_object",
        Params=params,
        ExpiresIn=expires_in or config.PRESIGNED_URL_EXPIRY_SECONDS,
    )


def object_exists(bucket: str, key: str) -> bool:
    try:
        s3_client().head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "404":
            return False
        raise


def get_object_bytes(bucket: str, key: str) -> bytes:
    return s3_client().get_object(Bucket=bucket, Key=key)["Body"].read()


def put_object_bytes(bucket: str, key: str, data: bytes,
                     content_type: str) -> None:
    s3_client().put_object(Bucket=bucket, Key=key, Body=data,
                           ContentType=content_type,
                           ServerSideEncryption="AES256")


def delete_object(bucket: str, key: str) -> None:
    s3_client().delete_object(Bucket=bucket, Key=key)


def list_keys(bucket: str, prefix: str) -> list[str]:
    """All keys under a prefix (paginated)."""
    client = s3_client()
    keys, token = [], None
    while True:
        kwargs = {"Bucket": bucket, "Prefix": prefix}
        if token:
            kwargs["ContinuationToken"] = token
        page = client.list_objects_v2(**kwargs)
        keys.extend(obj["Key"] for obj in page.get("Contents", []))
        if not page.get("IsTruncated"):
            return keys
        token = page.get("NextContinuationToken")
