"""Separar voz y música (modelo MDX-Net «Kim Vocal 2» de UVR, con ONNX Runtime).

- Solo voz: lo que da el modelo.
- Solo música: la mezcla original menos la voz (lo mismo que hace UVR).
El modelo (~65 MB) se baja la primera vez y se revisa su huella SHA-256.
"""

from __future__ import annotations

import contextlib
import hashlib
import urllib.request
from pathlib import Path

import numpy as np

MODEL_URL = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/Kim_Vocal_2.onnx"
MODEL_SHA256 = "ce74ef3b6a6024ce44211a07be9cf8bc6d87728cc852a68ab34eb8e58cde9c8b"

# Datos del modelo Kim_Vocal_2.onnx (tabla de modelos de UVR)
N_FFT = 7680
DIM_F = 3072
DIM_T = 256
HOP = 1024
RATE = 44100
OVERLAP = 0.25


# Band-X (6.0.0): un modelo por instrumento (MDX-Net de KUIELab, de la misma colección de UVR).
# (archivo, huella SHA-256, n_fft, dim_f, dim_t); la voz usa Kim Vocal 2 (el de arriba).
_UVR = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"
STEM_MODELS = {
    "voice": ("Kim_Vocal_2.onnx", MODEL_SHA256, N_FFT, DIM_F, DIM_T),
    "drums": ("kuielab_a_drums.onnx", "40f586b7091934dd6f5563f0cba8f14bad57ce88440da1098bf388ea716c2901", 4096, 2048, 512),
    "bass": ("kuielab_a_bass.onnx", "0c3e77b9963185b1ea6bb46a4b8924137d9370fc1ccdefec7b1b416ef550dcaa", 16384, 2048, 512),
    "other": ("kuielab_a_other.onnx", "7b67a1dcb5f232153528c59960b4c7bf8dc736b8114de360af0e719633f53358", 8192, 2048, 512),
}


def ensure_model(folder: Path, progress=None, cancelled=None, stem: str = "voice") -> Path:
    name, sha, *_ = STEM_MODELS[stem]
    target = folder / name
    if target.is_file() and target.stat().st_size > 10_000_000:
        return target
    url = MODEL_URL if stem == "voice" else _UVR + name
    folder.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    digest = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": "EC-Tube"})
    with urllib.request.urlopen(request, timeout=60) as response, tmp.open("wb") as out:  # noqa: S310
        size = int(response.headers.get("Content-Length") or 0)
        got = 0
        while chunk := response.read(256 * 1024):
            if cancelled and cancelled():
                raise InterruptedError("cancelado")
            out.write(chunk)
            digest.update(chunk)
            got += len(chunk)
            if progress and size:
                progress(got / size)
    if digest.hexdigest() != sha:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("El separador se descargó mal. Vuelve a intentar.")
    tmp.replace(target)
    return target


