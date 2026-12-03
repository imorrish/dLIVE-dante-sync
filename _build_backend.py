"""Tiny dependency-free PEP 517 backend for this single-package project."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import os
import tarfile
import zipfile
from pathlib import Path

NAME = "mdante-label-sync"
DIST = "mdante_label_sync"
VERSION = "0.1.0"
ROOT = Path(__file__).parent.resolve()


def _dist_info() -> str:
    return f"{DIST}-{VERSION}.dist-info"


def _metadata() -> bytes:
    return (
        "Metadata-Version: 2.3\n"
        f"Name: {NAME}\n"
        f"Version: {VERSION}\n"
        "Summary: Safely synchronize Allen & Heath desk labels to M-DANTE transmit channel labels\n"
        "Requires-Python: >=3.11\n"
        "License: MIT\n"
        "\n"
    ).encode()


def _wheel() -> bytes:
    return b"Wheel-Version: 1.0\nGenerator: mdante-label-sync-build\nRoot-Is-Purelib: true\nTag: py3-none-any\n"


def _entry_points() -> bytes:
    return b"[console_scripts]\nmdante-label-sync = mdante_sync.cli:main\n"


def _hash(data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"sha256={digest}"


def _make_wheel(wheel_directory: str, editable: bool) -> str:
    filename = f"{DIST}-{VERSION}-py3-none-any.whl"
    target = Path(wheel_directory) / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    files: dict[str, bytes] = {}
    if editable:
        files[f"_{DIST}.pth"] = (str(ROOT / "src") + os.linesep).encode()
    else:
        for path in sorted((ROOT / "src" / "mdante_sync").glob("*.py")):
            files[f"mdante_sync/{path.name}"] = path.read_bytes()
    info = _dist_info()
    files[f"{info}/METADATA"] = _metadata()
    files[f"{info}/WHEEL"] = _wheel()
    files[f"{info}/entry_points.txt"] = _entry_points()

    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, data in files.items():
        writer.writerow((name, _hash(data), len(data)))
    writer.writerow((f"{info}/RECORD", "", ""))
    files[f"{info}/RECORD"] = record.getvalue().encode()

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return filename


def _prepare_metadata(metadata_directory: str) -> str:
    info = Path(metadata_directory) / _dist_info()
    info.mkdir(parents=True, exist_ok=True)
    (info / "METADATA").write_bytes(_metadata())
    (info / "WHEEL").write_bytes(_wheel())
    (info / "entry_points.txt").write_bytes(_entry_points())
    return info.name


def get_requires_for_build_wheel(config_settings=None):
    return []


def get_requires_for_build_editable(config_settings=None):
    return []


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    return _prepare_metadata(metadata_directory)


def prepare_metadata_for_build_editable(metadata_directory, config_settings=None):
    return _prepare_metadata(metadata_directory)


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    return _make_wheel(wheel_directory, editable=False)


def build_editable(wheel_directory, config_settings=None, metadata_directory=None):
    return _make_wheel(wheel_directory, editable=True)


def get_requires_for_build_sdist(config_settings=None):
    return []


def build_sdist(sdist_directory, config_settings=None):
    filename = f"{DIST}-{VERSION}.tar.gz"
    target = Path(sdist_directory) / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = f"{DIST}-{VERSION}"
    included = [
        "pyproject.toml", "README.md", "LICENSE", "ADAPTER_PROTOCOL.md",
        "_build_backend.py", "src", "scripts", "tests", "examples",
    ]
    with tarfile.open(target, "w:gz") as archive:
        for relative in included:
            path = ROOT / relative
            if path.is_dir():
                for child in sorted(path.rglob("*")):
                    if child.is_file() and "__pycache__" not in child.parts:
                        archive.add(child, arcname=f"{prefix}/{child.relative_to(ROOT)}")
            elif path.exists():
                archive.add(path, arcname=f"{prefix}/{relative}")
        info = tarfile.TarInfo(f"{prefix}/PKG-INFO")
        data = _metadata()
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    return filename
