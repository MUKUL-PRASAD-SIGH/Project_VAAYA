import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from verification import CheckFailed, require
from package_lambda import PUBLIC_CA_BUNDLES


def check_artifact(path: Path) -> dict:
    with ZipFile(path) as archive:
        require(archive.testzip() is None, "Corrupt archive")
        names = archive.namelist()
        require(len(names) == len(set(names)), "Duplicate archive entry")
        require({"handler.py", "app/main.py", "data/destinations/goa.json", *PUBLIC_CA_BUNDLES} <= set(names), "Missing application/data or dependency CA bundle")
        native_count = 0
        for name in names:
            parts = PurePosixPath(name).parts
            require(not name.startswith("/") and ".." not in parts, "Unsafe archive path")
            require(not any(part == "__pycache__" or part.startswith(".env") or part.endswith((".pyc", ".pyo", ".key")) for part in parts), "Unwanted cache/environment/key file")
            require(not name.endswith(".pem") or name in PUBLIC_CA_BUNDLES, "Unexpected PEM file")
            if name in PUBLIC_CA_BUNDLES:
                content = archive.read(name)
                require(b"BEGIN CERTIFICATE" in content and b"PRIVATE KEY" not in content, "Invalid public CA bundle")
            if name.endswith(".so"):
                header = archive.read(name)[:64]
                require(header[:6] == b"\x7fELF\x02\x01" and struct.unpack("<H", header[18:20])[0] == 62, "Native module is not Linux x86_64")
                require("cpython-314" not in name and "cpython-313" not in name, "Wrong CPython native ABI")
                native_count += 1
            if name.endswith(".dist-info/WHEEL"):
                wheel = archive.read(name).decode()
                if "Root-Is-Purelib: false" in wheel:
                    tags = [line for line in wheel.splitlines() if line.startswith("Tag:")]
                    require(bool(tags) and all("manylinux" in tag and "x86_64" in tag and ("cp312-cp312" in tag or "-abi3-" in tag) for tag in tags), "Incompatible native wheel tags")
        uncompressed = sum(item.file_size for item in archive.infolist())
        require(uncompressed < 250 * 1024 * 1024, "Lambda uncompressed package limit exceeded")
        require(native_count > 0, "Missing expected native dependencies")
    return {"artifact": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "zip_bytes": path.stat().st_size,
            "uncompressed_bytes": uncompressed, "entries": len(names), "native_linux_x86_64_modules": native_count,
            "target": "python3.12-x86_64", "runtime_execution_verified": False}


def main():
    parser = argparse.ArgumentParser(description="Inspect Lambda ZIP paths, CA bundles, native architecture and digest; does not execute Linux code.")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(check_artifact(args.archive), indent=2))
        return 0
    except Exception as error:
        print(f"FAIL ({type(error).__name__}); inspect local archive, not secret contents.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
