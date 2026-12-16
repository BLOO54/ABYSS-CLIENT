from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Iterable
import urllib.error
import urllib.parse
import urllib.request

APP_NAME = "ABYSS CLIENT"
STEAM_APP_ID = "1962700"
UE4SS_NEXUS_URL = "https://www.nexusmods.com/subnautica2/mods/36"
SEVEN_ZIP_URL = "https://www.7-zip.org/"
NEXUS_GAME_URL = "https://www.nexusmods.com/subnautica2"


class AbyssError(Exception):
    """A user-facing manager error."""


@dataclass(frozen=True)
class GamePaths:
    root: Path
    game_dir: Path
    win64: Path
    executable: Path | None

    @property
    def ue4ss_dir(self) -> Path:
        return self.win64 / "ue4ss"

    @property
    def ue4ss_mods_dir(self) -> Path:
        return self.ue4ss_dir / "Mods"

    @property
    def pak_root(self) -> Path:
        return self.game_dir / "Content" / "Paks"

    @property
    def logic_mods_dir(self) -> Path:
        return self.pak_root / "LogicMods"

    @property
    def pak_mods_dir(self) -> Path:
        # Newer Subnautica 2 mod managers use ~mods. Retain LogicMods when
        # the installation already has that directory to respect its setup.
        logic = self.pak_root / "LogicMods"
        tilde = self.pak_root / "~mods"
        if logic.is_dir() and not tilde.is_dir():
            return logic
        return tilde


def app_data_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / "AbyssClient"
    return Path.home() / ".abyss-client"


def _candidate_layouts(selected: Path) -> list[tuple[Path, Path, Path]]:
    """Return possible game roots for Steam/Epic Win64 and Xbox WinGDK layouts."""
    selected = selected.expanduser().resolve()
    candidates: list[tuple[Path, Path, Path]] = []
    architectures = ("Win64", "WinGDK")

    if selected.name.casefold() in {name.casefold() for name in architectures} and selected.parent.name.lower() == "binaries":
        game_dir = selected.parent.parent
        candidates.append((game_dir.parent, game_dir, selected))
    elif selected.name.lower() == "binaries":
        game_dir = selected.parent
        for architecture in architectures:
            candidates.append((game_dir.parent, game_dir, selected / architecture))
    elif selected.name.lower() == "content":
        game_dir = selected / "Subnautica2"
        for architecture in architectures:
            candidates.append((selected.parent, game_dir, game_dir / "Binaries" / architecture))

    direct_candidates = [
        (selected, selected),
        (selected, selected / "Subnautica2"),
        (selected, selected / "Content" / "Subnautica2"),
        (selected, selected / "Subnautica2" / "Subnautica2"),
    ]
    for root, game_dir in direct_candidates:
        for architecture in architectures:
            candidates.append((root, game_dir, game_dir / "Binaries" / architecture))

    if selected.name.lower() == "subnautica2":
        root = selected.parent.parent if selected.parent.name.lower() == "content" else selected.parent
        for architecture in architectures:
            candidates.append((root, selected, selected / "Binaries" / architecture))

    seen: set[tuple[str, str, str]] = set()
    result: list[tuple[Path, Path, Path]] = []
    for root, game_dir, binary_dir in candidates:
        key = (str(root).casefold(), str(game_dir).casefold(), str(binary_dir).casefold())
        if key not in seen:
            seen.add(key)
            result.append((root, game_dir, binary_dir))
    return result


def resolve_game_paths(selected: str | Path) -> GamePaths:
    path = Path(selected)
    if not path.exists() or not path.is_dir():
        raise AbyssError("That folder does not exist. Select your Subnautica 2 installation folder.")

    for root, game_dir, binary_dir in _candidate_layouts(path):
        content_ok = (game_dir / "Content" / "Paks").is_dir()
        binary_ok = binary_dir.is_dir() and any(binary_dir.glob("*.exe"))
        # Some store builds do not expose a normal executable in the selected folder.
        binary_folder_ok = binary_dir.is_dir() and binary_dir.parent.name.lower() == "binaries"
        if content_ok and (binary_ok or binary_folder_ok):
            exe = next((p for p in binary_dir.glob("*.exe") if p.is_file()), None)
            return GamePaths(root=root, game_dir=game_dir, win64=binary_dir, executable=exe)

    raise AbyssError(
        "I couldn't verify this as a Subnautica 2 install. Select the game folder containing "
        "Subnautica2\\Content and Subnautica2\\Binaries\\Win64 (Steam/Epic) or WinGDK (Xbox/Game Pass)."
    )


def _steam_roots() -> list[Path]:
    roots: list[Path] = []
    if os.name == "nt":
        try:
            import winreg  # type: ignore

            for hive, key_name in [
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
            ]:
                try:
                    with winreg.OpenKey(hive, key_name) as key:
                        value, _ = winreg.QueryValueEx(key, "SteamPath")
                        roots.append(Path(value))
                except OSError:
                    pass
        except ImportError:
            pass

    for env_name in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        value = os.environ.get(env_name)
        if value:
            roots.append(Path(value) / "Steam")
    roots.extend([Path("C:/Program Files (x86)/Steam"), Path("C:/Program Files/Steam")])
    unique: list[Path] = []
    seen: set[str] = set()
    for item in roots:
        key = str(item).lower()
        if key not in seen and item.is_dir():
            seen.add(key)
            unique.append(item)
    return unique


def _steam_library_paths(steam_root: Path) -> list[Path]:
    libraries = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        try:
            text = vdf.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r'"path"\s*"((?:\\\\.|[^"])*)"', text):
                raw = match.group(1).replace("\\\\", "\\")
                candidate = Path(raw)
                if candidate.is_dir():
                    libraries.append(candidate)
            # Older libraryfolders.vdf formats use numeric key/value pairs.
            for match in re.finditer(r'"\d+"\s*"([A-Za-z]:\\\\[^\"]+)"', text):
                candidate = Path(match.group(1).replace("\\\\", "\\"))
                if candidate.is_dir():
                    libraries.append(candidate)
        except OSError:
            pass
    deduped: list[Path] = []
    seen: set[str] = set()
    for p in libraries:
        if str(p).lower() not in seen:
            seen.add(str(p).lower())
            deduped.append(p)
    return deduped


