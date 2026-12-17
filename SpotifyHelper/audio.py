"""Our own sound: hear Spotify (turned very low), change it, play it. Nothing is saved."""
import math, os, threading, time
import numpy as np
from scipy.signal import butter, sosfilt

RATE, LOW = 48000, 0.02  # LOW = Spotify's volume while we play our own copy
DELAY = int(RATE * 0.09)  # echo time


class Effects:
    def __init__(self):
        self.target = (0.0, 0.0, True, 0.0, 0.0)  # volume, pan, inside, behind, normal volume
        self.left = self.right = self.wet = 0.0
        self.cutoff = 4000.0
        self.zi = np.zeros((1, 2, 2))
        self.echo = np.zeros((DELAY, 2), np.float32)
        self.at = 0
        self.muffle = self.echoes = 1.0
        self.test = 0.0
        self.read_at = 0.0

    def process(self, block):
        n = len(block)
        volume, pan, inside, behind, normal = self.target
        # Spotify at 2% can never be louder than 0.02. If it is, stay silent.
        if np.abs(block).max(initial=0) > LOW * 1.5:
            return np.zeros_like(block)
        sound = block * (normal / LOW)
        if time.time() - self.read_at > 1:
            self.read_at = time.time()
            try:
                with open(os.path.join(os.environ["LOCALAPPDATA"], "TadpoleRadio", "settings.txt")) as f:
                    values = [float(x) for x in f.read().split()]
                self.muffle, self.echoes = values[3], values[4]
                self.test = values[5] if len(values) > 5 else 0.0
            except (OSError, KeyError, ValueError, IndexError):
                pass
        # farther away = fewer high notes; behind you = fewer still
        goal = 500 * (4500 / 500) ** max(0.0, min(1.0, volume)) * (1 - 0.35 * behind) / max(0.1, self.muffle)
        if self.test:  # experiment: the muffling slowly sways, like moving water
            goal *= 1 + 0.3 * math.sin(2 * math.pi * 0.35 * time.time())
        goal = max(200.0, min(18000.0, goal))
        self.cutoff += (goal - self.cutoff) * 0.08
        muffled, self.zi = sosfilt(butter(2, self.cutoff, fs=RATE, output="sos"), sound, axis=0, zi=self.zi)
        wet = self.wet + ((0.0 if inside else 1.0) - self.wet) * 0.1
        mix = np.linspace(self.wet, wet, n)[:, None]
        self.wet = wet
        out = sound * (1 - mix) + muffled * mix * 1.15
        # soft underwater echo, only outside
        spots = (self.at + np.arange(n)) % DELAY
        old = self.echo[spots]
        self.echo[spots] = muffled + old * 0.3
        self.at = (self.at + n) % DELAY
        out += old * mix * 0.18 * self.echoes
        # volume and left/right, ramped so nothing clicks
        left = volume * math.cos(max(0.0, pan) * 1.35)
        right = volume * math.cos(max(0.0, -pan) * 1.35)
        out *= np.linspace((self.left, self.right), (left, right), n)
        self.left, self.right = left, right
        return np.clip(out, -0.98, 0.98).astype(np.float32)


class Engine:
    def __init__(self, pid):
        import sounddevice
        from proctap import ProcessAudioCapture
        self.pid, self.running, self.failed = pid, True, ""
        self.effects, self.waiting, self.lock = Effects(), bytearray(), threading.Lock()
        self.capture = ProcessAudioCapture(pid)
        self.capture.start()
        self.out = sounddevice.OutputStream(samplerate=RATE, channels=2, dtype="float32",
                                            blocksize=480, latency="low", callback=self.play)
        self.out.start()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()

    def listen(self):
        try:
            while self.running:
                chunk = self.capture.read(timeout=0.1)
                if chunk:
                    with self.lock:
                        self.waiting += chunk
                        extra = len(self.waiting) - RATE * 8 * 15 // 100  # keep under 150 ms
                        if extra > 0:
                            del self.waiting[: extra - extra % 8]
        except Exception as error:
            self.failed = repr(error)

    def play(self, outdata, frames, time_info, status):
        try:
            with self.lock:
                data = bytes(self.waiting[: frames * 8])
                del self.waiting[: len(data)]
            block = np.zeros((frames, 2), np.float32)
            got = np.frombuffer(data[: len(data) // 8 * 8], np.float32).reshape(-1, 2)
            block[: len(got)] = got
            outdata[:] = self.effects.process(block)
        except Exception as error:
            self.failed = repr(error)
            outdata.fill(0)

    def stop(self):
        self.running = False
        for step in (self.out.stop, self.out.close, lambda: self.thread.join(1), self.capture.close):
            try:
                step()
            except Exception:
                pass
