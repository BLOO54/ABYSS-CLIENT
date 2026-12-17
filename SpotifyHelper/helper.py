import asyncio, ctypes, math, os, time, traceback
import psutil
from overlay import Window
from audio import LOW, Engine
from winrt.windows.storage.streams import Buffer, InputStreamOptions
from pathlib import Path
from pycaw.pycaw import AudioUtilities
from pycaw.api.audioclient import IChannelAudioVolume
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Media

TEMP = Path(os.environ["TEMP"])
STATE = TEMP / "tadpole_radio.txt"
SAVED = TEMP / "tadpole_radio_volume.txt"  # your normal Spotify volume


found_at, found = 0.0, []


def spotify():
    """Searching Windows for Spotify is slow, so only do it every 2 seconds."""
    global found_at, found
    if not found or time.time() - found_at > 2:
        found = [s for s in AudioUtilities.GetAllSessions()
                 if s.Process and s.Process.name().lower() == "spotify.exe"]
        found_at = time.time()
    return found


def volumes():
    return [s.SimpleAudioVolume for s in spotify()]


def set_pan(pan):
    # turn down the ear facing away from the Tadpole
    for s in spotify():
            channels = s._ctl.QueryInterface(IChannelAudioVolume)
            if channels.GetChannelCount() >= 2:
                channels.SetChannelVolume(0, math.cos(max(0.0, pan) * 1.35), None)
                channels.SetChannelVolume(1, math.cos(max(0.0, -pan) * 1.35), None)


async def control(play):
    manager = await Media.request_async()
    for session in manager.get_sessions():
        if "spotify" in session.source_app_user_model_id.lower():
            await (session.try_play_async() if play else session.try_pause_async())
            return True
    print("Spotify not found. Open it and play any song once.")
    return False


engine, engine_problem = None, ""


def engine_problem_note(text):
    global engine_problem
    engine_problem = text


def start_engine():
    """Turn Spotify down first, wait, then listen, so nothing loud slips through."""
    global engine, engine_problem
    try:
        root = next(p for p in psutil.process_iter(["name"])
                    if (p.info["name"] or "").lower() == "spotify.exe"
                    and (p.parent() is None or p.parent().name().lower() != "spotify.exe"))
        set_pan(0.0)
        for v in volumes():
            v.SetMasterVolume(LOW, None)
        time.sleep(0.4)
        engine = Engine(root.pid)
    except Exception as error:  # fall back to the simple volume control
        engine_problem = repr(error)


def stop_engine():
    global engine
    if engine:
        engine.stop()
        engine = None
        time.sleep(0.2)


def restore():
    stop_engine()
    set_pan(0.0)
    if SAVED.exists():
        found = volumes()
        for v in found:
            v.SetMasterVolume(float(SAVED.read_text()), None)
        if found:
            SAVED.unlink()


def game_running():
    return any((p.info["name"] or "").lower().startswith("subnautica2")
               for p in psutil.process_iter(["name"]))


def process_name(pid):
    try:
        return psutil.Process(pid).name().lower()
    except psutil.Error:
        return ""


cover_problem = [""]


async def album_cover(info):
    try:
        stream = await info.thumbnail.open_read_async()
        buffer = Buffer(stream.size)
        result = await stream.read_async(buffer, stream.size, InputStreamOptions.READ_AHEAD)
        cover_problem[:] = [""]
        return bytes(memoryview(result))
    except Exception as error:  # show the note instead, and remember why
        cover_problem[:] = [repr(error)]
        return None


async def now_playing():
    try:
        manager = await Media.request_async()
        for session in manager.get_sessions():
            if "spotify" in session.source_app_user_model_id.lower():
                info = await session.try_get_media_properties_async()
                try:
                    cover = await asyncio.wait_for(album_cover(info), 1.5)
                except asyncio.TimeoutError:
                    cover_problem[:] = ["took too long"]
                    cover = None
                return info.title, info.artist, cover
    except OSError:
        pass
    return "Spotify", "Play a song", None


