from base64 import b64encode
from hashlib import sha256
from io import BytesIO
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, ImageOps, UnidentifiedImageError

from app.services.aws_storage import media_bucket, s3_client

UPLOAD_URL_TTL_SECONDS = 600
MEDIA_URL_TTL_SECONDS = 300
MAX_IMAGE_PIXELS = 16_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

_PIL_FORMATS = {
    "image/jpeg": ("JPEG", {"quality": 90, "optimize": True}),
    "image/png": ("PNG", {"optimize": True}),
    "image/webp": ("WEBP", {"quality": 90}),
}


class InvalidUploadedMediaError(RuntimeError):
    pass


def create_upload_url(record: dict[str, Any]) -> str:
    return s3_client().generate_presigned_url(
        "put_object",
        Params={
            "Bucket": media_bucket(),
            "Key": record["object_key"],
            "ContentType": record["content_type"],
            "ContentLength": int(record["size_bytes"]),
            "ChecksumSHA256": record["checksum_sha256"],
        },
        ExpiresIn=UPLOAD_URL_TTL_SECONDS,
        HttpMethod="PUT",
    )


def sanitize_image_bytes(raw_bytes: bytes, content_type: str) -> bytes:
    """Re-encode JPEG/PNG/WebP bytes in C without EXIF, GPS, XMP, or IPTC metadata."""
    target_format, save_kwargs = _PIL_FORMATS[content_type]
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            transposed = ImageOps.exif_transpose(img)
            if target_format == "JPEG" and transposed.mode not in {"RGB", "L"}:
                transposed = transposed.convert("RGB")
            elif target_format == "PNG" and transposed.mode == "P":
                transposed = transposed.convert("RGBA")
            transposed.info.clear()
            output = BytesIO()
            transposed.save(output, format=target_format, **save_kwargs)
            return output.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise InvalidUploadedMediaError("The uploaded image could not be decoded safely.") from error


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
        if head.get("ChecksumSHA256") != record["checksum_sha256"]:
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


def _promote_media(record: dict[str, Any], permanent_key: str) -> str:
    """Promote incoming media to permanent storage, stripping EXIF/GPS metadata on images."""
    client = s3_client()
    bucket = media_bucket()
    content_type = record["content_type"]

    if content_type in _PIL_FORMATS:
        obj = client.get_object(Bucket=bucket, Key=record["object_key"])
        expected_size = int(record["size_bytes"])
        raw = obj["Body"].read(expected_size + 1)
        if len(raw) != expected_size:
            raise InvalidUploadedMediaError("Uploaded file size changed before promotion.")
        cleaned = sanitize_image_bytes(raw, content_type)
        cleaned_checksum = b64encode(sha256(cleaned).digest()).decode("ascii")
        client.put_object(
            Bucket=bucket,
            Key=permanent_key,
            Body=cleaned,
            ContentType=content_type,
            ChecksumSHA256=cleaned_checksum,
        )
        return permanent_key

    client.copy_object(
        Bucket=bucket,
        Key=permanent_key,
        CopySource={"Bucket": bucket, "Key": record["object_key"]},
        MetadataDirective="REPLACE",
        ContentType=content_type,
    )
    return permanent_key


def promote_uploaded_media(record: dict[str, Any], report_id: str) -> str:
    return _promote_media(record, f"community-reports/records/{record['destination_id']}/{report_id}")


def promote_mission_evidence_media(record: dict[str, Any], evidence_id: str) -> str:
    return _promote_media(record, f"mission-evidence/records/{record['mission_id']}/{evidence_id}")


def tag_media_moderation(object_key: str, status: str) -> None:
    s3_client().put_object_tagging(
        Bucket=media_bucket(),
        Key=object_key,
        Tagging={"TagSet": [{"Key": "vaaya_moderation_status", "Value": status}]},
    )


def discard_media_object(object_key: str) -> None:
    s3_client().delete_object(Bucket=media_bucket(), Key=object_key)


def create_media_view_url(object_key: str) -> str:
    return s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": media_bucket(), "Key": object_key},
        ExpiresIn=MEDIA_URL_TTL_SECONDS,
        HttpMethod="GET",
    )
