"""EC-Tube 6.3.0 👻 Efectos de ambiente (los mismos de EC-Tok): interferencia, estática, distorsión, oscuridad, luz que falla,
apagón de TV, latido y cámara nocturna, encima del video en el tramo que elijas.

La vista previa del editor los dibuja con WebGL (web/fx.js). Para el video final se dibujan aquí con numpy, cuadro por cuadro
(con transparencia, a media resolución y FFmpeg los agranda), y su sonido se sintetiza igual que en la ventana.
Además, en el video final algunos cambian la imagen de verdad (la cámara nocturna la pone en blanco y negro, la distorsión
corre los colores…), porque aquí sí tenemos el video (en un live no se puede).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import wave
from pathlib import Path

import numpy as np

FPS = 30
SR = 48000
# id: (segundos por omisión, intensidad por omisión). Lo mismo que LIST en web/fx.js y FX_DEFAULTS de EC-Tok.
FX = {"interferencia": (1.4, 70), "estatica": (0.9, 75), "distorsion": (1.2, 70), "oscuridad": (1.4, 80),
      "parpadeo": (2.2, 80), "apagon": (1.8, 100), "latido": (2.4, 70), "nocturna": (8.0, 70)}
F32 = np.float32


# ---------- los mismos números al azar que web/fx.js (el foco que falla parpadea igual en la vista previa y en el video) ----------
def rng(seed: float):
    s = ((int(math.floor(seed * 1e6)) & 0xFFFFFFFF) ^ 0x9E3779B9) & 0xFFFFFFFF

    def imul(a: int, b: int) -> int:
        return (a * b) & 0xFFFFFFFF

    def nxt() -> float:
        nonlocal s
        s = (s + 0x6D2B79F5) & 0xFFFFFFFF
        t = s
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    return nxt


def flicker_pattern(seed: float, dur: float) -> list[tuple[float, float, int]]:
    r, out, t, dark = rng(seed), [], 0.0, True
    while t < dur - 0.22:
        ln = 0.07 + r() * (0.30 if t < dur * 0.5 else 0.18) if dark else 0.03 + r() * 0.10
        out.append((t, min(t + ln, dur - 0.22), 1 if dark else 0))
        t += ln
        dark = not dark
    out.append((t, dur, 0))
    return out


def _ss(a: float, b: float, x):
    t = np.clip((np.asarray(x, dtype=F32) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _sss(a: float, b: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def dark_at(fid: str, t: float, dur: float, pattern) -> tuple[float, float]:
    if fid == "oscuridad":
        on = _sss(0, 0.08, t) * (1 - _sss(dur - 0.32, dur, t))
        m = dur * 0.55
        dip = 0.42 if m < t < m + 0.06 else 0.2 if m + 0.11 < t < m + 0.15 else 0.0
        return on * (1 - dip), 0.0
    if fid == "parpadeo":
        seg = next((s for s in pattern if s[0] <= t < s[1]), (0, 0, 0))
        f = 1.0 if not seg[2] and t - seg[0] < 0.035 else 0.0
        return seg[2] * (1 - _sss(dur - 0.2, dur, t)), f
    return 0.0, 0.0


# ---------- ruido ----------
def _fract(x):
    return x - np.floor(x)


def h11(p):
    p = _fract(np.asarray(p, dtype=np.float64) * 0.1031)
    p = p * (p + 33.33)
    p = p * (p + p)
    return _fract(p).astype(F32)


def h21(x, y):
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    a, b, c = _fract(x * 0.1031), _fract(y * 0.1031), _fract(x * 0.1031)
    d = a * (b + 33.33) + b * (c + 33.33) + c * (a + 33.33)
    a, b, c = a + d, b + d, c + d
    return _fract((a + b) * c).astype(F32)


def vn(x, y):
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = h21(xi, yi), h21(xi + 1, yi)
    c, d = h21(xi, yi + 1), h21(xi + 1, yi + 1)
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy


def fbm(x, y):
    s, a = 0.0, 0.5
    for _ in range(5):
        s = s + a * vn(x, y)
        x, y = x * 2.03 + 17.1, y * 2.03 + 17.1
        a *= 0.5
    return s


def _up(small, w: int, h: int):
    """Agrandar un campo suave (se calcula chiquito: es lo que más tarda)."""
    from PIL import Image

    return np.asarray(Image.fromarray(small.astype(F32), mode="F").resize((w, h), Image.BILINEAR), dtype=F32)


def _over(rgb, a, c, ca):
    ca = np.clip(np.asarray(ca, dtype=F32), 0, 1)
    if ca.ndim == 2:
        ca = ca[..., None]
    oa = ca + a * (1 - ca)
    c = np.asarray(c, dtype=F32)
    rgb = (c * ca + rgb * a * (1 - ca)) / np.maximum(oa, 1e-5)
    return rgb, oa


class Frames:
    """Dibuja un efecto: frame(t) → RGBA uint8 (H, W, 4), sin premultiplicar."""

    def __init__(self, fid: str, dur: float, power: float, seed: float, width: int, height: int):
        self.id, self.dur, self.W, self.S = fid, max(0.3, dur), max(0.0, min(1.0, power / 100)), seed
        self.w, self.h = width, height
        self.pattern = flicker_pattern(seed, self.dur) if fid == "parpadeo" else []
        x = (np.arange(width, dtype=F32) + 0.5)
        y = (np.arange(height, dtype=F32) + 0.5)
        self.px, self.py = x[None, :], y[:, None]  # py: desde abajo, como gl_FragCoord
        self.yt = 1 - self.py / height            # y desde arriba
        asp = width / height
        cx = (self.px / width - 0.5) * asp
        cy = self.py / height - 0.5
        self.vig = (np.sqrt(cx * cx + cy * cy) / math.hypot(0.5 * asp, 0.5)).astype(F32)
        self.u = max(1.0, height / 1080)
        self.asp = asp
        self.rs = np.random.default_rng(int(seed * 1e6) + 7)
        if fid in ("oscuridad", "latido"):  # el humo y las venas: un campo suave, chiquito y agrandado
            sw, sh = max(8, width // 8), max(8, height // 8)
            gx = ((np.arange(sw, dtype=F32) + 0.5) / sw)[None, :] * asp
            gy = ((np.arange(sh, dtype=F32) + 0.5) / sh)[:, None]
            self.grid = (gx, 1 - gy)
            if fid == "latido":
                v = fbm(gx * 3.8 + seed * 5, (1 - gy) * 3.8 + seed * 5)
                self.veins = _up(v, width, height)

    def env(self, P: float, a: float, r: float) -> float:
        return _sss(0, a, P) * (1 - _sss(1 - r, 1, P))

    def rand(self, fr: float, scale: float = 1.0):
        g = np.random.default_rng((int(self.S * 1e6) * 7919 + int(fr) * 104729) & 0xFFFFFFFF)
        if scale <= 1.0:
            return g.random((self.h, self.w), dtype=F32)
        sh, sw = max(1, int(self.h / scale)), max(1, int(self.w / scale))
        small = g.random((sh, sw), dtype=F32)
        iy = np.minimum((np.arange(self.h) / scale).astype(int), sh - 1)
        ix = np.minimum((np.arange(self.w) / scale).astype(int), sw - 1)
        return small[iy][:, ix]

    def frame(self, t: float):
        P, W, S, h, w = min(1.0, t / self.dur), self.W, self.S, self.h, self.w
        px, py, yt, vig, u = self.px, self.py, self.yt, self.vig, self.u
        rgb = np.zeros((h, w, 3), F32)
        a = np.zeros((h, w, 1), F32)
        fid = self.id
        if fid == "interferencia":
            e, fr = self.env(P, 0.05, 0.22), math.floor(t * 30)
            jolt = float(h11(fr * 1.7 + S) > 0.7)
            lh = max(2.0, h / 400)
            row = np.floor(py / lh)  # (h,1)
            bf = vn(yt * 5 + S * 9, np.full_like(yt, fr * 0.21)) * 0.65 + vn(yt * 21, np.full_like(yt, fr * 0.57 + S)) * 0.35
            th = 0.74 - 0.17 * W - 0.1 * jolt
            band = _ss(th, th + 0.05, bf)
            sw_ = 3 + 14 * h21(row, fr)
            n = self.rand(fr) * 0.35 + h21(np.floor(px / sw_), row + fr * 7) * 0.65
            tn = h21(row * 0.37, fr)
            bc = np.repeat(n[..., None], 3, axis=2)
            cy_ = (tn >= 0.72)[..., None] & (tn < 0.88)[..., None]
            mg = (tn >= 0.88)[..., None]
            bc = np.where(cy_, bc * np.array([0.25, 1, 1], F32), bc)
            bc = np.where(mg, bc * np.array([1, 0.2, 0.75], F32), bc)
            rb = np.exp(-(((_fract(yt - t * 0.85 + S) - 0.5) * 6) ** 2)).astype(F32)
            snow = self.rand(fr + 0.5)
            scan = 0.5 + 0.5 * np.sin(py * math.pi / lh)
            rgb, a = np.repeat(snow[..., None], 3, axis=2), ((0.08 + 0.12 * W) * snow)[..., None]
            rgb, a = _over(rgb, a, (0, 0, 0), np.broadcast_to(scan * 0.08 * W, (h, w)))
            rgb, a = _over(rgb, a, (0, 0, 0), np.broadcast_to(rb * (0.22 + 0.25 * W), (h, w)))
            rgb, a = _over(rgb, a, bc, np.broadcast_to(band, (h, w)) * (0.5 + 0.4 * n) * (0.5 + 0.45 * W))
            ln = (h21(row, fr + 3) > 0.993 - 0.012 * W - 0.02 * jolt).astype(F32)
            lc = np.where((h21(row, fr + 9) > 0.5)[..., None], np.array([1, 0.3, 0.7], F32), np.array([0.35, 1, 0.95], F32))
            rgb, a = _over(rgb, a, np.broadcast_to(lc, (h, 1, 3)), np.broadcast_to(ln * 0.9, (h, w)))
            a = a * e
        elif fid == "estatica":
            e, fr = self.env(P, 0.04, 0.28), math.floor(t * 40)
            g = self.rand(fr, 1.5 * u * (h / 1080 if h < 1080 else 1)) ** 1.3
            rbn = 0.72 + 0.28 * np.sin((yt * 2.3 - t * 2.2) * 6.283)
            col = (g * rbn * (0.84 + 0.16 * np.sin(py * 2.1)))[..., None] * np.array([0.94, 1, 1.06], F32)
            rgb, a = col, np.full((h, w, 1), 0.62 + 0.36 * W, F32)
            rgb, a = _over(rgb, a, (0, 0, 0), _ss(0.45, 1.1, vig) * 0.55)
            rgb, a = _over(rgb, a, (1, 1, 1), np.full((h, w), (1 - _sss(0, 0.06, P)) * 0.35, F32))
            a = a * e
        elif fid == "distorsion":
            e, fr = self.env(P, 0.03, 0.15), math.floor(t * 24)
            burst = max(float(vn(np.array(t * 7.0), np.array(S * 31.0)) >= 0.36), 1 - float(P >= 0.14))
            bs = math.floor(10 + 32 * float(h11(fr + S))) * u
            rowb = np.floor(py / bs)
            bw = bs * np.floor(1 + 6 * h21(rowb, fr))
            bx = np.floor(px / bw)
            r = h21(bx + fr * 3.17 + S, rowb + fr * 3.17 + S)
            on = (r >= 1 - (0.05 + 0.24 * W) * burst).astype(F32)
            pk = h21(bx + 0.71, rowb + 0.71)
            k2, k3, k5 = h21(bx + 2, rowb + 2), h21(bx + 3, rowb + 3), h21(bx + 5, rowb + 5)
            pc = np.where((pk < 0.34)[..., None], np.stack([0 * k2, 0.95 * (0.45 + 0.55 * k2), 0.4 * (0.45 + 0.55 * k2)], -1),
                 np.where((pk < 0.6)[..., None], np.stack([0.45 + 0.55 * k3, 0 * k3, 0.85 * (0.45 + 0.55 * k3)], -1),
                 np.where((pk < 0.82)[..., None], np.stack([k5, k5, k5], -1), np.broadcast_to(np.array([0.12, 0.2, 1], F32), pk.shape + (3,)))))
            st = np.floor(5 * h21(bx + 9, rowb + 9)) * u + 2 * u
            pc = pc * ((0.7 + 0.3 * (_fract(py / st) >= 0.5)) * (0.8 + 0.2 * self.rand(fr)))[..., None]
            rgb, a = pc.astype(F32), (on * (0.7 + 0.2 * h21(bx + 11, rowb + 11)))[..., None]
            sr = np.floor(yt * h / (bs * 0.45))
            sm = (h21(sr, fr + 1) >= 0.968 - 0.05 * W * burst).astype(F32)
            sx0, sk = h21(sr, fr + 2), h21(sr, fr + 4)
            base = np.where((sk < 0.5)[..., None], np.array([0, 1, 0.55], F32), np.array([1, 0.1, 0.75], F32))
            sc = base * 0.75 + 0.9 * 0.25 * h21(np.floor(px / (3 * u)), sr)[..., None]
            ux = px / w
            ramp = _ss(0, 0.02, ux - sx0 + 0.02) * (1 - _ss(0, 0.6, ux - sx0) * 0.8)
            rgb, a = _over(rgb, a, sc, np.broadcast_to(sm * 0.75 * ramp, (h, w)))
            rgb, a = _over(rgb, a, np.repeat(self.rand(fr + 0.3)[..., None], 3, axis=2), np.full((h, w), 0.07 * W * burst, F32))
            a = a * e
        elif fid in ("oscuridad", "parpadeo"):
            K, Fl = dark_at(fid, t, self.dur, self.pattern)
            fr = math.floor(t * 30)
            grain = (self.rand(fr) - 0.5) * (0.035 if fid == "oscuridad" else 0.03)
            if fid == "oscuridad":
                gx, gy = self.grid
                sm = _up(fbm(gx * 2.6 + t * 0.09 + S * 7, gy * 2.6 - t * 0.13 + S * 7), w, h)
                ed = _ss(0.2, 0.95, vig)
                al = K * (0.8 + 0.16 * W) + ed * 0.17 * K + (sm - 0.5) * 0.14 * K
                rgb = np.array([0.004, 0.006, 0.012], F32) + grain[..., None]
                a = np.clip(al, 0, 0.985)[..., None]
            else:
                ed = _ss(0.2, 0.95, vig)
                rgb = np.array([0.012, 0.009, 0.006], F32) + grain[..., None]
                a = np.broadcast_to(np.clip(K * (0.86 + 0.1 * W) + ed * 0.1 * K, 0, 0.98), (h, w))[..., None].astype(F32)
                rgb, a = _over(np.broadcast_to(rgb, (h, w, 3)), a, (1, 0.92, 0.72), np.full((h, w), Fl * 0.2, F32))
        elif fid == "apagon":
            dy = np.abs(yt - 0.5)
            dx = np.abs(px / w - 0.5)
            dd = np.sqrt(((px / w - 0.5) * self.asp) ** 2 + (yt - 0.5) ** 2)
            black = np.zeros((h, w, 3), F32)
            if P < 0.1:
                k = P / 0.1
                hh = 0.5 + (0.003 - 0.5) * k ** 0.65
                ins = np.broadcast_to(1 - _ss(hh - 0.004, hh + 0.002, dy), (h, w))
                rgb, a = black, (1 - ins)[..., None].astype(F32)
                rgb, a = _over(rgb, a, (1, 1, 1), ins * k * 0.9)
                rgb, a = _over(rgb, a, (0.85, 0.95, 1), np.broadcast_to(np.exp(-dy / (hh + 0.004) * 2.5) * k * 0.35, (h, w)))
            elif P < 0.17:
                k = (P - 0.1) / 0.07
                ww = 0.5 * (1 - k ** 0.8)
                ln = (1 - _ss(0.001, 0.005, dy)) * (1 - _ss(ww - 0.01, ww, dx))
                rgb, a = black, np.ones((h, w, 1), F32)
                rgb, a = _over(rgb, a, (1, 1, 1), np.maximum(ln, np.exp(-dd * 55) * k))
            elif P < 0.8:
                k = (P - 0.17) / 0.63
                rgb, a = black, np.ones((h, w, 1), F32)
                rgb, a = _over(rgb, a, (0.8, 0.9, 1), np.exp(-dd * 90) * (1 - k) * 0.85)
                rgb, a = _over(rgb, a, np.repeat(self.rand(math.floor(t * 30))[..., None], 3, axis=2), np.full((h, w), 0.025, F32))
            else:
                k = (P - 0.8) / 0.2
                if k < 0.22:
                    hh = 0.002 + (0.5 - 0.002) * (k / 0.22) ** 2
                    ins = np.broadcast_to(1 - _ss(hh - 0.01, hh, dy), (h, w))
                    rgb, a = black, (1 - ins)[..., None].astype(F32)
                    rgb, a = _over(rgb, a, (1, 1, 1), ins * 0.85)
                else:
                    q = (k - 0.22) / 0.78
                    n = self.rand(math.floor(t * 40))
                    rgb, a = np.repeat(n[..., None], 3, axis=2), np.full((h, w, 1), (1 - q) * 0.6, F32)
                    rgb, a = _over(rgb, a, (1, 1, 1), np.full((h, w), (1 - q) ** 3 * 0.45, F32))
        elif fid == "latido":
            e, cyc = self.env(P, 0.1, 0.25), t % 1.05
            pu = math.exp(-((cyc - 0.08) / 0.05) ** 2) + math.exp(-((cyc - 0.29) / 0.06) ** 2) * 0.75
            ed = _ss(0.3, 1.0, vig)
            rd = (1 - np.abs(self.veins * 2 - 1)) ** 9 * _ss(0.45, 1.05, vig)
            al = ed * (0.32 + 0.42 * pu) * (0.55 + 0.45 * W) + rd * (0.5 + 0.3 * pu) + pu * 0.08 * W
            rgb = np.array([0.42, 0, 0.03], F32) + (np.array([0.12, 0, 0.01], F32) - np.array([0.42, 0, 0.03], F32)) * rd[..., None]
            a = (np.clip(al, 0, 0.95) * e)[..., None].astype(F32)
        else:  # nocturna
            e, fr = self.env(P, 0.03, 0.06), math.floor(t * 24)
            gr = self.rand(fr)
            rgb = (np.array([0.12, 1, 0.32], F32) * (0.55 + 0.45 * gr)[..., None]).astype(F32)
            a = np.full((h, w, 1), 0.2 + 0.12 * W, F32)
            rgb, a = _over(rgb, a, (0, 0, 0), np.broadcast_to((_fract(py / (3 * u)) >= 0.5) * 0.1, (h, w)))
            rgb, a = _over(rgb, a, (0, 0.04, 0), _ss(0.35, 1.05, vig) * 0.8)
            ly = _fract(t * 0.21 + S)
            ln = np.broadcast_to(np.exp(-np.abs(yt - ly) * h / (5 * u)), (h, w))
            rgb, a = _over(rgb, a, np.array([0.7, 1, 0.75], F32) * gr[..., None], ln * 0.28)
            nb = (1 - _ss(0.0, 0.008, np.abs(yt - 0.9 - 0.03 * math.sin(t * 2.7)))) * self.rand(fr + 0.7)
            rgb, a = _over(rgb, a, (0.8, 1, 0.8), nb * 0.35)
            rgb, a = _over(rgb, a, (0.85, 1, 0.85), np.full((h, w), (1 - _sss(0, 0.025, P)) * 0.7, F32))
            a = a * e
        out = np.empty((h, w, 4), np.uint8)
        out[..., :3] = np.clip(np.broadcast_to(rgb, (h, w, 3)) * 255 + 0.5, 0, 255)
        out[..., 3:] = np.clip(np.broadcast_to(a, (h, w, 1)) * 255 + 0.5, 0, 255)
        return out


def _osd_font(size: int):
    from PIL import ImageFont

    windir = os.environ.get("WINDIR", r"C:\Windows")
    for name in (Path(windir) / "Fonts" / "consolab.ttf", Path(windir) / "Fonts" / "consola.ttf", Path(windir) / "Fonts" / "courbd.ttf",
                 Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf")):
        if name.is_file():
            return ImageFont.truetype(str(name), size)
    return ImageFont.load_default()


def _osd(frame, t: float, dur: float, seed: float, clock: str):
    """El letrero de la cámara nocturna: ● REC, CAM 0x, la fecha y la hora, IR ●."""
    from PIL import Image, ImageDraw, ImageFilter

    if t > dur - 0.12:
        return frame
    h, w = frame.shape[:2]
    size = max(12, round(h * 0.024))
    font = _osd_font(size)
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    mx, my = round(w * 0.04), round(h * 0.035)
    col = (234, 255, 234, 255)
    if math.floor(t * 1.6) % 2 == 0:
        r = size * 0.32
        d.ellipse((mx, my + size * 0.25, mx + 2 * r, my + size * 0.25 + 2 * r), fill=(255, 42, 42, 255))
    d.text((mx + size * 0.9, my), "REC", font=font, fill=col)
    cam = f"CAM 0{1 + int(seed * 8)}"
    d.text((w - mx - d.textlength(cam, font=font), my), cam, font=font, fill=col)
    d.text((mx, h - my - size * 1.3), clock, font=font, fill=col)
    ir = "IR ●"
    d.text((w - mx - d.textlength(ir, font=font), h - my - size * 1.3), ir, font=font, fill=col)
    glow = lay.filter(ImageFilter.GaussianBlur(max(1, size // 6)))
    base = Image.fromarray(frame, "RGBA")
    base.alpha_composite(glow)
    base.alpha_composite(lay)
    return np.asarray(base)


def has_vp9_alpha(ffmpeg: str, flags: int = 0) -> bool:
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20, creationflags=flags).stdout
        return "libvpx-vp9" in out
    except (OSError, subprocess.SubprocessError):
        return False


def render_video(item: dict, width: int, height: int, out: Path, ffmpeg: str, flags: int = 0) -> Path:
    """El efecto como video con transparencia (WebM VP9 con alfa, o QuickTime RLE si no hay VP9). width/height: ya reducidos."""
    fid = item["fx"]
    dur = max(0.3, float(item["dur"]))
    fr = Frames(fid, dur, float(item.get("power", 70)), float(item.get("seed", 0.37)), width, height)
    vp9 = out.suffix.lower() == ".webm"
    codec = (["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-deadline", "realtime", "-cpu-used", "8", "-crf", "30", "-b:v", "0",
              "-auto-alt-ref", "0", "-row-mt", "1"] if vp9 else ["-c:v", "qtrle"])
    proc = subprocess.Popen([ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{width}x{height}", "-r", str(FPS), "-i", "pipe:0", *codec, str(out)],
                            stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
    base = 3 * 3600 + int(float(item.get("seed", 0.37)) * 3000)  # la «hora» de la cámara: de madrugada
    try:
        for k in range(max(1, round(dur * FPS))):
            t = k / FPS
            frame = fr.frame(t)
            if fid == "nocturna":
                s = base + int(t)
                import datetime
                clock = datetime.date.today().strftime("%d-%m-%Y") + f"  {s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"
                frame = _osd(frame, t, dur, float(item.get("seed", 0.37)), clock)
            proc.stdin.write(np.ascontiguousarray(frame).tobytes())  # type: ignore[union-attr]
        proc.stdin.close()  # type: ignore[union-attr]
        if proc.wait() != 0:
            raise RuntimeError("No se pudo preparar un efecto: " + proc.stderr.read().decode("utf-8", "replace")[-300:])  # type: ignore[union-attr]
    except BaseException:
        proc.kill()
        out.unlink(missing_ok=True)
        raise
    return out


def render_size(width: int, height: int) -> tuple[int, int]:
    """Los efectos se dibujan a media resolución (hasta 540 de alto) y FFmpeg los agranda: casi no se nota y tarda 4 veces menos."""
    s = min(1.0, 540 / max(1, height))
    return max(2, round(width * s) // 2 * 2), max(2, round(height * s) // 2 * 2)


def cache_key(item: dict, width: int, height: int, ext: str) -> str:
    data = json.dumps({k: item.get(k) for k in ("fx", "dur", "power", "seed")}, sort_keys=True)
    return hashlib.sha1(f"{data}|{width}x{height}|{ext}|fx1".encode()).hexdigest()[:20]


def video_filter(item: dict, at: float, width: int) -> str:
    """Lo que el efecto le hace a la imagen de verdad (en el video final), solo en su tramo."""
    fid, dur, pw = item["fx"], float(item["dur"]), max(0.0, min(1.0, float(item.get("power", 70)) / 100))
    en = f"enable='between(t,{at:.3f},{at + dur:.3f})'"
    if fid == "nocturna":
        return f"hue=s=0:{en},eq=contrast=1.25:brightness=0.03:{en}"
    if fid == "distorsion":
        s = max(2, round(width * 0.009 * (0.4 + 0.6 * pw)))
        return f"rgbashift=rh=-{s}:bh={s}:{en}"
    if fid == "interferencia":
        s = max(1, round(width * 0.004 * (0.4 + 0.6 * pw)))
        return f"rgbashift=rh={s}:bv={s}:{en}"
    if fid == "oscuridad":
        return f"eq=saturation=0.35:{en}"
    return ""


# ---------- sonido ----------
def _filt(x, kind: str, f0: float, q: float = 0.707):
    """Filtro de 2º orden (como BiquadFilter de WebAudio), en frecuencia: sin fase, pero suena igual."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    r = np.maximum(f, 1e-6) / f0
    den = np.sqrt((1 - r * r) ** 2 + (r / q) ** 2)
    if kind == "lowpass":
        H = 1 / den
    elif kind == "highpass":
        H = r * r / den
    else:  # bandpass (pico = 1)
        H = (r / q) / den
    return np.fft.irfft(X * H, len(x))


