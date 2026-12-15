from __future__ import annotations

import argparse
import ctypes
import struct
from dataclasses import dataclass
from pathlib import Path
from ctypes import wintypes

RT_ICON = 3
RT_GROUP_ICON = 14
LANG_NEUTRAL = 0

@dataclass(frozen=True)
class IcoImage:
    width: int
    height: int
    color_count: int
    reserved: int
    planes: int
    bit_count: int
    payload: bytes

def parse_ico(data: bytes) -> list[IcoImage]:
    if len(data) < 6:
        raise ValueError("The icon file is too small to be a valid ICO.")
    reserved, image_type, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or image_type != 1 or count < 1 or len(data) < 6 + count * 16:
        raise ValueError("The icon file does not contain a valid ICO directory.")
    images: list[IcoImage] = []
    seen: set[tuple[int, int]] = set()
    for index in range(count):
        offset = 6 + index * 16
        width, height, colors, reserved_byte, planes, bits, size, image_offset = struct.unpack_from("<BBBBHHII", data, offset)
        width, height = width or 256, height or 256
        end = image_offset + size
        if size < 1 or image_offset < 6 + count * 16 or end > len(data):
            raise ValueError(f"The ICO image payload for {width}x{height} is invalid.")
        if (width, height) in seen:
            raise ValueError(f"The ICO contains a duplicate {width}x{height} image.")
        seen.add((width, height))
        images.append(IcoImage(width, height, colors, reserved_byte, planes, bits, data[image_offset:end]))
    return images

def build_group_icon(images: list[IcoImage]) -> bytes:
    if not images or len(images) > 0xFFFF:
        raise ValueError("The ICO must contain between 1 and 65535 images.")
    output = bytearray(struct.pack("<HHH", 0, 1, len(images)))
    for resource_id, image in enumerate(images, start=1):
        output.extend(struct.pack(
            "<BBBBHHIH",
            0 if image.width == 256 else image.width,
            0 if image.height == 256 else image.height,
            image.color_count, image.reserved, image.planes, image.bit_count,
            len(image.payload), resource_id,
        ))
    return bytes(output)

def _resource_variants(pe, resource_type: int) -> list[tuple[int, int]]:
    root = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
    if root is None:
        return []
    type_entry = next((item for item in root.entries if item.id == resource_type), None)
    if type_entry is None or not hasattr(type_entry, "directory"):
        return []
    variants = []
    for name_entry in type_entry.directory.entries:
        if name_entry.id is None or not hasattr(name_entry, "directory"):
            continue
        for lang_entry in name_entry.directory.entries:
            if lang_entry.id is not None:
                variants.append((int(name_entry.id), int(lang_entry.id)))
    return variants

def _resource_id(value: int):
    return ctypes.c_void_p(value & 0xFFFF)

def embed_icon(exe_path: Path, ico_path: Path) -> None:
    if not hasattr(ctypes, "WinDLL"):
        raise OSError("Embedding a Windows executable icon requires Windows.")
    import pefile
    exe_path, ico_path = Path(exe_path).resolve(), Path(ico_path).resolve()
    if not exe_path.is_file() or not ico_path.is_file():
        raise FileNotFoundError(exe_path if not exe_path.is_file() else ico_path)
    images = parse_ico(ico_path.read_bytes())
    if len(images) < 4:
        raise ValueError("The ABYSS ICO must contain multiple sizes for Windows Explorer.")

    pe = pefile.PE(str(exe_path), fast_load=False)
    try:
        old_groups = _resource_variants(pe, RT_GROUP_ICON)
        old_icons = _resource_variants(pe, RT_ICON)
    finally:
        pe.close()

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    begin = kernel32.BeginUpdateResourceW
    begin.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    begin.restype = wintypes.HANDLE
    update = kernel32.UpdateResourceW
    update.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    update.restype = wintypes.BOOL
    end = kernel32.EndUpdateResourceW
    end.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    end.restype = wintypes.BOOL

    handle = begin(str(exe_path), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        for resource_type, variants in ((RT_GROUP_ICON, old_groups), (RT_ICON, old_icons)):
            for name_id, language_id in variants:
                if not update(handle, _resource_id(resource_type), _resource_id(name_id), language_id, None, 0):
                    raise ctypes.WinError(ctypes.get_last_error())

        for resource_id, image in enumerate(images, start=1):
            buffer = (ctypes.c_ubyte * len(image.payload)).from_buffer_copy(image.payload)
            if not update(handle, _resource_id(RT_ICON), _resource_id(resource_id), LANG_NEUTRAL,
                          ctypes.cast(buffer, ctypes.c_void_p), len(image.payload)):
                raise ctypes.WinError(ctypes.get_last_error())

        group_payload = build_group_icon(images)
        group_buffer = (ctypes.c_ubyte * len(group_payload)).from_buffer_copy(group_payload)
        if not update(handle, _resource_id(RT_GROUP_ICON), _resource_id(1), LANG_NEUTRAL,
                      ctypes.cast(group_buffer, ctypes.c_void_p), len(group_payload)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not end(handle, False):
            handle = None
            raise ctypes.WinError(ctypes.get_last_error())
        handle = None
    except Exception:
        if handle:
            end(handle, True)
        raise

def main() -> int:
    parser = argparse.ArgumentParser(description="Write the ABYSS ICO as the primary Windows executable icon.")
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--icon", required=True, type=Path)
    args = parser.parse_args()
    embed_icon(args.exe, args.icon)
    print(f"Embedded {args.icon.name} as the primary icon in {args.exe.name}.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
