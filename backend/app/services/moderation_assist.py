import os
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.services.aws_storage import aws_region


@lru_cache(maxsize=1)
def _rekognition_client():
    return boto3.client("rekognition", region_name=aws_region(), config=Config(retries={"max_attempts": 3}))


def _enabled() -> bool:
    return os.getenv("VAAYA_ENABLE_REKOGNITION_MODERATION", "").strip().lower() == "true"


def begin_assist(
    *,
    bucket: str,
    object_key: str,
    content_type: str,
    report_id: str,
    opted_in: bool,
) -> dict[str, Any]:
    if not opted_in:
        return {"status": "not_requested", "labels": []}
    if not _enabled():
        return {"status": "disabled", "labels": []}

    try:
        client = _rekognition_client()
        s3_object = {"Bucket": bucket, "Name": object_key}
        if content_type in {"image/jpeg", "image/png"}:
            result = client.detect_moderation_labels(
                Image={"S3Object": s3_object},
                MinConfidence=70,
            )
            labels = [
                {
                    "name": item.get("Name", "Unknown"),
                    "parent_name": item.get("ParentName"),
                    "confidence": round(float(item.get("Confidence", 0)), 2),
                    "timestamp_ms": None,
                }
                for item in result.get("ModerationLabels", [])[:30]
            ]
            return {
                "status": "completed",
                "labels": labels,
                "model_version": result.get("ModerationModelVersion"),
            }
        if content_type == "video/mp4":
            result = client.start_content_moderation(
                Video={"S3Object": s3_object},
                MinConfidence=70,
                ClientRequestToken=report_id.replace("-", "")[:64],
                JobTag=report_id,
            )
            return {"status": "in_progress", "labels": [], "job_id": result["JobId"]}
        return {"status": "unavailable", "labels": []}
    except (BotoCoreError, ClientError, KeyError, ValueError):
        return {"status": "unavailable", "labels": []}


def refresh_video_assist(job_id: str) -> dict[str, Any]:
    try:
        client = _rekognition_client()
        labels: list[dict[str, Any]] = []
        next_token: str | None = None
        result: dict[str, Any] = {}
        for _ in range(5):
            request: dict[str, Any] = {"JobId": job_id, "MaxResults": 100}
            if next_token:
                request["NextToken"] = next_token
            result = client.get_content_moderation(**request)
            for item in result.get("ModerationLabels", []):
                label = item.get("ModerationLabel", {})
                labels.append(
                    {
                        "name": label.get("Name", "Unknown"),
                        "parent_name": label.get("ParentName"),
                        "confidence": round(float(label.get("Confidence", 0)), 2),
                        "timestamp_ms": item.get("Timestamp"),
                    }
                )
                if len(labels) >= 100:
                    break
            if len(labels) >= 100:
                break
            next_token = result.get("NextToken")
            if not next_token:
                break

        job_status = result.get("JobStatus", "IN_PROGRESS")
        status = {
            "SUCCEEDED": "completed",
            "FAILED": "failed",
            "IN_PROGRESS": "in_progress",
        }.get(job_status, "in_progress")
        return {
            "status": status,
            "labels": labels,
            "model_version": result.get("ModerationModelVersion"),
        }
    except (BotoCoreError, ClientError, ValueError):
        return {"status": "unavailable", "labels": []}
