from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DIST_DIRECTORY = REPOSITORY_ROOT / "dist"
STAGING_DIRECTORY = DIST_DIRECTORY / "vaaya-lambda"
ARCHIVE_PATH = DIST_DIRECTORY / "vaaya-api.zip"


def main() -> None:
    DIST_DIRECTORY.mkdir(exist_ok=True)
    resolved_repository = REPOSITORY_ROOT.resolve()
    resolved_dist = DIST_DIRECTORY.resolve()
    resolved_stage = STAGING_DIRECTORY.resolve()
    if resolved_dist.parent != resolved_repository or resolved_dist.name != "dist":
        raise RuntimeError("Refusing to package outside the expected repository dist/ directory.")
    if resolved_stage.parent != resolved_dist or resolved_stage.name != "vaaya-lambda":
        raise RuntimeError("Refusing to build outside the expected dist/vaaya-lambda directory.")
    if ARCHIVE_PATH.is_symlink():
        raise RuntimeError("Refusing to overwrite a symlink at dist/vaaya-api.zip.")
    if STAGING_DIRECTORY.exists():
        shutil.rmtree(STAGING_DIRECTORY)
    STAGING_DIRECTORY.mkdir()

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--target",
            str(STAGING_DIRECTORY),
            "--platform",
            "manylinux2014_x86_64",
            "--implementation",
            "cp",
            "--python-version",
            "3.12",
            "--abi",
            "cp312",
            "--abi",
            "abi3",
            "--abi",
            "none",
            "--only-binary=:all:",
            "-r",
            str(REPOSITORY_ROOT / "backend" / "requirements.txt"),
        ],
        check=True,
    )
    shutil.copy2(REPOSITORY_ROOT / "backend" / "handler.py", STAGING_DIRECTORY / "handler.py")
    ignored = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store")
    shutil.copytree(
        REPOSITORY_ROOT / "backend" / "app",
        STAGING_DIRECTORY / "app",
        dirs_exist_ok=True,
        ignore=ignored,
    )
    shutil.copytree(REPOSITORY_ROOT / "data", STAGING_DIRECTORY / "data", dirs_exist_ok=True, ignore=ignored)

    with ZipFile(ARCHIVE_PATH, "w", compression=ZIP_DEFLATED) as archive:
        for path in STAGING_DIRECTORY.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(STAGING_DIRECTORY).as_posix())
    print(f"Packaged Lambda artifact: {ARCHIVE_PATH}")


if __name__ == "__main__":
    main()
