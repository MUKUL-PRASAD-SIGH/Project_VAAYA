import os
from functools import lru_cache

import boto3
from botocore.config import Config


class StorageNotConfiguredError(RuntimeError):
    pass


def _setting(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def require_report_storage() -> tuple[str, str, str]:
    bucket = _setting("VAAYA_MEDIA_BUCKET")
    reports_table = _setting("VAAYA_REPORTS_TABLE")
    uploads_table = _setting("VAAYA_UPLOADS_TABLE")
    if not bucket or not reports_table or not uploads_table:
        raise StorageNotConfiguredError(
            "Community reports need a private media bucket and the VAAYA reports and upload-session tables."
        )
    return bucket, reports_table, uploads_table


def aws_region() -> str:
    return _setting("AWS_REGION") or _setting("AWS_DEFAULT_REGION") or "ap-south-1"


def transaction_client():
    # Transaction payloads already contain DynamoDB AttributeValues.
    return boto3.client("dynamodb", region_name=aws_region())


@lru_cache(maxsize=1)
def s3_client():
    return boto3.client("s3", region_name=aws_region(), config=Config(signature_version="s3v4"))


@lru_cache(maxsize=1)
def dynamodb_resource():
    return boto3.resource("dynamodb", region_name=aws_region())


def media_bucket() -> str:
    bucket, _, _ = require_report_storage()
    return bucket