def detect_game_install() -> GamePaths | None:
    candidates: list[Path] = []
    for steam_root in _steam_roots():
        for library in _steam_library_paths(steam_root):
            candidates.extend([
                library / "steamapps" / "common" / "Subnautica2",
                library / "steamapps" / "common" / "Subnautica 2",
            ])

    candidates.extend([
        Path("C:/Program Files/Epic Games/Subnautica2"),
        Path("C:/Program Files/Epic Games/Subnautica 2"),
        Path("C:/XboxGames/Subnautica2"),
        Path("C:/XboxGames/Subnautica 2"),
        Path("C:/XboxGames/Subnautica2/Content"),
        Path("C:/XboxGames/Subnautica 2/Content"),
    ])

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).casefold()
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_dir():
            try:
                return resolve_game_paths(candidate)
            except AbyssError:
                continue
    return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative(value: str) -> Path:
    """Convert an archive/manifest path to a safe Windows-relative path."""
    if not isinstance(value, str) or not value or "\x00" in value:
        raise AbyssError(f"Unsafe file path found: {value}")
    normalized = value.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or not pure.parts or any(part in ("", ".", "..") for part in pure.parts):
        raise AbyssError(f"Unsafe file path found: {value}")
    reserved_names = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    reserved_names.update(f"COM{index}" for index in range(1, 10))
    reserved_names.update(f"LPT{index}" for index in range(1, 10))
    for part in pure.parts:
        # Colons can create NTFS alternate data streams; trailing dots/spaces and
        # DOS device names are ambiguous or unusable on Windows.
        if ":" in part or part.endswith((".", " ")):
            raise AbyssError(f"Unsafe Windows path component found: {part}")
        if part.split(".", 1)[0].upper() in reserved_names:
            raise AbyssError(f"Unsafe Windows device-name path component found: {part}")
    return Path(*pure.parts)


def _safe_extract_zip(archive: Path, destination: Path) -> None:
    max_total = 3 * 1024 * 1024 * 1024
    max_files = 12000
    total = 0
    with zipfile.ZipFile(archive, "r") as zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise AbyssError("This archive contains too many files to import safely.")

        members: list[tuple[zipfile.ZipInfo, Path]] = []
        seen: set[str] = set()
        file_keys: set[str] = set()
        for info in infos:
            raw_name = info.filename.rstrip("/\\")
            if not raw_name:
                continue
            rel = safe_relative(raw_name)
            key = rel.as_posix().casefold()
            if key in seen:
                raise AbyssError(f"This archive contains duplicate or case-colliding paths: {rel}")
            seen.add(key)
            mode = (info.external_attr >> 16) & 0xFFFF
            if (mode & 0o170000) == 0o120000:
                raise AbyssError("This archive contains a symbolic link. For safety, ABYSS won't extract it.")
            if not info.is_dir():
                file_keys.add(key)
                total += info.file_size
                if total > max_total:
                    raise AbyssError("This archive expands beyond the 3 GB safety limit.")
            members.append((info, rel))

        # A file cannot also be the parent directory of another archive entry.
        for info, rel in members:
            key = rel.as_posix().casefold()
            parents = ["/".join(rel.parts[:index]).casefold() for index in range(1, len(rel.parts))]
            if any(parent in file_keys for parent in parents):
                raise AbyssError(f"This archive has a file/directory path collision at: {rel}")
            if not info.is_dir() and any(item.startswith(key + "/") for item in file_keys):
                raise AbyssError(f"This archive has a file/directory path collision at: {rel}")

        for info, rel in members:
            if info.is_dir():
                (destination / rel).mkdir(parents=True, exist_ok=True)
                continue
            target = destination / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def _find_7zip() -> Path | None:
    names = ["7z.exe", "7z"]
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    if os.name == "nt":
        for candidate in [
            Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "7-Zip" / "7z.exe",
            Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "7-Zip" / "7z.exe",
        ]:
            if candidate.is_file():
                return candidate
    return None


def extract_archive(archive: Path, destination: Path) -> None:
    suffix = archive.suffix.lower()
    if suffix == ".zip":
        _safe_extract_zip(archive, destination)
        return
    if suffix in (".7z", ".rar"):
        seven_zip = _find_7zip()
        if not seven_zip:
            raise AbyssError(
                f"{suffix[1:].upper()} files need 7-Zip. Install 7-Zip from {SEVEN_ZIP_URL}, "
                "then restart ABYSS CLIENT and try again. ZIP files work without it."
            )
        # Validate archive member names before allowing the external extractor
        # to write anything. This prevents path-traversal entries in 7z/RAR files.
        listing = subprocess.run(
            [str(seven_zip), "l", "-slt", str(archive)],
            capture_output=True, text=True, timeout=120,
        )
        if listing.returncode != 0:
            raise AbyssError("7-Zip couldn't inspect this archive: " + (listing.stderr or listing.stdout)[-1000:])
        archive_paths = []
        for line in listing.stdout.splitlines():
            if line.startswith("Path = "):
                archive_paths.append(line[7:].strip())
        # 7-Zip emits the archive name itself before the member records.
        for member in archive_paths[1:]:
            if member:
                safe_relative(member.rstrip("/\\"))
        result = subprocess.run(
            [str(seven_zip), "x", str(archive), f"-o{destination}", "-y", "-bd"],
            capture_output=True, text=True, timeout=300,
        )
        if result.returncode != 0:
            raise AbyssError("7-Zip couldn't extract this archive: " + (result.stderr or result.stdout)[-1000:])
        base = destination.resolve()
        for item in destination.rglob("*"):
            try:
                item.resolve().relative_to(base)
            except ValueError:
                raise AbyssError("The archive tried to write outside its extraction folder.")
        return
    raise AbyssError("Unsupported archive. Use .zip, .7z, .rar, or select an extracted mod folder.")


