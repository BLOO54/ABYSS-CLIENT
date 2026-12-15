from __future__ import annotations

import argparse
import struct
from pathlib import Path

import pefile


RT_ICON = 3
RT_GROUP_ICON = 14
REQUIRED_ICON_SIZES = {(16, 16), (32, 32), (48, 48), (256, 256)}


def _resource_type(pe, resource_id: int):
    resource_root = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
    if resource_root is None:
        raise RuntimeError("The executable has no Windows resource directory.")
    for entry in resource_root.entries:
        if entry.id == resource_id:
            return entry
    return None


def _resource_payloads(entry, pe):
    data_entry = getattr(entry, "data", None)
    if data_entry is not None:
        data = data_entry.struct
        yield pe.get_data(data.OffsetToData, data.Size)
        return
    directory = getattr(entry, "directory", None)
    if directory is not None:
        for child in directory.entries:
            yield from _resource_payloads(child, pe)


def verify_exe_icon(exe_path: Path) -> set[tuple[int, int]]:
    pe = pefile.PE(str(exe_path), fast_load=False)
    try:
        group_type = _resource_type(pe, RT_GROUP_ICON)
        icon_type = _resource_type(pe, RT_ICON)
        if group_type is None or icon_type is None:
            raise RuntimeError("The EXE is missing its embedded Windows icon resources.")

        icon_ids = {
            int(entry.id)
            for entry in icon_type.directory.entries
            if entry.id is not None
        }
        sizes: set[tuple[int, int]] = set()
        referenced_ids: set[int] = set()
        found_group = False

        for payload in _resource_payloads(group_type, pe):
            if len(payload) < 6:
                continue
            reserved, kind, count = struct.unpack_from("<HHH", payload, 0)
            if reserved != 0 or kind != 1 or count == 0:
                continue
            if len(payload) < 6 + count * 14:
                raise RuntimeError("The EXE contains a truncated icon group resource.")
            found_group = True
            for index in range(count):
                entry_offset = 6 + index * 14
                width, height, _, _, _, _, _, icon_id = struct.unpack_from(
                    "<BBBBHHIH", payload, entry_offset
                )
                sizes.add((width or 256, height or 256))
                referenced_ids.add(icon_id)

        if not found_group:
            raise RuntimeError("The EXE does not contain a valid icon group.")
        if not referenced_ids.issubset(icon_ids):
            missing = sorted(referenced_ids - icon_ids)
            raise RuntimeError(f"The EXE icon group references missing icon images: {missing}")
        if not REQUIRED_ICON_SIZES.issubset(sizes):
            missing_sizes = sorted(REQUIRED_ICON_SIZES - sizes)
            raise RuntimeError(f"The EXE icon is missing required sizes: {missing_sizes}")
        return sizes
    finally:
        pe.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify the custom multi-size Windows icon is embedded in ABYSS.exe."
    )
    parser.add_argument("--exe", required=True, type=Path)
    args = parser.parse_args()
    if not args.exe.is_file():
        parser.error(f"EXE not found: {args.exe}")
    try:
        sizes = verify_exe_icon(args.exe)
    except Exception as exc:
        raise SystemExit(f"EXE icon verification failed: {exc}") from exc
    rendered = ", ".join(f"{width}x{height}" for width, height in sorted(sizes))
    print(f"Verified embedded ABYSS EXE icon ({rendered}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