async def main():
    playing, was_inside, seen, changed = False, False, None, 0.0
    level, inside, target_pan, volume, pan = -1.0, False, 0.0, 0.0, 0.0
    behind = 0.0
    checked, asked, track, drawn = 0.0, 0.0, ("Spotify", "", None), None
    lookup, noted, popped = None, 0.0, None
    current, old, swapped = None, None, 0.0
    restore()
    window = Window()
    try:
        while True:
            now = time.time()
            if now - checked > 5:
                checked = now
                if not game_running():
                    break
            try:
                count, a, b, c, e = STATE.read_text().split()
                level, inside, target_pan = float(a), b == "1", float(c)
                behind = float(e)
                if count != seen:
                    changed = now if seen is not None else 0.0
                    seen = count
            except (OSError, ValueError):
                pass  # missing or half written: keep the last reading
            alive = now - changed < 3
            want = alive and level >= 0
            entered = alive and inside and not was_inside
            was_inside = alive and inside
            if want != playing:
                if want:
                    found = volumes()
                    if found and not SAVED.exists():
                        SAVED.write_text(str(found[0].GetMasterVolume()))
                    playing = await control(True)
                    volume, pan = 0.0, target_pan
                    if playing:
                        start_engine()
                    if not playing:
                        await asyncio.sleep(3)
                else:
                    await control(False)
                    restore()
                    playing = False
            elif entered and playing:
                await control(True)  # resume if you paused it
            if playing and SAVED.exists():
                # glide toward the new values so nothing jumps
                volume += (level - volume) * 0.3
                pan += (target_pan - pan) * 0.3
                normal = float(SAVED.read_text())
                if engine and (engine.failed or not psutil.pid_exists(engine.pid)):
                    engine_problem_note(engine.failed or "Spotify closed")
                    stop_engine()
                if engine:
                    for v in volumes():
                        if abs(v.GetMasterVolume() - LOW) > 0.005:
                            v.SetMasterVolume(LOW, None)
                    engine.effects.target = (max(0.0, volume), pan, inside, behind, normal)
                else:
                    for v in volumes():
                        v.SetMasterVolume(normal * max(0.0, volume), None)
                    set_pan(max(-1.0, min(1.0, pan)))
            if lookup and lookup.done():
                if not lookup.cancelled() and not lookup.exception():
                    track = lookup.result()
                lookup = None
            if lookup is None and now - asked > 1:
                asked = now
                lookup = asyncio.create_task(asyncio.wait_for(
                    asyncio.to_thread(asyncio.run, now_playing()), 4))
            if now - noted > 2:
                noted = now
                (TEMP / "tadpole_radio_status.log").write_text(
                    f"alive={alive} level={level} inside={inside} playing={playing} "
                    f"game_in_front={window.game_in_front(process_name)} song={track[0]!r} "
                    f"cover_bytes={len(track[2] or b'')} cover_problem={cover_problem[0]} "
                    f"own_sound={engine is not None} sound_problem={engine_problem}", encoding="utf-8")
            view = None
            if alive and window.game_in_front(process_name):
                title, artist, cover = track if inside else ("", "", None)
                view = (inside, title, artist, level < 0 and inside, cover)
            # slide in each time you get into the Tadpole
            if not (alive and inside):
                popped = None
            elif popped is None:
                popped = now
            if view and inside:
                if view != current:  # new song while you are inside
                    if current and popped != now:
                        old, swapped = current, now
                    current = view
                view += (min(1.0, (now - popped) / 0.35), old, min(1.0, (now - swapped) / 0.45))
            else:
                current, old = None, None
            if view != drawn:
                window.show(*view) if view else window.hide()
                drawn = view
            window.pump()
            await asyncio.sleep(0.015 if popped and (now - popped < 0.4 or now - swapped < 0.5) else 0.05)
    finally:
        if playing:
            await control(False)
        restore()


# only one helper at a time
ctypes.windll.kernel32.CreateMutexW(None, False, "TadpoleRadioHelper")
if ctypes.windll.kernel32.GetLastError() != 183:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception:
        (TEMP / "tadpole_radio_error.log").write_text(traceback.format_exc())
