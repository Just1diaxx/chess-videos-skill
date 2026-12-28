"""Narration per beat (local Kokoro or supplied audio), word times, sound effects and the final mix."""
import difflib
import hashlib
import os
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

RATE = 24000
SKILL = Path(__file__).resolve().parent.parent
VOICES = {"en": ("am_michael", "en-us"), "it": ("im_nicola", "it"), "es": ("em_alex", "es"),
          "fr": ("ff_siwis", "fr-fr"), "pt": ("pm_alex", "pt-br")}
# voices offered in the audition; the first letter is the accent/language, the second f/m
AUDITION = {"en": ["am_michael", "am_puck", "af_heart", "af_bella", "bm_george", "bf_emma"],
            "it": ["im_nicola", "if_sara"], "es": ["em_alex", "ef_dora"], "fr": ["ff_siwis"], "pt": ["pm_alex", "pf_dora"]}


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def write_wav(path, samples):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())


def kokoro_dir():
    for d in (os.environ.get("CHESS_VIDEO_KOKORO_DIR"), SKILL / "models", Path.home() / ".cache/chess-videos",
              Path.home() / "Documents/roblox-stories/tools/models"):
        if d and (Path(d) / "kokoro-v1.0.onnx").exists():
            return Path(d)
    raise SystemExit("Kokoro model not found. Put kokoro-v1.0.onnx and voices-v1.0.bin in the skill's models/ folder, "
                     "set CHESS_VIDEO_KOKORO_DIR, or give every beat an \"audio\" file.")


def trim(samples):
    loud = np.flatnonzero(np.abs(samples) > 0.012)
    if not len(loud):
        return samples
    return samples[max(0, loud[0] - 600): loud[-1] + 2400]


def spread(words, duration):
    weights = [len(w) + 2 for w in words]
    total, t, out = sum(weights), 0.0, []
    for w, k in zip(words, weights):
        out.append((w, t))
        t += duration * 0.94 * k / total
    return out


class Narrator:
    def __init__(self, project, cache, base_dir):
        self.language = project.get("language", "en")
        voice, self.lang = VOICES.get(self.language, VOICES["en"])
        self.voice = project.get("voice", voice)
        if self.language == "en" and self.voice.startswith("b"):
            self.lang = "en-gb"
        self.speed = project.get("speed", 1.05)
        self.cache, self.base = cache, base_dir
        self.cache.mkdir(parents=True, exist_ok=True)
        self._tts = None
        self._stt = None

    def speak(self, beat):
        if beat.get("audio"):
            return decode(self.base / beat["audio"])
        text = beat.get("speak", beat["say"])  # 'speak' can respell for pronunciation
        key = hashlib.sha1(f"{self.voice}|{self.speed}|{text}".encode()).hexdigest()[:16]
        path = self.cache / f"{key}.wav"
        if not path.exists():
            if self._tts is None:
                from kokoro_onnx import Kokoro
                d = kokoro_dir()
                self._tts = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
            samples, rate = self._tts.create(text, voice=self.voice, speed=self.speed, lang=self.lang)
            assert rate == RATE
            write_wav(path, trim(samples))
        return decode(path)

    def word_times(self, beat, samples):
        """Times for the caption words. Whisper when available, matched to the script's own words."""
        words = beat["say"].split()
        duration = len(samples) / RATE
        guess = spread(words, duration)
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            return guess
        if self._stt is None:
            self._stt = WhisperModel(os.environ.get("CHESS_VIDEO_WHISPER", "small"), device="cpu", compute_type="int8")
        # pass samples, not a path: faster-whisper's decoder breaks with some PyAV versions
        audio = np.interp(np.arange(0, len(samples), RATE / 16000), np.arange(len(samples)), samples).astype(np.float32)
        segments, _ = self._stt.transcribe(audio, language=self.language, word_timestamps=True)
        heard = [(re.sub(r"[^\w]", "", w.word.lower()), w.start) for s in segments for w in s.words]
        mine = [re.sub(r"[^\w]", "", w.lower()) for w in words]
        times = [None] * len(words)
        for a, b, n in difflib.SequenceMatcher(None, mine, [h[0] for h in heard], autojunk=False).get_matching_blocks():
            for k in range(n):
                times[a + k] = heard[b + k][1]
        # fill unmatched words from their matched neighbours
        known = [(i, t) for i, t in enumerate(times) if t is not None]
        if not known:
            return guess
        xs = [-1] + [i for i, _ in known] + [len(words)]
        ys = [0.0] + [t for _, t in known] + [duration]
        filled = np.maximum.accumulate(np.interp(range(len(words)), xs, ys))
        return list(zip(words, map(float, filled)))


def sfx(name):
    rng = np.random.default_rng(3)

    def env(n, decay):
        return np.exp(-np.linspace(0, decay, n))

    def tone(freq, n):
        return np.sin(2 * np.pi * freq * np.arange(n) / RATE)

    if name == "move":
        n = int(RATE * 0.09)
        return 0.20 * (tone(240, n) + 0.5 * rng.standard_normal(n) * env(n, 30)) * env(n, 9)
    if name == "capture":
        n = int(RATE * 0.45)
        return (0.28 * tone(110, n) * env(n, 10) + 0.07 * np.diff(rng.standard_normal(n + 1)) * env(n, 4)).astype(np.float32)
    if name == "mate":
        n = int(RATE * 1.4)
        return 0.25 * (tone(62, n) + 0.6 * tone(93, n)) * env(n, 4)
    n = int(RATE * 0.55)
    noise = np.convolve(rng.standard_normal(n), np.ones(12) / 12, "same")
    return 0.16 * noise * np.sin(np.linspace(0, np.pi, n)) ** 2


def mix(out_path, duration, clips, sounds, music=None):
    """clips: (start, samples). Music, if given, is looped quietly under the voice."""
    track = np.zeros(int(RATE * duration) + 1, np.float32)

    def add(t, data, gain=1.0):
        i = int(t * RATE)
        n = min(len(data), len(track) - i)
        if n > 0:
            track[i:i + n] += gain * np.asarray(data[:n], np.float32)

    for t, samples in clips:
        add(t, samples)
    for t, name in sounds:
        add(t, sfx(name))
    if music:
        bed = decode(music)
        bed = np.tile(bed, int(np.ceil(len(track) / len(bed))))[:len(track)]
        rms = float(np.sqrt(np.mean(bed ** 2))) or 1.0
        fade = np.minimum(1, np.linspace(0, duration / 1.5, len(track))) * np.minimum(1, np.linspace(duration / 1.5, 0, len(track)))
        track += bed * (0.025 / rms) * fade
    write_wav(out_path, track / max(1.0, float(np.abs(track).max())))
