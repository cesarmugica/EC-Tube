"""EC-Tube 6.4.0 🎞 Crear IO-Short: un intro u outro corto (logo animado, texto y sonido) para tus videos.

La ventana dibuja cada cuadro (es la misma animación de la vista previa) y los manda aquí como JPG;
FFmpeg los une en un MP4 con el sonido elegido y lo guarda en la carpeta de videos editados.
"""
from __future__ import annotations

import re
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

MAX_FRAME = 8 * 1024 * 1024
FORMATS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}


class IOShorts:
    def __init__(self, tmp: Path, ffmpeg: str, flags: int, effect_path, out_folder, unique_name):
        self.tmp, self.ffmpeg, self.flags = tmp, ffmpeg, flags
        self.effect_path, self.out_folder, self.unique_name = effect_path, out_folder, unique_name
        self.lock = threading.Lock()
        self.jobs: dict[str, dict] = {}

    def _clean(self) -> None:
        old = [k for k, j in self.jobs.items() if time.time() - j["t"] > 3600]
        for k in old:
            shutil.rmtree(self.jobs.pop(k)["dir"], ignore_errors=True)

    def begin(self, data: dict) -> dict:
        fmt = data.get("format") if data.get("format") in FORMATS else "16:9"
        w, h = FORMATS[fmt]
        dur = data.get("dur")
        if isinstance(dur, bool) or not isinstance(dur, (int, float)) or not 1 <= dur <= 30:
            raise ValueError("La duración debe ser de 1 a 30 segundos.")
        fps = 30
        sound = None
        snd = data.get("sound") if isinstance(data.get("sound"), dict) else None
        if snd and snd.get("id"):
            path = self.effect_path(str(snd["id"]))
            if not path:
                raise ValueError("No encontré el sonido elegido. Elígelo otra vez.")
            vol = snd.get("volume", 1)
            at = snd.get("at", 0)
            sound = {"path": path, "volume": max(0.0, min(3.0, float(vol) if isinstance(vol, (int, float)) else 1.0)),
                     "at": max(0.0, min(float(dur), float(at) if isinstance(at, (int, float)) else 0.0))}
        title = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(data.get("title") or "")).strip()[:60]
        with self.lock:
            self._clean()
            jid = secrets.token_hex(8)
            folder = self.tmp / "ioshort" / jid
            folder.mkdir(parents=True, exist_ok=True)
            self.jobs[jid] = {"dir": folder, "w": w, "h": h, "fps": fps, "dur": float(dur), "n": round(float(dur) * fps),
                              "sound": sound, "title": title, "mode": "outro" if data.get("mode") == "outro" else "intro",
                              "got": set(), "t": time.time()}
        return {"id": jid, "width": w, "height": h, "fps": fps, "frames": round(float(dur) * fps)}

    def frame(self, jid: str, n: int, body: bytes) -> None:
        j = self.jobs.get(jid)
        if not j:
            raise ValueError("Esa creación ya no existe. Vuelve a presionar «Crear video».")
        if not 0 <= n < j["n"]:
            raise ValueError("Cuadro fuera de la animación.")
        if len(body) > MAX_FRAME or body[:3] != b"\xff\xd8\xff":
            raise ValueError("Un cuadro llegó mal.")
        (j["dir"] / f"f{n:05d}.jpg").write_bytes(body)
        j["got"].add(n)
        j["t"] = time.time()

    def cancel(self, jid: str) -> None:
        j = self.jobs.pop(jid, None)
        if j:
            shutil.rmtree(j["dir"], ignore_errors=True)

    def end(self, jid: str) -> Path:
        j = self.jobs.get(jid)
        if not j:
            raise ValueError("Esa creación ya no existe. Vuelve a presionar «Crear video».")
        if len(j["got"]) < j["n"]:
            raise ValueError(f"Faltan cuadros ({len(j['got'])} de {j['n']}). Vuelve a presionar «Crear video».")
        folder = self.out_folder()
        word = "Outro" if j["mode"] == "outro" else "Intro"
        out = self.unique_name(folder, f"IO-Short {word}{' - ' + j['title'] if j['title'] else ''}", ".mp4")
        tmp = out.with_name(out.stem + ".creando.mp4")
        dur = j["dur"]
        args = [self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-framerate", str(j["fps"]), "-i", str(j["dir"] / "f%05d.jpg")]
        snd = j["sound"]
        if snd:
            args += ["-i", str(snd["path"])]
            ms = round(snd["at"] * 1000)
            fade = max(0.0, dur - 0.4)
            af = (f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={ms}|{ms},volume={snd['volume']:.2f},"
                  f"apad,atrim=0:{dur:.3f},afade=t=out:st={fade:.3f}:d=0.4[a]")
        else:  # sin sonido: una pista en silencio (así se une sin problemas con tus otros videos)
            args += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            af = "[1:a]anull[a]"
        args += ["-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                 "-pix_fmt", "yuv420p", "-r", str(j["fps"]), "-c:a", "aac", "-b:a", "192k", "-t", f"{dur:.3f}", "-movflags", "+faststart", str(tmp)]
        try:
            res = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=self.flags, timeout=600)
            if res.returncode != 0 or not tmp.exists():
                raise RuntimeError("No se pudo crear el video: " + (res.stderr or "")[-300:])
            tmp.replace(out)
        finally:
            tmp.unlink(missing_ok=True)
            self.cancel(jid)
        return out
