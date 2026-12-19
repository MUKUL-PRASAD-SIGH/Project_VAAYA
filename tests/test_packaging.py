import tempfile
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from support import OfflineTest
import package_lambda


class PackagingTests(OfflineTest):
    def test_dependency_ca_bundles_retained_without_private_keys_or_caches(self):
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        for name in ("backend/app", "data"):
            (root / name).mkdir(parents=True)
        (root / "backend/handler.py").write_text("handler = None\n")
        (root / "backend/app/main.py").write_text("TEST_ONLY = True\n")
        (root / "backend/app/.env").write_text("TEST_ONLY=not-a-live-secret\n")
        (root / "data/catalog.json").write_text("{}\n")
        stage = root / "dist/vaaya-lambda"

        def install(command, **kwargs):
            self.assertIn("--no-compile", command)
            self.assertIn("manylinux2014_x86_64", command)
            for name in ("botocore/cacert.pem", "certifi/cacert.pem", "__pycache__/cache.pyc", "private.pem", ".env"):
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("TEST ONLY public certificate or excluded fixture\n")

        with patch.multiple(package_lambda, REPOSITORY_ROOT=root, DIST_DIRECTORY=root / "dist", STAGING_DIRECTORY=stage, ARCHIVE_PATH=root / "dist/vaaya-api.zip"):
            with patch.object(package_lambda.subprocess, "run", side_effect=install):
                package_lambda.main()
        with ZipFile(root / "dist/vaaya-api.zip") as archive:
            names = set(archive.namelist())
            self.assertTrue({"handler.py", "app/main.py", "data/catalog.json", "botocore/cacert.pem", "certifi/cacert.pem"} <= names)
            self.assertFalse({".env", "app/.env", "private.pem", "__pycache__/cache.pyc"} & names)