def _osc(kind: str, freq, n: int):
    f = np.broadcast_to(np.asarray(freq, dtype=np.float64), (n,))
    ph = np.cumsum(f / SR)
    if kind == "sine":
        return np.sin(2 * np.pi * ph)
    if kind == "square":
        return np.sign(np.sin(2 * np.pi * ph))
    return 2 * (ph - np.floor(ph)) - 1  # sawtooth


def _steps(n: int, points: list[tuple[float, float]]):
    """Ganancia que cambia de golpe en cada (segundo, valor) (como setValueAtTime)."""
    g = np.zeros(n)
    for (t, v), nxt in zip(points, points[1:] + [(n / SR, 0)]):
        g[int(t * SR):int(nxt[0] * SR)] = v
    return g


def _fade(n: int, at: float, ln: float, peak: float, a: float = 0.02, rel: float = 0.12):
    t = np.arange(n) / SR - at
    up = np.clip(t / max(a, 1e-4), 0, 1)
    down = np.clip((ln - t) / max(rel, 1e-4), 0, 1)
    return peak * np.minimum(up, down) * ((t >= 0) & (t <= ln))


def _thump(n: int, at: float, f0: float, f1: float, ln: float, v: float):
    out = np.zeros(n)
    i0, m = int(at * SR), int((ln + 0.05) * SR)
    if i0 >= n:
        return out
    m = min(m, n - i0)
    tt = np.arange(m) / SR
    freq = f0 * (f1 / f0) ** np.clip(tt / ln, 0, 1)
    env = np.where(tt < 0.008, tt / 0.008 * v, v * (0.001 / v) ** np.clip((tt - 0.008) / max(ln - 0.008, 1e-3), 0, 1))
    out[i0:i0 + m] = _osc("sine", freq, m) * env
    return out


