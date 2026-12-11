"""EC-Tube: grabar voz (narración) y efectos de voz.

La página graba con el micrófono y manda la toma; aquí se guarda, se le pone el
efecto con FFmpeg (tono, graves, agudos, eco, radio, volumen parejo) y se guarda
en «⭐ Mis sonidos» (MP3) más una copia WAV en la carpeta de editados de música.
Los ajustes de efecto que cada quien guarda con nombre van en efectos-de-voz.json.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import threading
import time
import uuid
from pathlib import Path

SR = 48000
MAX_UPLOAD = 300 * 1024 * 1024   # una toma de hasta ~10 min, aunque llegue sin comprimir
MAX_SECONDS = 600
MAX_PRESETS = 100
LIMITS = {"pitch": (-12.0, 12.0), "bass": (-12.0, 12.0), "treble": (-12.0, 12.0), "echo": (0.0, 100.0)}
DEFAULT_FX = {"pitch": 0.0, "bass": 0.0, "treble": 0.0, "echo": 0.0, "radio": False, "even": False}

# Ajustes de fábrica: generales, sirven para cualquier video.
BUILTIN = [
    {"id": "none", "name": {"es": "Sin efecto", "en": "No effect"}, "fx": {}},
    {"id": "higher", "name": {"es": "Más aguda", "en": "Higher"}, "fx": {"pitch": 4}},
    {"id": "cartoon", "name": {"es": "Muy aguda (caricatura)", "en": "Very high (cartoon)"}, "fx": {"pitch": 8, "treble": 2}},
    {"id": "lower", "name": {"es": "Más grave", "en": "Deeper"}, "fx": {"pitch": -4, "bass": 3}},
    {"id": "giant", "name": {"es": "Muy grave (gigante)", "en": "Very deep (giant)"}, "fx": {"pitch": -8, "bass": 4}},
    {"id": "radio", "name": {"es": "Radio / teléfono", "en": "Radio / phone"}, "fx": {"radio": True}},
    {"id": "hall", "name": {"es": "Eco (lugar grande)", "en": "Echo (big room)"}, "fx": {"echo": 45}},
    {"id": "narrator", "name": {"es": "Narrador (volumen parejo)", "en": "Narrator (even volume)"}, "fx": {"bass": 2, "even": True}},
]


def clean_fx(raw: object) -> dict:
    """Ajustes válidos (lo que no venga o venga mal se queda en su valor normal)."""
    fx = dict(DEFAULT_FX)
    if isinstance(raw, dict):
        for key, (lo, hi) in LIMITS.items():
            with contextlib.suppress(TypeError, ValueError):
                value = float(raw.get(key, fx[key]))
                if value == value:  # no NaN
                    fx[key] = round(min(hi, max(lo, value)), 2)
        fx["radio"] = bool(raw.get("radio"))
        fx["even"] = bool(raw.get("even"))
    return fx


def audio_filter(raw: object) -> str:
    """Cadena de filtros de FFmpeg para el efecto. El tono cambia sin cambiar la velocidad."""
    fx = clean_fx(raw)
    chain = [f"aresample={SR}"]
    if abs(fx["pitch"]) >= 0.05:
        ratio = 2 ** (fx["pitch"] / 12)
        chain += [f"asetrate={SR * ratio:.3f}", f"aresample={SR}", f"atempo={1 / ratio:.6f}"]
    if fx["bass"]:
        chain.append(f"bass=g={fx['bass']}:f=120")
    if fx["treble"]:
        chain.append(f"treble=g={fx['treble']}:f=4000")
    if fx["radio"]:
        chain += ["highpass=f=320", "lowpass=f=3300", "acompressor=threshold=0.12:ratio=6:attack=5:release=80"]
    if fx["echo"] > 0:
        e = fx["echo"] / 100
        chain.append(f"aecho=0.85:0.8:70|140|230:{0.45 * e:.3f}|{0.3 * e:.3f}|{0.18 * e:.3f}")
    if fx["even"]:
        chain.append("dynaudnorm=f=150:g=15:p=0.9")
    chain.append("alimiter=limit=0.95")
    return ",".join(chain)


def safe_name(text: str, fallback: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(text or "")).strip(" .")[:80]
    return name or fallback


class Voice:
    """Tomas temporales, vistas previas y ajustes guardados."""

    def __init__(self, home: Path, ffmpeg: str | None, run, probe) -> None:
        self.tmp = home / "voz-tmp"
        self.presets_path = home / "efectos-de-voz.json"
        self.ffmpeg = ffmpeg
        self.run = run        # subprocess.run sin ventana (lo pasa el servidor)
        self.probe = probe
        self.lock = threading.Lock()

    # ---------- tomas ----------
    def clean(self, hours: float = 24) -> None:
        if not self.tmp.is_dir():
            return
        limit = time.time() - hours * 3600
        for item in self.tmp.iterdir():
            with contextlib.suppress(OSError):
                if item.stat().st_mtime < limit:
                    item.unlink()

    def take_path(self, take: str) -> Path | None:
        if not re.fullmatch(r"[0-9a-f]{12}", str(take or "")):
            return None
        path = self.tmp / f"{take}.wav"
        return path if path.is_file() else None

    def file_path(self, name: str) -> Path | None:
        """Archivos que la página puede escuchar: la toma y sus vistas previas."""
        if not re.fullmatch(r"[0-9a-f]{12}(-[0-9a-f]{10})?\.(wav|mp3)", str(name or "")):
            return None
        path = self.tmp / name
        return path if path.is_file() else None

    def _to_wav(self, src: Path, dst: Path) -> None:
        result = self.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", str(src), "-vn",
                           "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)])
        if result.returncode != 0 or not dst.is_file():
            with contextlib.suppress(OSError):
                dst.unlink()
            raise RuntimeError("No se pudo leer el audio.")

    def _take_info(self, take: str, path: Path) -> dict:
        seconds = round(self.probe(path)["duration"], 2)
        return {"take": take, "seconds": seconds, "url": f"/voz/{path.name}"}

    def new_take(self, data: bytes) -> dict:
        """La grabación del micrófono (WebM/Opus u otro formato) se pasa a WAV."""
        if not self.ffmpeg:
            raise RuntimeError("No se encontró FFmpeg.")
        if not data:
            raise RuntimeError("La grabación llegó vacía.")
        self.tmp.mkdir(parents=True, exist_ok=True)
        take = uuid.uuid4().hex[:12]
        raw = self.tmp / f"{take}.upload"
        raw.write_bytes(data)
        try:
            self._to_wav(raw, self.tmp / f"{take}.wav")
        finally:
            with contextlib.suppress(OSError):
                raw.unlink()
        info = self._take_info(take, self.tmp / f"{take}.wav")
        if info["seconds"] > MAX_SECONDS:
            (self.tmp / f"{take}.wav").unlink()
            raise RuntimeError("La grabación dura más de 10 minutos.")
        return info

    def take_from_file(self, src: Path) -> dict:
        """Usar un audio de la PC (por ejemplo, grabado en otro programa) como toma."""
        if not self.ffmpeg:
            raise RuntimeError("No se encontró FFmpeg.")
        info = self.probe(src)
        if not info["audio"]:
            raise RuntimeError("Ese archivo no tiene audio.")
        if info["duration"] > MAX_SECONDS:
            raise RuntimeError("La grabación dura más de 10 minutos.")
        self.tmp.mkdir(parents=True, exist_ok=True)
        take = uuid.uuid4().hex[:12]
        self._to_wav(src, self.tmp / f"{take}.wav")
        return self._take_info(take, self.tmp / f"{take}.wav") | {"name": src.stem}

    def render(self, take: str, fx: object, dst: Path, codec: str = "mp3") -> None:
        src = self.take_path(take)
        if not src:
            raise RuntimeError("La grabación ya no está. Graba otra vez.")
        args = ["-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k"] if codec == "mp3" else ["-ac", "1", "-c:a", "pcm_s16le"]
        result = self.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", str(src),
                           "-af", audio_filter(fx), "-ar", str(SR), *args, str(dst)])
        if result.returncode != 0 or not dst.is_file():
            with contextlib.suppress(OSError):
                dst.unlink()
            raise RuntimeError("No se pudo poner el efecto de voz.")

    def preview(self, take: str, fx: object) -> dict:
        key = hashlib.sha1(json.dumps(clean_fx(fx), sort_keys=True).encode()).hexdigest()[:10]
        dst = self.tmp / f"{take}-{key}.mp3"
        if not dst.is_file():
            self.render(take, fx, dst)
        return {"url": f"/voz/{dst.name}", "seconds": round(self.probe(dst)["duration"], 2)}

    # ---------- ajustes guardados por cada quien ----------
    def presets(self) -> list[dict]:
        with contextlib.suppress(OSError, ValueError):
            data = json.loads(self.presets_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [{"name": str(x["name"]), "fx": clean_fx(x.get("fx"))} for x in data
                        if isinstance(x, dict) and str(x.get("name", "")).strip()]
        return []

    def public(self) -> dict:
        return {"builtin": [{"id": x["id"], "name": x["name"], "fx": clean_fx(x["fx"])} for x in BUILTIN],
                "mine": self.presets()}

    def save_preset(self, name: str, fx: object) -> dict:
        name = str(name or "").strip()[:40]
        if not name:
            raise ValueError("Ponle un nombre al ajuste.")
        with self.lock:
            items = [x for x in self.presets() if x["name"].casefold() != name.casefold()]
            if len(items) >= MAX_PRESETS:
                raise ValueError("Tienes demasiados ajustes guardados (máximo 100).")
            items.append({"name": name, "fx": clean_fx(fx)})
            items.sort(key=lambda x: x["name"].casefold())
            self.presets_path.parent.mkdir(parents=True, exist_ok=True)
            self.presets_path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        return self.public()

    def remove_preset(self, name: str) -> dict:
        with self.lock:
            items = [x for x in self.presets() if x["name"] != str(name or "")]
            self.presets_path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        return self.public()