def _strip_single_wrapper(root: Path) -> Path:
    current = root
    while True:
        children = [p for p in current.iterdir() if p.name not in ("__MACOSX", ".DS_Store")]
        files = [p for p in children if p.is_file()]
        dirs = [p for p in children if p.is_dir()]
        structural_roots = {"logicmods", "~mods", "content", "subnautica2", "paks", "binaries", "win64", "wingdk", "ue4ss", "mods"}
        if len(dirs) == 1 and not files and dirs[0].name.casefold() not in structural_roots:
            current = dirs[0]
        else:
            return current


def _is_mod_folder(folder: Path) -> bool:
    if (folder / "mod.txt").is_file():
        return True
    if (folder / "Scripts" / "main.lua").is_file() or (folder / "dlls" / "main.dll").is_file():
        return True
    if (folder / "main.lua").is_file():
        return True
    return False


def _find_mod_roots(root: Path) -> list[Path]:
    found: list[Path] = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("__MACOSX", ".git")]
        p = Path(folder)
        if _is_mod_folder(p):
            found.append(p)
            # Don't recurse into the internals of a detected mod.
            dirs[:] = []
    return found


def _file_list(base: Path) -> list[Path]:
    return [p for p in base.rglob("*") if p.is_file() and p.name not in (".DS_Store", "Thumbs.db")]


def _copy_into_library(source: Path, destination: Path) -> str:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return sha256_file(destination)


def _normalize_github_update_url(value: str) -> str | None:
    """Accept only HTTPS GitHub project/release URLs for optional mod update checks."""
    try:
        parsed = urllib.parse.urlparse(value.strip())
    except (AttributeError, ValueError):
        return None
    if parsed.scheme != "https" or parsed.username or parsed.password:
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.netloc.lower() == "github.com" and len(parts) >= 2:
        owner, repo = parts[0], parts[1]
    elif parsed.netloc.lower() == "api.github.com" and len(parts) >= 4 and parts[0] == "repos":
        owner, repo = parts[1], parts[2]
    else:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        return None
    if repo.endswith(".git"):
        repo = repo[:-4]
    return f"https://api.github.com/repos/{owner}/{repo}/releases/latest"


def _read_mod_manifest(root: Path) -> dict:
    """Read optional ABYSS metadata without trusting arbitrary archive content."""
    manifest = root / "abyss-mod.json"
    if not manifest.is_file():
        return {}
    if manifest.stat().st_size > 64 * 1024:
        raise AbyssError("abyss-mod.json is larger than the 64 KB metadata limit.")
    try:
        raw = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AbyssError(f"Couldn't read the mod's abyss-mod.json metadata: {exc}") from exc
    if not isinstance(raw, dict):
        raise AbyssError("The mod's abyss-mod.json must contain a JSON object.")

    metadata: dict[str, str] = {}
    for key, maximum in (
        ("name", 80), ("version", 40), ("author", 80),
        ("description", 500), ("game_version", 80), ("homepage", 300),
    ):
        value = raw.get(key)
        if isinstance(value, str):
            value = value.strip()
            if value:
                metadata[key] = value[:maximum]
    update_url = raw.get("update_url")
    if isinstance(update_url, str) and update_url.strip():
        normalized = _normalize_github_update_url(update_url)
        if normalized:
            metadata["update_url"] = normalized
        else:
            metadata["update_url_error"] = "Update checks only support HTTPS GitHub project URLs."
    return metadata