class MDX:
    def __init__(self, model_path: str, session=None, n_fft: int = N_FFT, dim_f: int = DIM_F, dim_t: int = DIM_T, hop: int = HOP) -> None:
        self.n_fft, self.dim_f, self.dim_t, self.hop = n_fft, dim_f, dim_t, hop  # cada modelo trae sus medidas
        if session is None:
            import onnxruntime as ort

            with contextlib.suppress(Exception):
                ort.set_default_logger_severity(3)
            # DirectML usa la tarjeta de video que tengas (NVIDIA, AMD o Intel); si no, el procesador.
            available = ort.get_available_providers()
            providers = [p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in available]
            options = ort.SessionOptions()
            options.log_severity_level = 3
            options.enable_mem_pattern = False  # DirectML lo pide así
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            try:
                session = ort.InferenceSession(model_path, providers=providers, sess_options=options)
            except Exception:  # noqa: BLE001  (sin DirectML que sirva: procesador)
                session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"], sess_options=options)
        self.providers = list(getattr(session, "get_providers", lambda: [])())
        self.session = session
        n = np.arange(self.n_fft)
        self.window = (0.5 - 0.5 * np.cos(2 * np.pi * n / self.n_fft)).astype(np.float32)  # Hann periódica
        self.chunk = self.hop * (self.dim_t - 1)
        self.trim = self.n_fft // 2
        self.n_bins = self.n_fft // 2 + 1

    # STFT / ISTFT iguales a torch.stft/istft(center=True, reflect)
    def _stft(self, x: np.ndarray) -> np.ndarray:
        """x: (2, T) → (1, 4, self.dim_f, frames): [re0, im0, re1, im1]."""
        half = self.n_fft // 2
        padded = np.pad(x, ((0, 0), (half, half)), mode="reflect")
        frames = 1 + (padded.shape[1] - self.n_fft) // self.hop
        idx = np.arange(self.n_fft)[None, :] + self.hop * np.arange(frames)[:, None]
        spec = np.fft.rfft(padded[:, idx] * self.window, axis=-1)  # (2, frames, bins)
        spec = spec.transpose(0, 2, 1)[:, :self.dim_f, :]               # (2, dim_f, frames)
        out = np.stack([spec.real, spec.imag], 1).reshape(1, 4, self.dim_f, frames)
        return out.astype(np.float32)

    def _istft(self, spec: np.ndarray) -> np.ndarray:
        """(1, 4, self.dim_f, frames) → (2, T)."""
        frames = spec.shape[-1]
        full = np.zeros((4, self.n_bins, frames), np.float32)
        full[:, :self.dim_f] = spec[0]
        complex_spec = (full[0::2] + 1j * full[1::2]).transpose(0, 2, 1)  # (2, frames, bins)
        chunks = np.fft.irfft(complex_spec, n=self.n_fft, axis=-1) * self.window
        length = self.n_fft + self.hop * (frames - 1)
        out = np.zeros((2, length), np.float64)
        norm = np.zeros(length, np.float64)
        for i in range(frames):
            out[:, i * self.hop:i * self.hop + self.n_fft] += chunks[:, i]
            norm[i * self.hop:i * self.hop + self.n_fft] += self.window ** 2
        half = self.n_fft // 2
        out = out[:, half:length - half] / np.maximum(norm[half:length - half], 1e-8)
        return out.astype(np.float32)

    def _run(self, part: np.ndarray) -> np.ndarray:
        spec = self._stft(part)
        spec[:, :, :3, :] = 0
        pred = self.session.run(None, {"input": spec})[0]
        return self._istft(np.asarray(pred, dtype=np.float32))

    def vocals(self, mix: np.ndarray, progress=None, cancelled=None) -> np.ndarray:
        """mix: (2, T) float32 → voz (2, T). progress(0..1) y cancelled() son opcionales."""
        peak = float(np.abs(mix).max()) or 1.0
        mix = mix / peak
        gen = self.chunk - 2 * self.trim
        pad = gen + self.trim - (mix.shape[-1] % gen)
        mixture = np.concatenate([np.zeros((2, self.trim), np.float32), mix, np.zeros((2, pad), np.float32)], 1)
        step = int((1 - OVERLAP) * self.chunk)
        result = np.zeros((2, mixture.shape[-1]), np.float32)
        divider = np.zeros((2, mixture.shape[-1]), np.float32)
        total = max(1, -(-mixture.shape[-1] // step))
        if True:
            for number, start in enumerate(range(0, mixture.shape[-1], step)):
                if cancelled and cancelled():
                    raise InterruptedError("cancelado")
                if progress:
                    progress(number / total)
                end = min(start + self.chunk, mixture.shape[-1])
                size = end - start
                part = mixture[:, start:end]
                if size < self.chunk:
                    part = np.concatenate([part, np.zeros((2, self.chunk - size), np.float32)], 1)
                out = self._run(part)[:, :size]
                window = np.hanning(size)[None, :].astype(np.float32)
                result[:, start:end] += out * window
                divider[:, start:end] += window
        out = (result / np.maximum(divider, 1e-8))[:, self.trim:self.trim + mix.shape[-1]]
        return out * peak


