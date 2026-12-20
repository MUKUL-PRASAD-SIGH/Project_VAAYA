from typing import Any
import base64
import hashlib

from botocore.exceptions import BotoCoreError, ClientError

from app.services.aws_storage import media_bucket, s3_client

UPLOAD_URL_TTL_SECONDS = 600
MEDIA_URL_TTL_SECONDS = 300


class InvalidUploadedMediaError(RuntimeError):
    pass


def create_upload_url(record: dict[str, Any]) -> str:
    return s3_client().generate_presigned_url(
        "put_object",
        Params={
            "Bucket": media_bucket(),
            "Key": record["object_key"],
            "ContentType": record["content_type"],
            "ChecksumSHA256": record["checksum_sha256"],
        },
        ExpiresIn=UPLOAD_URL_TTL_SECONDS,
        HttpMethod="PUT",
    )


def _sniff_content_type(payload: bytes) -> str | None:
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "image/webp"
    if len(payload) >= 12 and payload[4:8] == b"ftyp":
        return "video/mp4"
    return None


def verify_uploaded_media(record: dict[str, Any]) -> None:
    client = s3_client()
    bucket = media_bucket()
    try:
        head = client.head_object(
            Bucket=bucket,
            Key=record["object_key"],
            ChecksumMode="ENABLED",
        )
        if head.get("ContentLength") != record["size_bytes"]:
            raise InvalidUploadedMediaError("Uploaded file size did not match the upload request.")
        if head.get("ContentType") != record["content_type"]:
            raise InvalidUploadedMediaError("Uploaded file type did not match the upload request.")
        checksum = head.get("ChecksumSHA256")
        if checksum is None:
            digest = hashlib.sha256()
            with client.get_object(Bucket=bucket, Key=record["object_key"], IfMatch=head["ETag"])["Body"] as stream:
                while chunk := stream.read(65536):
                    digest.update(chunk)
            checksum = base64.b64encode(digest.digest()).decode()
        if checksum != record["checksum_sha256"]:
            raise InvalidUploadedMediaError("Uploaded file checksum could not be confirmed.")

        sample = client.get_object(
            Bucket=bucket,
            Key=record["object_key"],
            Range="bytes=0-511",
        )
        actual_type = _sniff_content_type(sample["Body"].read(512))
        if actual_type != record["content_type"]:
            raise InvalidUploadedMediaError("File contents do not match the selected image or video type.")
    except InvalidUploadedMediaError:
        raise
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code in {"NoSuchKey", "NotFound", "404"}:
            raise InvalidUploadedMediaError("The uploaded file is not present in private storage yet.") from error
        raise
    except BotoCoreError:
        raise
    except OSError as error:
        raise InvalidUploadedMediaError("The uploaded file could not be verified in private storage.") from error


def promote_uploaded_media(record: dict[str, Any], report_id: str) -> str:
    bucket = media_bucket()
    permanent_key = f"community-reports/records/{record['destination_id']}/{report_id}"
    s3_client().copy_object(
        Bucket=bucket,
        Key=permanent_key,
        CopySource={"Bucket": bucket, "Key": record["object_key"]},
        MetadataDirective="COPY",
    )
    return permanent_key


def promote_mission_evidence_media(record: dict[str, Any], evidence_id: str) -> str:
    bucket = media_bucket()
    permanent_key = f"mission-evidence/records/{record['mission_id']}/{evidence_id}"
    s3_client().copy_object(
        Bucket=bucket,
        Key=permanent_key,
        CopySource={"Bucket": bucket, "Key": record["object_key"]},
        MetadataDirective="COPY",
    )
    return permanent_key


def discard_media_object(object_key: str) -> None:
    s3_client().delete_object(Bucket=media_bucket(), Key=object_key)


def create_media_view_url(object_key: str) -> str:
    return s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": media_bucket(), "Key": object_key},
        ExpiresIn=MEDIA_URL_TTL_SECONDS,
        HttpMethod="GET",
    )
