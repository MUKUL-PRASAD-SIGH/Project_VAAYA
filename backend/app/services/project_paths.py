from pathlib import Path


def project_root() -> Path:
    """Find the directory containing the shared data pack in local and Lambda layouts."""
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "data").is_dir():
            return candidate
    raise RuntimeError("VAAYA data pack directory was not found beside the application.")
