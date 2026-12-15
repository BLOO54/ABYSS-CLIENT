from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath


REQUIRED_ARCHIVE_ITEMS = {
    "python311.dll",
    "vcruntime140.dll",
    "abyss_icon.ico",
    "abyss_runtime_icon.png",
    "pyz.pyz",
}
MINIMUM_EXE_BYTES = 5 * 1024 * 1024


def validate_archive_members(member_names: set[str]) -> set[str]:
    normalized = {
        PurePosixPath(name.replace("\\", "/")).name.lower()
        for name in member_names
    }
    missing = REQUIRED_ARCHIVE_ITEMS - normalized
    if missing:
        raise RuntimeError(
            "The one-file EXE is missing required bundled items: "
            + ", ".join(sorted(missing))
        )
    return normalized


def verify_exe_package(exe_path: Path) -> tuple[int, set[str]]:
    exe_path = Path(exe_path)
    if not exe_path.is_file():
        raise FileNotFoundError(exe_path)
    size = exe_path.stat().st_size
    if size < MINIMUM_EXE_BYTES:
        raise RuntimeError(
            f"The EXE is only {size:,} bytes; the bundled application runtime appears incomplete."
        )

    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError as exc:
        raise RuntimeError(
            "PyInstaller is required to inspect the one-file application archive."
        ) from exc

    try:
        archive = CArchiveReader(str(exe_path))
        names = set(archive.toc.keys())
    except Exception as exc:
        raise RuntimeError(f"Could not read the PyInstaller one-file archive: {exc}") from exc

    return size, validate_archive_members(names)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify that ABYSS.exe contains the full Python/Tk runtime and app assets."
    )
    parser.add_argument("--exe", required=True, type=Path)
    args = parser.parse_args()
    try:
        size, names = verify_exe_package(args.exe)
    except Exception as exc:
        raise SystemExit(f"EXE package verification failed: {exc}") from exc

    print(
        f"Verified one-file package: {size:,} bytes; "
        f"{len(names)} archive entries; Python 3.11, VC runtime, and ABYSS assets present."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