def _version_tuple(value: str) -> tuple[int, int, int] | None:
    match = re.search(r"(?i)v?(\d+)\.(\d+)\.(\d+)", str(value or "").strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


class AbyssManager:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = (data_dir or app_data_dir()).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.library_dir = self.data_dir / "Library"
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir = self.data_dir / "Backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir = self.data_dir / "Logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.settings_file = self.data_dir / "settings.json"
        self.mods_file = self.data_dir / "mods.json"
        self.dependencies_file = self.data_dir / "dependencies.json"
        self.settings = self._read_json(self.settings_file, {})
        self.mods = self._read_json(self.mods_file, [])
        self.dependencies = self._read_json(self.dependencies_file, {})
        self.game: GamePaths | None = None
        configured = self.settings.get("game_root")
        if configured:
            try:
                self.game = resolve_game_paths(configured)
            except (AbyssError, OSError):
                self.game = None

    @staticmethod
    def _read_json(path: Path, fallback):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except OSError:
            return fallback
        except ValueError:
            # Damaged file: keep a copy, because the next save replaces it.
            backup = path.with_name(f"{path.name}.damaged-{uuid.uuid4().hex[:8]}")
            try:
                shutil.copy2(path, backup)
            except OSError as exc:
                raise AbyssError(f"{path.name} is damaged and couldn't be backed up: {exc}") from exc
            return fallback

    @staticmethod
    def _write_json(path: Path, value) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)

    def save(self) -> None:
        if self.game:
            self.settings["game_root"] = str(self.game.root)
        self._write_json(self.settings_file, self.settings)
        self._write_json(self.mods_file, self.mods)
        self._write_json(self.dependencies_file, self.dependencies)

    def set_game(self, folder: str | Path) -> GamePaths:
        game = resolve_game_paths(folder)
        self.game = game
        self.settings["game_root"] = str(game.root)
        self.save()
        return game

    def discover_game(self) -> GamePaths | None:
        found = detect_game_install()
        if found:
            self.game = found
            self.settings["game_root"] = str(found.root)
            self.save()
        return found

    def _target_root(self, target_type: str) -> Path:
        if not self.game:
            raise AbyssError("Set your Subnautica 2 game folder first.")
        if target_type == "ue4ss":
            if not self.ue4ss_installed():
                raise AbyssError("UE4SS is not installed. Open Dependencies and install the Subnautica 2 UE4SS package first.")
            return self.game.ue4ss_mods_dir
        if target_type == "pak":
            # Keep the historical ~mods/LogicMods target for older library records.
            return self.game.pak_mods_dir
        if target_type == "pak_root":
            return self.game.pak_root
        if target_type == "logicmod":
            return self.game.logic_mods_dir
        raise AbyssError(f"Unknown mod target: {target_type}")


    def ue4ss_installed(self) -> bool:
        if not self.game:
            return False
        return (self.game.ue4ss_dir / "UE4SS.dll").is_file() and (self.game.win64 / "dwmapi.dll").is_file()

    def seven_zip_installed(self) -> bool:
        return _find_7zip() is not None

    def install_mod(self, source: str | Path, enable_after: bool | None = None) -> dict:
        source = Path(source).expanduser().resolve()
        if not source.exists():
            raise AbyssError("The selected mod file or folder no longer exists.")

        # Always create staging before reading the package, and always remove it.
        # This also covers symlink/permission failures while copying a selected folder.
        staging_parent = Path(tempfile.mkdtemp(prefix="abyss-import-"))
        stage = staging_parent / "payload"
        library_root: Path | None = None
        try:
            stage.mkdir()
            if source.is_dir():
                for item in source.rglob("*"):
                    if item.is_symlink():
                        raise AbyssError("This folder contains a symbolic link. For safety, ABYSS won't import it.")
                    rel = safe_relative(item.relative_to(source).as_posix())
                    target = stage / rel
                    if item.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                    elif item.is_file():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item, target)
            else:
                extract_archive(source, stage)

            payload_root = _strip_single_wrapper(stage)
            metadata = _read_mod_manifest(payload_root)
            classified: list[tuple[Path, str, str]] = []

            mod_roots = _find_mod_roots(payload_root)
            for mod_root in mod_roots:
                mod_name = mod_root.name
                for file in _file_list(mod_root):
                    relative = Path(mod_name) / file.relative_to(mod_root)
                    classified.append((file, "ue4ss", relative.as_posix()))

            if not mod_roots:
                loose_lua = [p for p in _file_list(payload_root) if p.suffix.lower() == ".lua"]
                if loose_lua:
                    synthetic = re.sub(r"[^A-Za-z0-9_. -]", "_", source.stem).strip() or "ImportedMod"
                    for file in loose_lua:
                        classified.append((file, "ue4ss", (Path(synthetic) / file.name).as_posix()))

            # Standard asset/IO Store bundles go to Content/Paks. A LogicMods/
            # top-level folder signals Blueprint LogicMods and is retained.
            pak_files = [
                p for p in _file_list(payload_root)
                if p.suffix.lower() in (".pak", ".ucas", ".utoc", ".sig")
            ]
            for file in pak_files:
                relative = file.relative_to(payload_root)
                folded_parts = [part.casefold() for part in relative.parts]
                logic_index = next((index for index, part in enumerate(folded_parts) if part == "logicmods"), None)
                if logic_index is not None:
                    logic_relative = Path(*relative.parts[logic_index + 1:])
                    if not logic_relative.parts:
                        raise AbyssError("A LogicMods package must contain at least one mod file.")
                    classified.append((file, "logicmod", logic_relative.as_posix()))
                else:
                    # Preserve an explicit ~mods folder, but flatten generic archive wrappers.
                    mods_index = next((index for index, part in enumerate(folded_parts) if part == "~mods"), None)
                    relative_target = (Path("~mods", *relative.parts[mods_index + 1:]) if mods_index is not None else Path(file.name))
                    classified.append((file, "pak_root", relative_target.as_posix()))

            if not classified:
                raise AbyssError(
                    "I couldn't recognize this package. ABYSS currently imports UE4SS mods "
                    "(mod.txt, Scripts/main.lua, dlls/main.dll) and PAK bundles (.pak/.ucas/.utoc)."
                )

            keys: set[tuple[str, str]] = set()
            for _, target, relative in classified:
                safe_relative(relative)
                key = (target, relative.casefold())
                if key in keys:
                    raise AbyssError(f"The package has duplicate destination files: {relative}")
                keys.add(key)

            mod_id = uuid.uuid4().hex[:12]
            library_root = self.library_dir / mod_id
            payload_dir = library_root / "files"
            payload_dir.mkdir(parents=True)
            stored_files = []
            for index, (file, target, relative) in enumerate(classified):
                stored_name = f"{index:05d}_{file.name}"
                stored_path = payload_dir / stored_name
                digest = _copy_into_library(file, stored_path)
                stored_files.append({
                    "store": stored_name,
                    "target": target,
                    "relative": relative,
                    "sha256": digest,
                    "size": stored_path.stat().st_size,
                })

            types = {item["target"] for item in stored_files}
            mod_type = "UE4SS" if types == {"ue4ss"} else ("PAK" if types <= {"pak", "pak_root", "logicmod"} else "Mixed")
            record = {
                "id": mod_id,
                "name": metadata.get("name") or (source.stem if source.is_file() else source.name),
                "source": source.name,
                "type": mod_type,
                "enabled": False,
                "installed_at": datetime.now(timezone.utc).isoformat(),
                "metadata": metadata,
                "files": stored_files,
            }

            self.mods.append(record)
            try:
                self.save()
            except Exception:
                self.mods = [item for item in self.mods if item.get("id") != mod_id]
                raise

            requires_ue4ss = bool(types & {"ue4ss", "logicmod"})
            should_enable = enable_after if enable_after is not None else (not requires_ue4ss or self.ue4ss_installed())
            if should_enable:
                try:
                    self.set_mod_enabled(mod_id, True)
                except Exception:
                    self.mods = [item for item in self.mods if item.get("id") != mod_id]
                    try:
                        self.save()
                    except Exception:
                        pass
                    raise
            return record
        except Exception:
            if library_root is not None:
                shutil.rmtree(library_root, ignore_errors=True)
            raise
        finally:
            shutil.rmtree(staging_parent, ignore_errors=True)


    def _resolve_mod_dest(self, item: dict) -> Path:
        raw_base = self._target_root(item["target"])
        relative = safe_relative(item["relative"])
        # Check the raw target and each ancestor before resolve() hides links.
        for candidate_part in (raw_base, *raw_base.parents):
            if candidate_part.is_symlink():
                raise AbyssError(f"ABYSS won't write through a linked mod directory: {candidate_part}")
        base = raw_base.resolve()
        candidate = base / relative
        # Do not follow any link planted in the game directory, even if the link
        # currently points back inside the target folder.
        cursor = base
        if cursor.is_symlink():
            raise AbyssError(f"ABYSS won't write through a linked mod directory: {cursor}")
        for part in relative.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise AbyssError(f"ABYSS won't write through a symbolic link: {cursor}")
        destination = candidate.resolve()
        try:
            destination.relative_to(base)
        except ValueError:
            raise AbyssError("A mod contains a destination outside its mod directory.")
        return destination

    def _active_destination_owners(self, skip_id: str | None = None) -> dict[str, str]:
        owners: dict[str, str] = {}
        for mod in self.mods:
            if not mod.get("enabled") or mod.get("id") == skip_id:
                continue
            for item in mod.get("files", []):
                try:
                    dest = str(self._resolve_mod_dest(item)).casefold()
                    owners[dest] = mod.get("name", mod.get("id", "Another mod"))
                except AbyssError:
                    continue
        return owners

    def inspect_mod(self, mod_id: str) -> list[str]:
        """Return actionable compatibility, conflict, and integrity warnings for a mod."""
        mod = next((item for item in self.mods if item.get("id") == mod_id), None)
        if not mod:
            return ["This mod is external or is not managed by ABYSS."]
        warnings: list[str] = []
        metadata = mod.get("metadata") or {}
        if metadata.get("game_version"):
            warnings.append(
                f"Mod metadata lists game version {metadata['game_version']}; verify it matches your installed game."
            )
        if metadata.get("update_url_error"):
            warnings.append(metadata["update_url_error"])
        if not self.game:
            warnings.append("Set the Subnautica 2 game folder to check compatibility and destination conflicts.")
        owners = self._active_destination_owners(skip_id=mod_id) if self.game else {}
        for item in mod.get("files", []):
            stored = self.library_dir / mod_id / "files" / str(item.get("store", ""))
            if not stored.is_file():
                warnings.append(f"Missing library file: {stored.name}")
            elif item.get("sha256") and sha256_file(stored) != item.get("sha256"):
                warnings.append(f"Library integrity check failed: {stored.name}")
            if not self.game:
                continue
            try:
                destination = self._resolve_mod_dest(item)
            except (AbyssError, OSError) as exc:
                warnings.append(str(exc))
                continue
            owner = owners.get(str(destination).casefold())
            if owner:
                warnings.append(f"File conflict: {destination.name} is already supplied by {owner}.")
            elif mod.get("enabled"):
                if not destination.is_file():
                    warnings.append(f"Enabled file is missing: {destination.name}")
                elif item.get("sha256") and sha256_file(destination) != item.get("sha256"):
                    warnings.append(f"Enabled file was changed outside ABYSS: {destination.name}")
            elif destination.exists():
                warnings.append(f"Destination already exists outside ABYSS: {destination.name}")
        if any(item.get("target") in {"ue4ss", "logicmod"} for item in mod.get("files", [])) and not self.ue4ss_installed():
            warnings.append("This mod requires Subnautica 2 UE4SS (including the Blueprint/LogicMods loader).")
        return list(dict.fromkeys(warnings))

    def mod_conflicts(self, mod_id: str) -> list[str]:
        """Return blocking conflicts for filtering and pre-enable warnings."""
        conflict_terms = (
            "file conflict:",
            "destination already exists",
            "this mod requires subnautica 2 ue4ss",
        )
        return [
            warning for warning in self.inspect_mod(mod_id)
            if warning.lower().startswith(conflict_terms)
        ]

    def check_mod_updates(self) -> list[dict]:
        """Check opt-in GitHub release metadata supplied by each mod's manifest."""
        results: list[dict] = []
        for mod in self.mods:
            metadata = mod.get("metadata") or {}
            endpoint = metadata.get("update_url")
            current = metadata.get("version", "")
            if not endpoint:
                continue
            result = {
                "id": mod.get("id"),
                "name": mod.get("name", "Unnamed mod"),
                "current": current or "Unknown",
                "latest": "Unknown",
                "available": False,
                "url": "",
                "error": "",
            }
            try:
                request = urllib.request.Request(
                    endpoint,
                    headers={
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "ABYSS-CLIENT-ModUpdateCheck/1.0",
                    },
                )
                with urllib.request.urlopen(request, timeout=12) as response:
                    final = urllib.parse.urlparse(response.geturl())
                    if final.scheme != "https" or final.netloc.lower() != "api.github.com":
                        raise AbyssError("GitHub redirected the update check to an unexpected host.")
                    payload = json.loads(response.read(1024 * 1024 + 1).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise AbyssError("GitHub returned invalid release information.")
                latest = str(payload.get("tag_name") or payload.get("name") or "").strip()
                latest_url = str(payload.get("html_url") or "")
                if latest:
                    result["latest"] = latest
                if latest_url.startswith("https://github.com/"):
                    result["url"] = latest_url
                current_version = _version_tuple(current)
                latest_version = _version_tuple(latest)
                result["available"] = bool(
                    current_version and latest_version and latest_version > current_version
                )
                if not latest:
                    result["error"] = "The GitHub project has no published release tag."
            except (
                urllib.error.URLError, TimeoutError, OSError,
                UnicodeError, json.JSONDecodeError, AbyssError,
            ) as exc:
                result["error"] = str(exc)
            results.append(result)
        return results

    def ue4ss_state(self) -> str:
        """Distinguish a complete UE4SS installation from a partial one."""
        if not self.game:
            return "Not checked"
        has_loader = (self.game.win64 / "dwmapi.dll").is_file()
        has_runtime = (self.game.ue4ss_dir / "UE4SS.dll").is_file()
        if has_loader and has_runtime:
            return "Installed"
        if has_loader or has_runtime:
            return "Partial install"
        return "Not installed"

    def set_mod_enabled(self, mod_id: str, enabled: bool) -> None:
        mod = next((m for m in self.mods if m.get("id") == mod_id), None)
        if not mod:
            raise AbyssError("That mod isn't in the ABYSS library.")
        if bool(mod.get("enabled")) == enabled:
            return
        if enabled:
            requires_ue4ss = any(item.get("target") in {"ue4ss", "logicmod"} for item in mod.get("files", []))
            if requires_ue4ss and not self.ue4ss_installed():
                raise AbyssError("This mod needs Subnautica 2 UE4SS (including the Blueprint/LogicMods loader). Install it in Dependencies first.")
            owners = self._active_destination_owners(skip_id=mod_id)
            destinations: list[tuple[dict, Path, Path]] = []
            for item in mod.get("files", []):
                destination = self._resolve_mod_dest(item)
                destination_key = str(destination).casefold()
                if destination_key in owners:
                    raise AbyssError(f"File conflict: {destination.name} is already supplied by {owners[destination_key]}")
                stored = self.library_dir / mod_id / "files" / item["store"]
                if not stored.is_file() or sha256_file(stored) != item.get("sha256"):
                    raise AbyssError(f"The library copy for {mod['name']} is missing or changed: {item['store']}")
                if destination.exists() or destination.is_symlink():
                    raise AbyssError(
                        f"ABYSS won't overwrite an existing file: {destination}\n"
                        "Move that file out of the game folder or back it up manually, then try again."
                    )
                destinations.append((item, stored, destination))

            created: list[tuple[Path, str]] = []
            previous_enabled = bool(mod.get("enabled"))
            try:
                for item, stored, destination in destinations:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    temp_dest = destination.with_name(
                        destination.name + "." + uuid.uuid4().hex[:8] + ".abyss-tmp"
                    )
                    try:
                        shutil.copy2(stored, temp_dest)
                        temp_dest.replace(destination)
                        created.append((destination, item["sha256"]))
                    finally:
                        temp_dest.unlink(missing_ok=True)
                mod["enabled"] = True
                self.save()
            except Exception:
                # Keep the in-memory state consistent and only roll back files
                # that still match the exact bytes this operation installed.
                mod["enabled"] = previous_enabled
                for path, expected_hash in reversed(created):
                    try:
                        if path.is_file() and sha256_file(path) == expected_hash:
                            path.unlink()
                    except OSError:
                        pass
                raise
        else:
            warnings = self._disable_files(mod)
            mod["enabled"] = False
            self.save()
            if warnings:
                raise AbyssError("Mod disabled, but ABYSS left modified files in place for safety:\n" + "\n".join(warnings))

    def _disable_files(self, mod: dict) -> list[str]:
        warnings: list[str] = []
        for item in mod.get("files", []):
            try:
                destination = self._resolve_mod_dest(item)
            except (AbyssError, OSError) as exc:
                warnings.append(str(exc))
                continue
            if not destination.exists():
                continue
            try:
                if sha256_file(destination) != item.get("sha256"):
                    warnings.append(f"Left changed file untouched: {destination}")
                    continue
                destination.unlink()
            except OSError as exc:
                warnings.append(f"Couldn't remove {destination}: {exc}")
        return warnings

    def remove_mod(self, mod_id: str) -> None:
        mod = next((m for m in self.mods if m.get("id") == mod_id), None)
        if not mod:
            return
        if mod.get("enabled"):
            warnings = self._disable_files(mod)
            if warnings:
                mod["enabled"] = False
                self.save()
                raise AbyssError("Some files were left untouched because they changed:\n" + "\n".join(warnings))
        self.mods = [m for m in self.mods if m.get("id") != mod_id]
        shutil.rmtree(self.library_dir / mod_id, ignore_errors=True)
        self.save()

    def import_ue4ss_dependency(self, archive: str | Path) -> int:
        if not self.game:
            raise AbyssError("Set your Subnautica 2 game folder first.")
        archive = Path(archive).expanduser().resolve()
        if not archive.is_file() or archive.suffix.lower() not in (".zip", ".7z", ".rar"):
            raise AbyssError("Select the downloaded UE4SS package archive (.zip, .7z, or .rar).")

        stage_parent = Path(tempfile.mkdtemp(prefix="abyss-ue4ss-"))
        stage = stage_parent / "payload"
        stage.mkdir()
        try:
            extract_archive(archive, stage)
            dwmapi = next((p for p in stage.rglob("*") if p.is_file() and p.name.casefold() == "dwmapi.dll"), None)
            ue4ss_dirs = [
                p for p in stage.rglob("*")
                if p.is_dir() and p.name.casefold() == "ue4ss"
                and any(x.is_file() and x.name.casefold() == "ue4ss.dll" for x in p.rglob("*"))
            ]
            if not dwmapi or not ue4ss_dirs:
                raise AbyssError(
                    "This doesn't look like the Subnautica 2 UE4SS package. I need both dwmapi.dll "
                    "and a ue4ss folder containing UE4SS.dll. Make sure you downloaded the SN2-specific package."
                )

            ue4ss_dir = ue4ss_dirs[0]
            items: list[tuple[Path, Path]] = [(dwmapi, self.game.win64 / "dwmapi.dll")]
            for file in _file_list(ue4ss_dir):
                items.append((file, self.game.ue4ss_dir / file.relative_to(ue4ss_dir)))

            old_dep = self.dependencies.get("ue4ss") or {}
            old_records = {
                str(rec.get("relative", "")).replace("\\", "/").lower(): rec
                for rec in old_dep.get("files", [])
                if rec.get("relative")
            }
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
            backup_root = self.backup_dir / f"UE4SS-{stamp}"
            rollback_root = stage_parent / "rollback"
            rollback_items: list[tuple[Path, Path | None]] = []
            records: list[dict] = []
            incoming: set[str] = set()

            # Prepare every backup and rollback copy before replacing any live file.
            for source, destination in items:
                if destination.is_symlink():
                    raise AbyssError(f"Refusing to replace a symbolic link in the game folder: {destination}")
                relative = destination.relative_to(self.game.win64).as_posix()
                key = relative.lower()
                if key in incoming:
                    raise AbyssError(f"The UE4SS package contains a duplicate destination: {relative}")
                incoming.add(key)
                previous = old_records.get(key)
                backup_path = previous.get("backup") if previous else None
                original_hash = previous.get("original_hash") if previous else None

                if previous and original_hash:
                    if not backup_path or not Path(backup_path).is_file():
                        raise AbyssError(
                            f"The original backup for {relative} is missing. ABYSS stopped the update "
                            "so it won't overwrite your original game file without a recovery copy."
                        )
                    if sha256_file(Path(backup_path)) != original_hash:
                        raise AbyssError(
                            f"The original backup for {relative} failed its integrity check. "
                            "ABYSS stopped the update to protect your game files."
                        )
                elif not previous and destination.exists():
                    if not destination.is_file():
                        raise AbyssError(f"Cannot back up a non-file game destination: {destination}")
                    backup_file = backup_root / Path(*relative.split("/"))
                    backup_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(destination, backup_file)
                    original_hash = sha256_file(destination)
                    if sha256_file(backup_file) != original_hash:
                        raise AbyssError(f"Backup verification failed for {relative}.")
                    backup_path = str(backup_file)

                rollback_file = None
                if destination.exists():
                    if not destination.is_file():
                        raise AbyssError(f"Cannot update a non-file game destination: {destination}")
                    rollback_file = rollback_root / Path(*relative.split("/"))
                    rollback_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(destination, rollback_file)
                    if sha256_file(rollback_file) != sha256_file(destination):
                        raise AbyssError(f"Temporary recovery copy verification failed for {relative}.")
                rollback_items.append((destination, rollback_file))
                records.append({
                    "relative": relative,
                    "source": str(source),
                    "backup": backup_path,
                    "original_hash": original_hash,
                    "installed_hash": sha256_file(source),
                    "installed": True,
                })

            # Keep records for files managed by the previous package but not present
            # in this one; uninstall still needs to know how to restore their originals.
            for key, previous in old_records.items():
                if key not in incoming:
                    records.append(dict(previous))

            try:
                for source, destination in items:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    temp_dest = destination.with_name(destination.name + "." + uuid.uuid4().hex[:8] + ".abyss-tmp")
                    try:
                        shutil.copy2(source, temp_dest)
                        temp_dest.replace(destination)
                    finally:
                        temp_dest.unlink(missing_ok=True)

                self.dependencies["ue4ss"] = {
                    "installed": True,
                    "installed_at": datetime.now(timezone.utc).isoformat(),
                    "package": archive.name,
                    "files": records,
                    "backup_dir": str(backup_root) if backup_root.exists() else old_dep.get("backup_dir"),
                }
                self.save()
            except Exception:
                for destination, rollback_file in reversed(rollback_items):
                    try:
                        if rollback_file and rollback_file.is_file():
                            restore_temp = destination.with_name(destination.name + ".abyss-restore-tmp")
                            shutil.copy2(rollback_file, restore_temp)
                            restore_temp.replace(destination)
                        else:
                            destination.unlink(missing_ok=True)
                    except OSError:
                        pass
                if old_dep:
                    self.dependencies["ue4ss"] = old_dep
                else:
                    self.dependencies.pop("ue4ss", None)
                raise
            return len(items)
        finally:
            shutil.rmtree(stage_parent, ignore_errors=True)

    def uninstall_ue4ss(self) -> tuple[int, list[str]]:
        if not self.game:
            raise AbyssError("Set your Subnautica 2 game folder first.")
        dep = self.dependencies.get("ue4ss")
        if not dep:
            return 0, []
        enabled_ue4ss = [
            m["name"] for m in self.mods
            if m.get("enabled") and any(
                f.get("target") in {"ue4ss", "logicmod"} for f in m.get("files", [])
            )
        ]
        if enabled_ue4ss:
            raise AbyssError("Disable or remove these UE4SS mods first: " + ", ".join(enabled_ue4ss))

        restored = 0
        warnings: list[str] = []
        remaining: list[dict] = []
        for rec in dep.get("files", []):
            relative = safe_relative(rec["relative"])
            dest = (self.game.win64 / relative).resolve()
            try:
                dest.relative_to(self.game.win64.resolve())
            except ValueError:
                warnings.append(f"Skipped unsafe path: {relative}")
                remaining.append(rec)
                continue

            is_installed = rec.get("installed", True)
            if is_installed and dest.exists():
                if not dest.is_file() or sha256_file(dest) != rec.get("installed_hash"):
                    warnings.append(f"Left changed file untouched: {dest}")
                    remaining.append(rec)
                    continue

            backup_value = rec.get("backup")
            backup_file = Path(backup_value).resolve() if backup_value else None
            if rec.get("original_hash"):
                if not backup_file or not backup_file.is_file():
                    warnings.append(f"Original backup is missing; left the managed file untouched: {dest}")
                    remaining.append(rec)
                    continue
                try:
                    backup_file.relative_to(self.backup_dir.resolve())
                except ValueError:
                    warnings.append(f"Skipped backup outside ABYSS's backup folder: {backup_file}")
                    remaining.append(rec)
                    continue
                if sha256_file(backup_file) != rec.get("original_hash"):
                    warnings.append(f"Original backup failed its integrity check: {backup_file}")
                    remaining.append(rec)
                    continue

            try:
                if backup_file:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    restore_temp = dest.with_name(
                        dest.name + "." + uuid.uuid4().hex[:8] + ".abyss-restore-tmp"
                    )
                    try:
                        shutil.copy2(backup_file, restore_temp)
                        if rec.get("original_hash") and sha256_file(restore_temp) != rec["original_hash"]:
                            raise OSError("The recovery copy failed its integrity check.")
                        # Replace the managed file atomically instead of deleting it first.
                        restore_temp.replace(dest)
                        restored += 1
                    finally:
                        restore_temp.unlink(missing_ok=True)
                elif is_installed and dest.exists():
                    dest.unlink()
            except OSError as exc:
                warnings.append(f"Couldn't restore {dest}: {exc}")
                remaining.append(rec)

        if remaining:
            dep["files"] = remaining
            self.dependencies["ue4ss"] = dep
        else:
            self.dependencies.pop("ue4ss", None)
        self.save()
        return restored, warnings


    def external_mods(self) -> list[dict]:
        """Find mod files already present in game folders but not owned by ABYSS."""
        if not self.game:
            return []
        managed_destinations: set[str] = set()
        for mod in self.mods:
            if mod.get("enabled"):
                for item in mod.get("files", []):
                    try:
                        managed_destinations.add(str(self._resolve_mod_dest(item)).casefold())
                    except AbyssError:
                        pass
        found: list[dict] = []
        mods_dir = self.game.ue4ss_mods_dir
        if mods_dir.is_dir():
            for child in sorted(mods_dir.iterdir(), key=lambda p: p.name.lower()):
                if not child.is_dir() or child.name.lower() in {"shared", "keybinds"}:
                    continue
                has_mod_marker = _is_mod_folder(child) or any(child.rglob("*.lua")) or any(child.rglob("*.dll"))
                if not has_mod_marker:
                    continue
                files = [p for p in _file_list(child) if str(p).casefold() not in managed_destinations]
                if files:
                    found.append({
                        "id": "external-ue4ss-" + child.name,
                        "name": child.name,
                        "type": "UE4SS",
                        "enabled": None,
                        "source": "External",
                        "file_count": len(files),
                    })
        pak_dir = self.game.pak_mods_dir
        if pak_dir.is_dir():
            grouped: dict[str, list[Path]] = {}
            for file in pak_dir.rglob("*"):
                if file.is_file() and file.suffix.lower() in (".pak", ".ucas", ".utoc"):
                    if str(file).casefold() not in managed_destinations:
                        grouped.setdefault(file.stem, []).append(file)
            for stem, files in sorted(grouped.items(), key=lambda kv: kv[0].lower()):
                found.append({
                    "id": "external-pak-" + stem,
                    "name": stem,
                    "type": "PAK",
                    "enabled": None,
                    "source": "External",
                    "file_count": len(files),
                })
        return found

    def remove_all_managed(self) -> tuple[int, int, list[str]]:
        """Remove ABYSS-owned mods and its UE4SS runtime, preserving unknown files."""
        warnings: list[str] = []
        mod_count = len(self.mods)
        for mod in self.mods:
            if mod.get("enabled"):
                warnings.extend(self._disable_files(mod))
                mod["enabled"] = False
        self.save()
        if warnings:
            raise AbyssError(
                "Some mod files were changed outside ABYSS, so they were left in place. "
                "Resolve these files before removing the managed library:\n" + "\n".join(warnings)
            )
        for mod in self.mods:
            shutil.rmtree(self.library_dir / mod.get("id", ""), ignore_errors=True)
        self.mods = []
        self.save()
        restored = 0
        if self.dependencies.get("ue4ss"):
            restored, dep_warnings = self.uninstall_ue4ss()
            warnings.extend(dep_warnings)
        return mod_count, restored, warnings

    def diagnostics(self) -> list[tuple[str, str, str]]:
        result: list[tuple[str, str, str]] = []
        if not self.game:
            result.append(("Game folder", "Not set", "Choose the folder where Subnautica 2 is installed."))
            result.append(("Game executable", "Unknown", "Set the game folder to check the executable."))
            result.append(("UE4SS", "Not checked", "UE4SS is only needed for script mods."))
            result.append(("7-Zip", "Installed" if self.seven_zip_installed() else "Optional / missing", "ZIP works without 7-Zip."))
        else:
            result.append(("Game folder", "Found", str(self.game.root)))
            if self.game.executable:
                result.append(("Game executable", "Found", str(self.game.executable)))
            elif self.game.win64.name.casefold() == "wingdk":
                result.append((
                    "Game executable",
                    "Store-managed",
                    "Xbox / Game Pass WinGDK layout detected. Launch Subnautica 2 from the Xbox app; ABYSS can still manage mods in this folder.",
                ))
            else:
                result.append((
                    "Game executable",
                    "Not found",
                    "Expected Subnautica2.exe in Binaries\\Win64. Verify the selected Steam/Epic game folder.",
                ))
            ue4ss_state = self.ue4ss_state()
            ue4ss_details = "UE4SS is only required for script and DLL mods."
            if ue4ss_state == "Partial install":
                ue4ss_details = "Only part of the UE4SS runtime is present. Reinstall the Subnautica 2-specific package."
            result.append(("UE4SS", ue4ss_state, ue4ss_details))
            result.append((
                "7-Zip",
                "Installed" if self.seven_zip_installed() else "Optional / missing",
                "ZIP works without 7-Zip. Install it only for .7z or .rar archives.",
            ))

        enabled = sum(1 for mod in self.mods if mod.get("enabled"))
        result.append(("Managed mods", str(len(self.mods)), f"{enabled} enabled"))
        integrity_issues = 0
        conflict_count = 0
        for mod in self.mods:
            warnings = self.inspect_mod(mod.get("id", ""))
            integrity_issues += sum(
                1 for warning in warnings
                if "library file" in warning.lower() or "integrity check failed" in warning.lower()
                or "enabled file is missing" in warning.lower()
                or "enabled file was changed" in warning.lower()
            )
            conflict_count += len(self.mod_conflicts(mod.get("id", "")))
        result.append((
            "Mod compatibility",
            f"{conflict_count} conflict(s)" if conflict_count else "No blocking conflicts",
            f"{integrity_issues} file integrity issue(s); {len(self.mods) - enabled} disabled mod(s) checked.",
        ))

        dependency = self.dependencies.get("ue4ss") or {}
        backup_count = sum(1 for item in dependency.get("files", []) if item.get("backup"))
        missing_backups = 0
        for item in dependency.get("files", []):
            backup = item.get("backup")
            if backup:
                backup_path = Path(backup)
                if not backup_path.is_file() or (
                    item.get("original_hash") and sha256_file(backup_path) != item.get("original_hash")
                ):
                    missing_backups += 1
        result.append((
            "Dependency backups",
            "Ready" if not missing_backups else "Needs attention",
            f"{backup_count} original file backup(s); {missing_backups} missing or invalid.",
        ))
        result.append(("Backup folder", "Ready", str(self.backup_dir)))
        return result


def launch_game(game: GamePaths) -> str:
    is_steam_install = "steamapps" in str(game.root).lower()
    if os.name == "nt" and is_steam_install:
        try:
            os.startfile(f"steam://run/{STEAM_APP_ID}")  # type: ignore[attr-defined]
            return "through Steam"
        except OSError:
            pass
    if game.executable and game.executable.is_file():
        subprocess.Popen([str(game.executable)], cwd=str(game.executable.parent))
        return "from the game folder"
    if game.win64.name.casefold() == "wingdk":
        raise AbyssError(
            "This Xbox / Game Pass install uses WinGDK. Launch Subnautica 2 from the Xbox app. "
            "ABYSS can still manage mods in the detected game folder."
        )
    raise AbyssError("I couldn't find Subnautica2.exe. Verify the game folder in Settings.")


def open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
