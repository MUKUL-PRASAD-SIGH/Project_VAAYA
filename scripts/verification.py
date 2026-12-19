from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = {"gulmarg", "goa", "rann_of_kutch", "kaziranga"}
METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}


class CheckFailed(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def contract(document: dict) -> dict:
    result = {}
    for path, operations in document["paths"].items():
        for method, operation in operations.items():
            if method not in METHODS:
                continue
            result[f"{method.upper()} {path}"] = {
                "parameters": operation.get("parameters", []),
                "requestBody": operation.get("requestBody"),
                "responses": operation["responses"],
            }
    return {"operations": result, "schemas": document.get("components", {}).get("schemas", {})}


def expected_contract() -> dict:
    return json.loads((ROOT / "tests" / "api_contract.json").read_text())


def validate_response(document: dict, method: str, path: str, status: int, payload) -> None:
    response = document["paths"][path][method.lower()]["responses"].get(str(status))
    require(response is not None, "Undocumented response status")
    schema = response.get("content", {}).get("application/json", {}).get("schema")
    require(schema is not None, "Missing JSON response schema")
    validator = Draft202012Validator(
        {**schema, "components": document.get("components", {})}, format_checker=FormatChecker()
    )
    require(next(validator.iter_errors(payload), None) is None, "Response schema mismatch")


def validate_base_url(value: str, *, allow_local: bool = False) -> str:
    parsed = urlsplit(value)
    local = allow_local and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    require(parsed.scheme == "https" or (local and parsed.scheme == "http"), "HTTPS is required")
    require(bool(parsed.hostname) and not parsed.username and not parsed.password, "Invalid target host")
    require(not parsed.query and not parsed.fragment, "Target must not contain query or fragment")
    require(not re.search(r"[\s\\]", value), "Invalid target characters")
    require(all(part not in {".", ".."} for part in parsed.path.split("/")), "Invalid target path")
    return value.rstrip("/")
