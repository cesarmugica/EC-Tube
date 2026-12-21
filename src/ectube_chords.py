"""EC-Tube 6.9.0 🎸 Band-X → 🎼 Acordes: la armonía de la canción (como Moises), a partir de las pistas separadas.

Cómo: se juntan las pistas que llevan armonía (guitarra, piano, otros, lo demás; la voz y la batería estorban),
se mide en cada momento cuánto suena cada una de las 12 notas (en cualquier octava), y se compara con la forma de
cada acorde (mayor, menor y, si se pide, séptima, menor séptima y séptima mayor). El bajo ayuda a saber la raíz.
Un camino «suave» (Viterbi) evita que brinque de acorde a cada instante. Los acordes raros (Cmaj7(9), C13…) salen
simplificados a lo más cercano (C, C7, Cmaj7). También se calcula la tonalidad (perfiles de Krumhansl).
Todo es numpy; corre en segundos en cualquier PC.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

SR = 11025
NFFT = 4096
HOP = 1024
VERSION = 4
QUALS = {  # intervalos sobre la raíz y su peso
    "": ((0, 1.0), (4, 0.85), (7, 0.8)),
    "m": ((0, 1.0), (3, 0.85), (7, 0.8)),
    "7": ((0, 1.0), (4, 0.8), (7, 0.7), (10, 0.65)),
    "m7": ((0, 1.0), (3, 0.8), (7, 0.7), (10, 0.65)),
    "maj7": ((0, 1.0), (4, 0.8), (7, 0.7), (11, 0.65)),
}
HARMONIC = ("guitar", "piano", "other", "rest")  # «rest» = lo que no se separó (puede traer batería: pesa menos)


def _load(path: Path, ffmpeg: str, flags: int) -> np.ndarray:
    res = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "pipe:1"], capture_output=True, creationflags=flags, timeout=600)
    if res.returncode != 0:
        raise RuntimeError("No se pudo leer una de las pistas.")
    return np.frombuffer(res.stdout, dtype="<f4").astype(np.float32)


def _spectrum(x: np.ndarray) -> np.ndarray:
    if len(x) < NFFT:
        x = np.pad(x, (0, NFFT - len(x)))
    n = 1 + (len(x) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    win = np.hanning(NFFT).astype(np.float32)
    out = np.empty((n, NFFT // 2 + 1), np.float32)
    for a in range(0, n, 512):  # por pedazos: poca memoria
        out[a:a + 512] = np.abs(np.fft.rfft(x[idx[a:a + 512]] * win, axis=1))
    return out


def _chroma_matrix(lo: float, hi: float) -> np.ndarray:
    f = np.fft.rfftfreq(NFFT, 1 / SR)
    M = np.zeros((len(f), 12), np.float32)
    ok = (f >= lo) & (f <= hi)
    midi = 69 + 12 * np.log2(np.maximum(f[ok], 1) / 440)
    near = np.round(midi)
    w = np.exp(-0.5 * ((midi - near) / 0.22) ** 2)
    M[np.where(ok)[0], (near.astype(int) % 12)] = w
    return M


def _chroma(S: np.ndarray, lo: float, hi: float) -> np.ndarray:
    L = np.log1p(S * 60)
    # quitar el «piso» de cada cuadro (ruido, batería): quedan los picos de las notas
    k = 25
    pad = np.pad(L, ((0, 0), (k, k)), mode="edge")
    c = np.cumsum(pad, axis=1)
    local = (c[:, 2 * k:] - c[:, :-2 * k]) / (2 * k)
    L = np.maximum(0, L - local[:, :L.shape[1]] * 1.0)
    return L @ _chroma_matrix(lo, hi)


def _smooth(C: np.ndarray, k: int) -> np.ndarray:
    if k <= 1:
        return C
    pad = np.pad(C, ((k // 2, k - 1 - k // 2), (0, 0)), mode="edge")
    c = np.cumsum(np.vstack([np.zeros((1, C.shape[1])), pad]), axis=0)
    return (c[k:] - c[:-k]) / k


def _templates(quals: list[str]):
    names, T = [], []
    for q in quals:
        for r in range(12):
            v = np.zeros(12, np.float32)
            for iv, w in QUALS[q]:  # cada nota trae sus armónicos (octava, quinta, tercera de arriba)
                for h, hw in ((0, 1.0), (7, 0.33), (4, 0.18)):
                    v[(r + iv + h) % 12] += w * hw
            T.append(v / np.linalg.norm(v))
            names.append((r, q))
    return names, np.array(T)


def _viterbi(E: np.ndarray, penalty: float) -> np.ndarray:
    """El camino con más puntos, pagando `penalty` cada vez que cambia de acorde."""
    T, S = E.shape
    back = np.zeros((T, S), np.int32)
    d = E[0].copy()
    for t in range(1, T):
        best = int(np.argmax(d))
        switch = d[best] - penalty
        stay = d >= switch
        back[t] = np.where(stay, np.arange(S), best)
        d = np.where(stay, d, switch) + E[t]
    path = np.empty(T, np.int32)
    path[-1] = int(np.argmax(d))
    for t in range(T - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    return path


MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _key(chroma_sum: np.ndarray) -> tuple[int, str]:
    best, key = -2.0, (0, "major")
    for mode, prof in (("major", MAJOR), ("minor", MINOR)):
        for r in range(12):
            c = float(np.corrcoef(chroma_sum, np.roll(prof, r))[0, 1])
            if c > best:
                best, key = c, (r, mode)
    return key


def _key_from_chords(segs: list[list], chroma_sum: np.ndarray) -> tuple[int, str]:
    """La tonalidad que mejor explica los acordes (cuánto duran los que caben en ella, más peso a la tónica y al final).
    El perfil de notas (Krumhansl) solo desempata."""
    dur = [(s[1] - s[0], s[2], s[3]) for s in segs if s[2] is not None]
    total = sum(d for d, _, _ in dur) or 1.0
    last = next(((s[2], s[3]) for s in reversed(segs) if s[2] is not None), None)
    best, key = -1e9, (0, "major")
    for mode in ("major", "minor"):
        for r in range(12):
            if mode == "major":
                fit = {(r, ""): 2.0, (r + 7, ""): 1.3, (r + 5, ""): 1.0, (r + 9, "m"): 1.0, (r + 2, "m"): 1.0, (r + 4, "m"): 0.9}
                tonic = (r, "")
            else:
                fit = {(r, "m"): 2.0, (r + 7, ""): 1.3, (r + 7, "m"): 1.0, (r + 5, "m"): 1.0, (r + 3, ""): 0.9, (r + 8, ""): 1.0, (r + 10, ""): 1.0}
                tonic = (r, "m")
            fit = {((k[0]) % 12, k[1]): v for k, v in fit.items()}
            score = sum(d * fit.get((root, q[:1] if q.startswith("m") and not q.startswith("maj") else ""), -0.6) for d, root, q in dur) / total
            if last == tonic or (last and last[0] == tonic[0] and last[1][:1] == tonic[1][:1]):
                score += 0.25
            prof = MAJOR if mode == "major" else MINOR
            score += 0.3 * float(np.corrcoef(chroma_sum, np.roll(prof, r))[0, 1])
            if score > best:
                best, key = score, (r, mode)
    return key


def _segments(path: np.ndarray, names: list, n_state: int, times: np.ndarray, dur: float) -> list[list]:
    out = []
    start = 0
    for t in range(1, len(path) + 1):
        if t == len(path) or path[t] != path[start]:
            s = int(path[start])
            t0, t1 = float(times[start]), float(times[t]) if t < len(path) else dur
            root, q = (None, "N") if s == n_state else names[s]
            if out and out[-1][2] == root and out[-1][3] == q:
                out[-1][1] = round(t1, 2)
            else:
                out.append([round(t0, 2), round(t1, 2), root, q])
            start = t
    # los pedacitos de menos de medio segundo se juntan con el de antes
    merged = []
    for seg in out:
        if merged and seg[1] - seg[0] < 0.5:
            merged[-1][1] = seg[1]
        else:
            merged.append(seg)
    return merged


def analyze(tracks: dict[str, Path], ffmpeg: str, flags: int = 0, progress=lambda f: None) -> dict:
    """tracks: {clave de pista: archivo}. Devuelve {"v", "key": [raíz, modo], "basic": [[t0, t1, raíz, tipo]…], "sevenths": […]}."""
    harm, bass = None, None
    use = [k for k in HARMONIC if k in tracks] or [k for k in tracks if k not in ("voice", "drums")]
    if not use:
        raise RuntimeError("Para sacar los acordes hace falta separar al menos una pista que no sea voz ni batería.")
    for n, k in enumerate(use):
        x = _load(tracks[k], ffmpeg, flags) * (0.6 if k == "rest" else 1.0)
        harm = x if harm is None else (harm[:len(x)] + x[:len(harm)] if len(x) != len(harm) else harm + x)
        progress(0.1 + 0.35 * (n + 1) / len(use))
    if "bass" in tracks:
        bass = _load(tracks["bass"], ffmpeg, flags)
    progress(0.5)
    dur = len(harm) / SR
    SH = _spectrum(harm)
    CH = _chroma(SH, 80, 2000)
    if bass is not None:
        SB = _spectrum(bass[:len(harm)] if len(bass) >= len(harm) else np.pad(bass, (0, len(harm) - len(bass))))
        CB = _chroma(SB, 35, 260)
    else:
        CB = _chroma(SH, 35, 260)
    CB = CB[:len(CH)]
    progress(0.75)
    energy = CH.sum(axis=1)
    CHs, CBs = _smooth(CH, 5), _smooth(CB, 5)
    normH = CHs / np.maximum(np.linalg.norm(CHs, axis=1, keepdims=True), 1e-6)
    normB = CBs / np.maximum(CBs.max(axis=1, keepdims=True), 1e-6)
    quiet = energy < max(1e-3, np.percentile(energy, 95) * 0.06)
    times = np.arange(len(CH)) * HOP / SR
    result = {"v": VERSION, "duration": round(dur, 2)}
    csum = CH[~quiet].sum(axis=0) if (~quiet).any() else CH.sum(axis=0)
    # el bajo, promediado ~1.5 s (un compás de vals): en «1 2 3» el bajeo alterna raíz y quinta (Do–Sol–Do)
    # y el acorde sigue siendo C. Por eso el bajo vota por todas las notas del acorde, no solo por la raíz.
    CBl = _smooth(CB, max(1, int(1.5 * SR / HOP)))
    normBl = CBl / np.maximum(CBl.sum(axis=1, keepdims=True), 1e-6)
    quals = ["", "m", "7", "m7", "maj7"]
    names, T = _templates(quals)
    BT = np.full((len(names), 12), -0.35, np.float32)
    for n, (r, q) in enumerate(names):
        third = 3 if q.startswith("m") and not q.startswith("maj") else 4
        BT[n, r] = 1.0
        BT[n, (r + 7) % 12] = 0.75
        BT[n, (r + third) % 12] = 0.5
        if q:
            BT[n, (r + (11 if q == "maj7" else 10)) % 12] = 0.35
    score = normH @ T.T + 0.22 * (normBl @ BT.T)
    score[:, 24:] -= 0.055  # las séptimas tienen que ganar con claridad (si no, se queda la tríada)
    nscore = np.where(quiet, 2.0, 0.35)[:, None]
    path = _viterbi(np.hstack([score, nscore]) * 10, penalty=11.0)
    result["sevenths"] = _segments(path, names, len(names), times, dur)
    # «Básico» = lo mismo, simplificado (G7 → G, Am7 → Am, Cmaj7 → C), y los iguales seguidos se juntan
    basic = []
    for t0, t1, root, q in result["sevenths"]:
        q = "" if root is None else ("m" if q in ("m", "m7") else "")
        q = "N" if root is None else q
        if basic and basic[-1][2] == root and basic[-1][3] == q:
            basic[-1][1] = t1
        else:
            basic.append([t0, t1, root, q])
    result["basic"] = basic
    key = _key_from_chords(result["basic"], csum) if any(s[2] is not None for s in result["basic"]) else _key(csum)
    result["key"] = [int(key[0]), key[1]]
    progress(1.0)
    return result


def cached(folder: Path) -> dict | None:
    p = folder / "acordes.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if data.get("v") == VERSION else None
    except (OSError, ValueError):
        return None


def save(folder: Path, data: dict) -> None:
    (folder / "acordes.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