def render_sound(item: dict, out: Path) -> Path:
    """El sonido del efecto, el mismo que suena en la vista previa (web/fx.js → Sound.play), como WAV."""
    fid, d = item["fx"], max(0.3, float(item["dur"]))
    seed = float(item.get("seed", 0.37))
    n = int((d + 0.3) * SR)
    r = rng(seed + 0.123)
    g = np.random.default_rng(int(seed * 1e6) + 11)
    noise = g.uniform(-1, 1, n)
    y = np.zeros(n)
    if fid == "interferencia":
        pts, t = [], 0.0
        while t < d:
            pts.append((t, 0.05 if r() < 0.35 else 0.18 + r() * 0.35))
            t += 0.033
        y += _filt(noise, "bandpass", 1700, 0.6) * _steps(n, pts + [(d, 0)])
        y += _filt(_osc("saw", 60, n), "lowpass", 900) * _fade(n, 0, d, 0.12)
    elif fid == "estatica":
        y += _filt(noise, "highpass", 450) * _fade(n, 0, d, 0.42, 0.01, 0.2)
    elif fid == "distorsion":
        freq, gs, gn, t = np.zeros(n), [], [], 0.0
        while t < d:
            ln, on = 0.03 + r() * 0.08, r() < 0.7
            i0, i1 = int(t * SR), int(min(d, t + ln) * SR)
            freq[i0:i1] = 150 + r() * 1800
            gs.append((t, 0.07 if on else 0))
            gn.append((t, 0.22 if on and r() < 0.5 else 0))
            t += ln
        freq[freq == 0] = 400
        y += _osc("square", freq, n) * _steps(n, gs + [(d, 0)])
        y += _filt(noise, "bandpass", 3000, 1.2) * _steps(n, gn + [(d, 0)])
    elif fid == "oscuridad":
        y += _thump(n, 0, 75, 28, 0.9, 0.6)
        y += (_osc("sine", 38, n) + _osc("sine", 41.5, n)) * _fade(n, 0, d, 0.22, 0.05, 0.3)
        y += _filt(noise, "lowpass", 450, 0.9) * _fade(n, 0, d, 0.3, d * 0.6, 0.3)
    elif fid == "parpadeo":
        buzz = _filt(_osc("saw", 100, n) + _osc("saw", 120.5, n), "bandpass", 420, 2)
        pat = flicker_pattern(seed, d)
        gain = _steps(n, [(a, 0.02 if dark else 0.3) for a, _b, dark in pat])
        gain *= np.clip((d - np.arange(n) / SR) / max(d - pat[-1][0], 0.05), 0, 1)
        y += buzz * gain
        clicks = np.zeros(n)
        for a, _b, _dark in pat:
            i = int(a * SR)
            clicks[i:i + int(0.012 * SR)] = 0.5
        y += _filt(noise, "highpass", 2500) * clicks
    elif fid == "apagon":
        m = int(d * 0.17 * SR)
        down = np.zeros(n)
        tt = np.arange(m) / SR
        down[:m] = _osc("sine", 1400 * (60 / 1400) ** (tt / max(d * 0.17, 1e-3)), m)
        y += down * _fade(n, 0, d * 0.17, 0.25, 0.005, 0.03)
        y += _thump(n, d * 0.17, 90, 35, 0.35, 0.6)
        y += _filt(noise, "highpass", 600) * _fade(n, d * 0.8, d * 0.2, 0.38, 0.01, d * 0.15)
        y += _osc("sine", 9000, n) * _fade(n, d * 0.8, d * 0.2, 0.03, 0.01, 0.1)
    elif fid == "latido":
        t = 0.0
        while t < d - 0.2:
            y += _thump(n, t + 0.06, 95, 42, 0.16, 0.95) + _thump(n, t + 0.27, 85, 40, 0.18, 0.7)
            t += 1.05
    else:  # nocturna
        y += _filt(noise, "lowpass", 2800) * _fade(n, 0, d, 0.06, 0.05, 0.1)
        ck = np.zeros(n)
        ck[:int(0.03 * SR)] = np.linspace(0.5, 0, int(0.03 * SR))
        y += _filt(noise, "highpass", 2000) * ck
    y = np.clip(y * 0.9, -1, 1)
    pcm = (y * 32767).astype("<i2")
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())
    return out


def sound_key(item: dict) -> str:
    data = json.dumps({k: item.get(k) for k in ("fx", "dur", "seed")}, sort_keys=True)
    return hashlib.sha1(f"{data}|snd1".encode()).hexdigest()[:20]


__all__ = ["FX", "Frames", "render_video", "render_sound", "render_size", "cache_key", "sound_key", "video_filter", "has_vp9_alpha", "flicker_pattern"]
