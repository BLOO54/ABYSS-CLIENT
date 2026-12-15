from __future__ import annotations

import argparse
import struct
from pathlib import Path

REQUIRED_ICON_SIZES = {(16, 16), (32, 32), (48, 48), (256, 256)}
RT_ICON = 3
RT_GROUP_ICON = 14
LANG_NEUTRAL = 0

def _parse_ico(data: bytes) -> dict[tuple[int, int], bytes]:
    if len(data) < 6:
        raise RuntimeError("The source ICO is too small.")
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or kind != 1 or count < 1 or len(data) < 6 + count * 16:
        raise RuntimeError("The source icon is not a valid ICO file.")
    images = {}
    for index in range(count):
        offset = 6 + index * 16
        width, height, _, _, _, _, size, image_offset = struct.unpack_from("<BBBBHHII", data, offset)
        width, height = width or 256, height or 256
        end = image_offset + size
        if size < 1 or image_offset < 6 + count * 16 or end > len(data):
            raise RuntimeError(f"The source ICO has an invalid {width}x{height} payload.")
        key = (width, height)
        if key in images:
            raise RuntimeError(f"The source ICO repeats the {width}x{height} size.")
        images[key] = data[image_offset:end]
    return images

def _get_resource_data(pe, resource_type: int, resource_name: int, language_id: int) -> bytes | None:
    root = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
    if root is None:
        return None
    type_entry = next((item for item in root.entries if item.id == resource_type), None)
    if type_entry is None or not hasattr(type_entry, "directory"):
        return None
    name_entry = next((item for item in type_entry.directory.entries if item.id == resource_name), None)
    if name_entry is None or not hasattr(name_entry, "directory"):
        return None
    lang_entry = next((item for item in name_entry.directory.entries if item.id == language_id), None)
    if lang_entry is None or not hasattr(lang_entry, "data"):
        return None
    data = lang_entry.data.struct
    return pe.get_data(data.OffsetToData, data.Size)

def _group_references(group_data: bytes) -> dict[tuple[int, int], tuple[int, int]]:
    if len(group_data) < 6:
        raise RuntimeError("The EXE's main icon group is truncated.")
    reserved, kind, count = struct.unpack_from("<HHH", group_data, 0)
    if reserved != 0 or kind != 1 or count < 1 or len(group_data) != 6 + count * 14:
        raise RuntimeError("The EXE's main icon group is not a valid GRPICONDIR.")
    references = {}
    for index in range(count):
        offset = 6 + index * 14
        width, height, _, _, _, _, byte_count, icon_id = struct.unpack_from("<BBBBHHIH", group_data, offset)
        key = (width or 256, height or 256)
        if key in references:
            raise RuntimeError(f"The EXE's icon group repeats {key[0]}x{key[1]}.")
        references[key] = (icon_id, byte_count)
    return references

def verify_exe_icon(exe_path: Path, ico_path: Path) -> set[tuple[int, int]]:
    import pefile
    expected = _parse_ico(Path(ico_path).read_bytes())
    missing = REQUIRED_ICON_SIZES - set(expected)
    if missing:
        raise RuntimeError(f"The source ICO is missing required sizes: {sorted(missing)}")
    pe = pefile.PE(str(exe_path), fast_load=False)
    try:
        group = _get_resource_data(pe, RT_GROUP_ICON, 1, LANG_NEUTRAL)
        if group is None:
            raise RuntimeError("The EXE has no neutral-language main icon group (resource ID 1).")
        references = _group_references(group)
        if set(references) != set(expected):
            raise RuntimeError("The EXE's main icon sizes do not match the source ICO.")
        for size, (resource_id, byte_count) in references.items():
            actual = _get_resource_data(pe, RT_ICON, resource_id, LANG_NEUTRAL)
            if actual is None:
                raise RuntimeError(f"The EXE is missing its {size[0]}x{size[1]} icon image resource.")
            if len(actual) != byte_count or actual != expected[size]:
                raise RuntimeError(
                    f"The EXE's {size[0]}x{size[1]} icon image does not match the generated ABYSS artwork."
                )
        return set(references)
    finally:
        pe.close()

def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the EXE's primary icon exactly matches the generated ABYSS ICO.")
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--icon", required=True, type=Path)
    args = parser.parse_args()
    if not args.exe.is_file():
        parser.error(f"EXE not found: {args.exe}")
    if not args.icon.is_file():
        parser.error(f"ICO not found: {args.icon}")
    try:
        sizes = verify_exe_icon(args.exe, args.icon)
    except Exception as exc:
        raise SystemExit(f"EXE icon verification failed: {exc}") from exc
    rendered = ", ".join(f"{w}x{h}" for w, h in sorted(sizes))
    print(f"Verified the EXE's primary icon matches ABYSS artwork ({rendered}).")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
