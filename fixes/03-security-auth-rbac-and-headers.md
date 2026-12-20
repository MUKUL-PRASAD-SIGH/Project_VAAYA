# Fix 03: Operator RBAC, Cognito Migration Path & HTTP Security Headers

**Priority:** P1 (Security Hardening)  
**Target files:**
- `backend/app/api/reports.py`
- `backend/app/api/source_notes.py`
- `backend/app/api/demo_vouchers.py`
- `backend/app/main.py`
- `infra/aws/api.yaml`
- `amplify.yml` / Amplify custom headers
- `frontend/src/features/rewards/DemoVoucherPartnerConsole.tsx` & `frontend/src/lib/missions.ts`

---

## 1. Immediate Fixes to Static Token & Identity Guards

### Issues Found in Existing Code
1. **`backend/app/api/reports.py` (lines 184–191):** `_require_reviewer` checks `expected` and `identity`, but unlike `missions.py` (line 94) and `source_notes.py` (line 75), it does **not** verify that `reviewer_identity() != steward_identity()` or `reviewer_token() != source_curator_token()`.
2. **`backend/app/api/source_notes.py` (lines 61 & 75):** `expected == reviewer_key` and `expected == curator_key` use `==` instead of `hmac.compare_digest`.
3. **`backend/app/api/demo_vouchers.py` (lines 35–40):** `_require_demo_partner` does not enforce that `VAAYA_DEMO_PARTNER_TOKEN` differs from reviewer/steward/curator tokens.

### Suggested Shared Auth Helper (`backend/app/auth.py` — new)

Consolidate all operator checks into one tested helper module:

```python
import hmac
import os
from fastapi import HTTPException


def require_distinct_operator(
    *,
    provided_token: str | None,
    token_env: str,
    identity_env: str | None,
    other_token_envs: tuple[str, ...] = (),
    other_identity_envs: tuple[str, ...] = (),
    role_label: str,
) -> str:
    expected = os.getenv(token_env, "").strip()
    identity = os.getenv(identity_env, "").strip() if identity_env else role_label
    if not expected or not identity:
        raise HTTPException(status_code=503, detail=f"{role_label} access is not configured on this API.")

    for other_env in other_token_envs:
        other_token = os.getenv(other_env, "").strip()
        if other_token and hmac.compare_digest(expected, other_token):
            raise HTTPException(status_code=503, detail=f"{role_label} must use a unique operator token.")

    for other_id_env in other_identity_envs:
        other_id = os.getenv(other_id_env, "").strip()
        if other_id and other_id == identity:
            raise HTTPException(status_code=503, detail=f"{role_label} must use a distinct operator identity.")

    if not provided_token or not hmac.compare_digest(expected, provided_token):
        raise HTTPException(status_code=403, detail=f"{role_label} access was not accepted.")
    return identity
```

---

## 2. Upgrade Static Operator Tokens to Amazon Cognito JWT RBAC

### Current Limitation
Static shared tokens (`X-VAAYA-Reviewer-Token`, `X-VAAYA-Steward-Token`, `X-VAAYA-Source-Curator-Token`, `X-VAAYA-Demo-Partner-Token`):
- Cannot distinguish individual human reviewers or stewards (`organizer_id` is always `"vaaya-steward"`).
- Have no expiry and require redeploying the SAM stack to rotate.

### Suggested CloudFormation + FastAPI Design
1. **Add Cognito User Pool & App Client to `infra/aws/api.yaml` (gated by `EnableCognitoAuth` parameter so staging can transition cleanly):**
   - Groups: `stewards`, `reviewers`, `source_curators`, `demo_partners`.
   - Attach an **HTTP API JWT Authorizer** (`AWS::ApiGatewayV2::Authorizer`, `AuthorizerType: JWT`) or validate `Authorization: Bearer <id_or_access_jwt>` in FastAPI using Cognito JWKS.
2. **Enforce group + `sub` claim in FastAPI:**

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class OperatorPrincipal:
    sub: str
    groups: frozenset[str]


def require_cognito_role(principal: OperatorPrincipal, required_group: str) -> str:
    if required_group not in principal.groups:
        raise HTTPException(status_code=403, detail=f"Role '{required_group}' is required.")
    return principal.sub  # Unique per-person Cognito subject UUID!
```

This guarantees that two different stewards or reviewers get distinct `sub` IDs—making `mission["organizer_id"] != reviewer_id` and `current["submitted_by"] != reviewer_id` work across real multi-operator teams.

---

## 3. Tighten CORS Headers & Add HTTP Security Headers

### Current Problems
1. `backend/app/main.py` (line 36) and `infra/aws/api.yaml` (line 126) set `allow_headers=["*"]` / `AllowHeaders: ["*"]`.
2. Neither the FastAPI app nor Amplify config emits `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, or `Content-Security-Policy` headers.

### Suggested Backend CORS & Security Headers (`backend/app/main.py` + `infra/aws/api.yaml`)

```python
ALLOWED_REQUEST_HEADERS = [
    "Content-Type",
    "Authorization",
    "X-VAAYA-Reviewer-Token",
    "X-VAAYA-Steward-Token",
    "X-VAAYA-Source-Curator-Token",
    "X-VAAYA-Demo-Partner-Token",
    "X-VAAYA-Participant-ID",
    "X-VAAYA-Participant-Profile-Token",
    "X-VAAYA-Member-ID",
]

class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                ])
                if scope["path"].startswith(("/api/v1/review", "/api/v1/steward", "/api/v1/demo-voucher-partner")):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)
```

In `infra/aws/api.yaml`, replace `AllowHeaders: ["*"]` with the exact list above, and in Amplify Hosting add `customHttp.yml` for the frontend:

```yaml
customHeaders:
  - pattern: '**/*'
    headers:
      - key: Strict-Transport-Security
        value: max-age=31536000; includeSubDomains
      - key: X-Content-Type-Options
        value: nosniff
      - key: Referrer-Policy
        value: strict-origin-when-cross-origin
      - key: Permissions-Policy
        value: camera=(self), geolocation=(self), microphone=()
      - key: Content-Security-Policy
        value: >-
          default-src 'self';
          script-src 'self';
          style-src 'self' 'unsafe-inline';
          img-src 'self' data: blob: https://*.s3.ap-south-1.amazonaws.com https://*.amazonaws.com;
          media-src 'self' blob: https://*.s3.ap-south-1.amazonaws.com https://*.amazonaws.com;
          frame-src https://www.openstreetmap.org;
          connect-src 'self' https://*.execute-api.ap-south-1.amazonaws.com https://*.s3.ap-south-1.amazonaws.com;
          base-uri 'self';
          form-action 'self';
          frame-ancestors 'none';
```

---

## 4. Frontend Token Storage Hygiene

- **Where:** `frontend/src/features/rewards/DemoVoucherPartnerConsole.tsx` (lines 18, 34)
- **Issue:** `DemoVoucherPartnerConsole` persists `vaaya:demo-partner-token` in `sessionStorage`, whereas `ReviewQueue`, `MissionReviewQueue`, `MissionEvidenceReviewQueue`, `SourceNoteReviewQueue`, and `StewardWorkspace` keep operator tokens in React component memory only.
- **Fix:** Hold the demo partner token in React state only (matching the other operator consoles) and add an explicit "Lock console" button that clears state on click.
- **Participant Profile Token (`frontend/src/lib/missions.ts`):** Because anonymous profiles have no login, `localStorage` remains necessary for wallet continuity—pair it with the strict `Content-Security-Policy` above (no inline scripts, no third-party script origins) so XSS cannot exfiltrate `vaaya:participant-profile`.
