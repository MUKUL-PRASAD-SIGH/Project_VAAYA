# Fix 01: Enforce Upload Size in S3 Presigned Uploads & Strip EXIF/GPS Metadata

**Priority:** P0 (Security & Privacy)  
**Target files:**
- `backend/app/services/media_storage.py`
- `backend/app/api/reports.py`
- `backend/app/api/mission_evidence.py`
- `backend/requirements.txt`
- `infra/aws/community-reports.yaml`
- `frontend/src/lib/community.ts` & `frontend/src/lib/missions.ts` (if switching to Presigned `POST`)
- `tests/test_behaviors.py`

---

## 1. Bind Exact `ContentLength` to S3 Uploads (Prevent Storage Billing Abuse)

### Current Problem
In `backend/app/services/media_storage.py` (lines 15–26):

```python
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
```

`Params` omits `ContentLength`. Although `verify_uploaded_media()` rejects mismatched lengths at completion time (`POST /api/v1/reports` or `POST /api/v1/missions/{id}/evidence`), a malicious client can request a presigned URL with `size_bytes: 1024` and `PUT` up to 5 GB into `community-reports/incoming/` or `mission-evidence/incoming/` before S3 rejects anything—incurring S3 PUT and 1-day storage charges.

### Recommended Solution: Switch to S3 Presigned `POST` Policy (`content-length-range`)
In browsers, `fetch()` blocks JavaScript from manually setting the `Content-Length` header (`forbidden header name`), whereas S3 **Presigned `POST`** (`generate_presigned_post`) enforces exact byte bounds (`["content-length-range", size, size]`), `Content-Type`, and `x-amz-checksum-sha256` directly in the signed S3 policy without relying on custom `PUT` headers.

*(Alternative if keeping `PUT`: pass `"ContentLength": int(record["size_bytes"])` in `generate_presigned_url("put_object", Params=...)`. Browsers send `Content-Length` automatically on `PUT`, so S3 enforces it in the SigV4 signature, though `fetch` mocks in tests and some proxies handle `POST` policies more predictably.)*

#### Suggested Backend Code (`backend/app/services/media_storage.py`)

```python
def create_upload_post(record: dict[str, Any]) -> dict[str, Any]:
    """Create a private S3 presigned POST policy enforcing exact size, type, and SHA-256."""
    size = int(record["size_bytes"])
    fields = {
        "Content-Type": record["content_type"],
        "x-amz-checksum-sha256": record["checksum_sha256"],
    }
    conditions = [
        {"bucket": media_bucket()},
        {"key": record["object_key"]},
        {"Content-Type": record["content_type"]},
        {"x-amz-checksum-sha256": record["checksum_sha256"]},
        ["content-length-range", size, size],
    ]
    return s3_client().generate_presigned_post(
        Bucket=media_bucket(),
        Key=record["object_key"],
        Fields=fields,
        Conditions=conditions,
        ExpiresIn=UPLOAD_URL_TTL_SECONDS,
    )
```

#### Suggested CloudFormation CORS Update (`infra/aws/community-reports.yaml`)
Update `CommunityMediaBucket.Properties.CorsConfiguration.CorsRules`:

```yaml
      CorsConfiguration:
        CorsRules:
          - AllowedOrigins:
              - !Ref AllowedFrontendOrigin
            AllowedMethods:
              - PUT
              - POST
            AllowedHeaders:
              - content-type
              - x-amz-checksum-sha256
            MaxAge: 3600
```

#### Suggested Frontend Upload Update (`frontend/src/lib/community.ts` & `frontend/src/lib/missions.ts`)
If adopting `POST` policies, return `post_url` and `post_fields` in `UploadIntentResponse` / `MissionEvidenceUploadResponse` and submit multipart `FormData` (`file` must be appended last):

```ts
async function postPrivateMedia(intent: { post_url: string; post_fields: Record<string, string> }, file: File): Promise<void> {
  const body = new FormData();
  for (const [key, value] of Object.entries(intent.post_fields)) {
    body.append(key, value);
  }
  body.append("file", file);
  const response = await fetch(intent.post_url, { method: "POST", body });
  if (!response.ok) {
    throw new Error("The private media upload did not finish. Please select the file again and retry.");
  }
}
```

#### Minimal `PUT` Alternative (`backend/app/services/media_storage.py`)
If you want zero API contract change to `UploadIntentResponse` (`tests/api_contract.json`), add `ContentLength` directly to `create_upload_url`:

```python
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
```

---

## 2. Strip EXIF / GPS / Device Metadata from Uploaded Images Before Promotion

### Current Problem
- `promote_uploaded_media()` and `promote_mission_evidence_media()` (`backend/app/services/media_storage.py` lines 78–99) call `s3_client().copy_object(..., MetadataDirective="COPY")`, copying raw bytes directly from `incoming/` to `records/`.
- As documented in `docs/mission-operations.md` (line 83), phone photos frequently embed EXIF GPS coordinates, camera serial numbers, and timestamps, which would be exposed when `create_media_view_url()` serves the S3 object.

