import ctypes
import io
from functools import lru_cache
from ctypes import wintypes as W
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WHITE, BLUE, RING, DARK = (255, 255, 255, 255), (150, 215, 245, 255), (110, 195, 235, 255), (16, 70, 110, 215)


def font(size, bold=True):
    for name in ("segoeuib.ttf" if bold else "segoeui.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def fit(d, text, f, width):
    if d.textlength(text, font=f) <= width:
        return text
    while text and d.textlength(text + "...", font=f) > width:
        text = text[:-1]
    return text + "..."


def render(inside, title, artist, off=False, cover=None, rise=0):
    """A light hologram: faint glass, scan lines and glowing corners."""
    w, h = (380, 92) if inside else (52, 40)
    if inside:
        texts = ("Radio off", "F6 to turn on") if off else (title, artist)
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        need = max(probe.textlength(texts[0], font=font(32)), probe.textlength(texts[1], font=font(25, False)))
        w = int(min(300, max(220, (need + 220) / 2)))
    W2, H2 = w * 2, h * 2
    cyan = (235, 120, 100, 255) if off else (120, 230, 255, 255)
    im = Image.new("RGBA", (W2, H2))
    d = ImageDraw.Draw(im)
    for x in range(W2):  # glass that fades out toward the left
        fade = 0.25 + 0.75 * x / W2 if inside else 1
        d.line((x, 6, x, H2 - 7), fill=(20, 110, 160, int(105 * fade)))
    for y in range(8, H2 - 8, 6):
        d.line((8, y, W2 - 9, y), fill=(150, 235, 255, 22))
    lines = Image.new("RGBA", im.size)
    g = ImageDraw.Draw(lines)
    for x, sx in ((5, 1), (W2 - 6, -1)):
        for y, sy in ((5, 1), (H2 - 6, -1)):
            g.line((x + 20 * sx, y, x, y, x, y + 20 * sy), fill=cyan, width=3)
    if not inside:  # small equalizer bars
        for i, tall in enumerate((20, 40, 28, 34)):
            x = 27 + i * 14
            g.rectangle((x, H2 // 2 + 20 - tall, x + 7, H2 // 2 + 20), fill=cyan)
    else:
        box = (W2 - 156, 22, W2 - 16, 162)  # album cover, 70 px on screen
        art = None
        if cover and not off:
            try:
                art = Image.open(io.BytesIO(cover)).convert("RGBA").resize((140, 140), Image.LANCZOS)
            except OSError:
                pass
        if art:
            art.putalpha(230)
            im.paste(art, box[:2])
        else:
            d.rectangle(box, fill=(10, 60, 100, 200))
            x, y = W2 - 98, 118
            d.ellipse((x - 14, y - 10, x + 10, y + 8), fill=cyan)
            d.rectangle((x + 4, y - 60, x + 10, y), fill=cyan)
            d.polygon([(x + 10, y - 60), (x + 34, y - 44), (x + 34, y - 32), (x + 10, y - 46)], fill=cyan)
        g.rectangle((box[0] - 3, box[1] - 3, box[2] + 2, box[3] + 2), outline=cyan, width=2)
        if off:
            title, artist = "Radio off", "F6 to turn on"
        right = W2 - 178
        for text, f, y, color in ((title, font(32), 68, WHITE), (artist, font(25, False), 118, (150, 230, 255, 255))):
            text = fit(d, text, f, right - 24)
            g.text((right, y + rise), text, font=f, anchor="rm", fill=color)
    glow = lines.filter(ImageFilter.GaussianBlur(5))
    im.alpha_composite(glow)
    im.alpha_composite(lines)
    return im.resize((w, h), Image.LANCZOS)


@lru_cache(maxsize=8)
def still(view):
    """Draw each picture once and reuse it while it slides."""
    return render(*view)


def changing(old, new, t):
    """Old song fades out, new one rises in. The same cover just stays put."""
    ease = 1 - (1 - t) ** 3
    before, after = still(old), render(*new, rise=round((1 - ease) * 30))
    w = max(before.width, after.width)
    frames = []
    for picture in (before, after):
        full = Image.new("RGBA", (w, picture.height))
        full.paste(picture, (w - picture.width, 0))
        frames.append(full)
    return Image.blend(frames[0], frames[1], ease)


class Blend(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ubyte) for n in ("op", "flags", "alpha", "format")]


class Header(ctypes.Structure):
    _fields_ = [("size", W.DWORD), ("width", W.LONG), ("height", W.LONG), ("planes", W.WORD),
                ("bits", W.WORD), ("rest", W.DWORD * 6)]


class Window:
    """A see-through window that mouse clicks pass through."""

    def __init__(self):
        self.u, self.g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        u, g = self.u, self.g
        u.SetProcessDPIAware()
        u.CreateWindowExW.restype = W.HWND
        u.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
        u.GetDC.restype, u.GetDC.argtypes = W.HDC, [W.HWND]
        u.ReleaseDC.argtypes = [W.HWND, W.HDC]
        u.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
        u.UpdateLayeredWindow.argtypes = [W.HWND, W.HDC, ctypes.c_void_p, ctypes.c_void_p, W.HDC,
                                          ctypes.c_void_p, W.DWORD, ctypes.c_void_p, W.DWORD]
        g.CreateCompatibleDC.restype, g.CreateCompatibleDC.argtypes = W.HDC, [W.HDC]
        g.CreateDIBSection.restype = W.HBITMAP
        g.CreateDIBSection.argtypes = [W.HDC, ctypes.c_void_p, W.UINT, ctypes.c_void_p, W.HANDLE, W.DWORD]
        g.SelectObject.restype, g.SelectObject.argtypes = W.HGDIOBJ, [W.HDC, W.HGDIOBJ]
        g.DeleteObject.argtypes = [W.HGDIOBJ]
        g.DeleteDC.argtypes = [W.HDC]
        style = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000
        self.hwnd = u.CreateWindowExW(style, "STATIC", "Tadpole Radio", 0x80000000, 0, 0, 1, 1, None, None, None, None)
        self.screen = u.GetSystemMetrics(0), u.GetSystemMetrics(1)

    def show(self, inside, title, artist, off, cover, step=1.0, old=None, swap=1.0):
        view = (inside, title, artist, off, cover)
        s = self.screen[1] / 1080
        im = changing(old, view, swap) if old and swap < 1 else still(view)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        # inside: above the wrench and power gauges. outside: top right corner
        right, top = (135, 765) if inside else (20, 20)
        pos = W.POINT(self.screen[0] - round(right * s) - im.width, round(top * s))
        ease = 1 - (1 - step) ** 3  # fast at first, then settles
        pos.x += round((1 - ease) * 70 * s)
        size, src, blend = W.SIZE(*im.size), W.POINT(0, 0), Blend(0, 0, int(255 * ease), 1)
        r, g_, b, a = im.convert("RGBa").split()
        data = Image.merge("RGBA", (b, g_, r, a)).tobytes()
        screen = self.u.GetDC(None)
        dc = self.g.CreateCompatibleDC(screen)
        head, bits = Header(40, im.width, -im.height, 1, 32), ctypes.c_void_p()
        bitmap = self.g.CreateDIBSection(dc, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, data, len(data))
        old = self.g.SelectObject(dc, bitmap)
        self.u.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(pos), ctypes.byref(size), dc,
                                   ctypes.byref(src), 0, ctypes.byref(blend), 2)
        self.g.SelectObject(dc, old)
        self.g.DeleteObject(bitmap)
        self.g.DeleteDC(dc)
        self.u.ReleaseDC(None, screen)
        self.u.ShowWindow(self.hwnd, 4)

    def hide(self):
        self.u.ShowWindow(self.hwnd, 0)

    def pump(self):
        msg = W.MSG()
        while self.u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            self.u.DispatchMessageW(ctypes.byref(msg))

    def game_in_front(self, process_name):
        pid = W.DWORD()
        self.u.GetForegroundWindow.restype = W.HWND
        self.u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.c_void_p]
        self.u.GetWindowThreadProcessId(self.u.GetForegroundWindow(), ctypes.byref(pid))
        return process_name(pid.value).startswith("subnautica2")
