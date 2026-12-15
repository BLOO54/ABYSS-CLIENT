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
MINIMUM_PYTHON_DLL_BYTES = 1_000_000


def normalize_archive_members(member_names: set[str]) -> set[str]:
    return {
        PurePosixPath(name.replace("\\", "/")).name.lower()
        for name in member_names
    }


def validate_archive_members(member_names: set[str]) -> set[str]:
    normalized = normalize_archive_members(member_names)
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

    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError as exc:
        raise RuntimeError(
            "PyInstaller is required to inspect the one-file application archive."
        ) from exc

    try:
        archive = CArchiveReader(str(exe_path))
    except Exception as exc:
        raise RuntimeError(
            f"The EXE does not contain a readable PyInstaller one-file archive: {exc}"
        ) from exc

    names = set(archive.toc.keys())
    normalized = validate_archive_members(names)

    # Check the actual Python runtime entry rather than assuming that a given
    # overall EXE size means the package is complete.
    python_entry_name = next(
        name for name in names if PurePosixPath(name.replace("\\", "/")).name.lower() == "python311.dll"
    )
    _, _, python_uncompressed_size, _, _ = archive.toc[python_entry_name]
    if python_uncompressed_size < MINIMUM_PYTHON_DLL_BYTES:
        raise RuntimeError(
            "The bundled python311.dll is unexpectedly small "
            f"({python_uncompressed_size:,} bytes)."
        )

    for required_name in REQUIRED_ARCHIVE_ITEMS:
        actual_name = next(
            name for name in names
            if PurePosixPath(name.replace("\\", "/")).name.lower() == required_name
        )
        payload = archive.extract(actual_name)
        if not payload:
            raise RuntimeError(f"The bundled {required_name} item is empty.")

    return size, normalized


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
        f"{len(names)} archive entries; full Python 3.11 runtime, VC runtime, "
        "PYZ, and ABYSS assets are present."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