### Suggested Dependency (`backend/requirements.txt`)
Add Pillow (pure-wheel `manylinux2014_x86_64` supported by `scripts/package_lambda.py`):

```text
fastapi[standard]==0.168.3
boto3>=1.35,<2
mangum>=0.19,<1
pillow>=11.0,<12
```

### Suggested Helper & Promotion Refactor (`backend/app/services/media_storage.py`)

```python
from hashlib import sha256
from base64 import b64encode
from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_PIXELS = 16_000_000  # Keep peak memory well within 1024 MB Lambda limit
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

_PIL_FORMATS = {
    "image/jpeg": ("JPEG", {"quality": 90, "optimize": True}),
    "image/png": ("PNG", {"optimize": True}),
    "image/webp": ("WEBP", {"quality": 90}),
}


def sanitize_image_bytes(raw_bytes: bytes, content_type: str) -> bytes:
    """Re-encode JPEG/PNG/WebP bytes in C without EXIF/GPS/XMP/IPTC metadata."""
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
            # Omitting exif= and icc_profile= drops camera/GPS/XMP chunks without Python pixel-list copies.
            transposed.save(output, format=target_format, **save_kwargs)
            return output.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise InvalidUploadedMediaError("The uploaded image could not be decoded safely.") from error


def _promote_media(record: dict[str, Any], permanent_key: str) -> tuple[str, int, str]:
    """Promote incoming media to permanent key, stripping metadata for supported image types."""
    client = s3_client()
    bucket = media_bucket()
    content_type = record["content_type"]

    if content_type in _PIL_FORMATS:
        obj = client.get_object(Bucket=bucket, Key=record["object_key"])
        raw = obj["Body"].read(int(record["size_bytes"]) + 1)
        if len(raw) != int(record["size_bytes"]):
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
        return permanent_key, len(cleaned), cleaned_checksum

    # For video/mp4 (or run MediaConvert / ffmpeg remux with -map_metadata -1 in async worker)
    client.copy_object(
        Bucket=bucket,
        Key=permanent_key,
        CopySource={"Bucket": bucket, "Key": record["object_key"]},
        MetadataDirective="REPLACE",
        ContentType=content_type,
    )
    return permanent_key, int(record["size_bytes"]), record["checksum_sha256"]


def promote_uploaded_media(record: dict[str, Any], report_id: str) -> tuple[str, int, str]:
    permanent_key = f"community-reports/records/{record['destination_id']}/{report_id}"
    return _promote_media(record, permanent_key)


def promote_mission_evidence_media(record: dict[str, Any], evidence_id: str) -> tuple[str, int, str]:
    permanent_key = f"mission-evidence/records/{record['mission_id']}/{evidence_id}"
    return _promote_media(record, permanent_key)
```

Update `promote_uploaded_media` (`backend/app/api/reports.py` line 133) and `promote_mission_evidence_media` (`backend/app/api/mission_evidence.py` line 232) to unpack `(permanent_object_key, clean_size_bytes, clean_checksum_sha256)`:
- Keep `upload["checksum_sha256"]` for `hash-lock#...` deduplication (so duplicate raw uploads are still caught before processing).
- Store `size_bytes: clean_size_bytes` and `cleaned_checksum_sha256: clean_checksum_sha256` on the DynamoDB report/evidence item (keeping `checksum_sha256` as the original uploaded digest or updating it consistently with `MissionEvidenceView`).
- For `video/mp4`, use `MetadataDirective="REPLACE"` on `copy_object` (strips custom S3 user metadata) and optionally add a container-level `ffmpeg -map_metadata -1 -c copy` async step in an SQS worker if MP4 quicktime `udta`/`meta` atoms need stripping.

---

## 3. Suggested Unit Tests (`tests/test_behaviors.py`)

```python
def test_sanitize_image_bytes_strips_exif_gps_and_rejects_corrupt_payload(self):
    from io import BytesIO
    from PIL import Image
    from app.services.media_storage import InvalidUploadedMediaError, sanitize_image_bytes

    buf = BytesIO()
    img = Image.new("RGB", (8, 8), color=(10, 20, 30))
    exif = img.getexif()
    exif[0x8825] = {1: "N", 2: ((15, 1), (30, 1), (0, 1))}  # GPSInfo IFD
    img.save(buf, format="JPEG", exif=exif.tobytes())

    cleaned = sanitize_image_bytes(buf.getvalue(), "image/jpeg")
    with Image.open(BytesIO(cleaned)) as out:
        self.assertEqual(len(out.getexif()), 0)

    with self.assertRaises(InvalidUploadedMediaError):
        sanitize_image_bytes(b"\xff\xd8\xffnot-a-valid-jpeg", "image/jpeg")
```
