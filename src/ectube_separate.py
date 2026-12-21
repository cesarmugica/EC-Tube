"""Separar voz y música (modelo MDX-Net «Kim Vocal 2» de UVR, con ONNX Runtime).

- Solo voz: lo que da el modelo.
- Solo música: la mezcla original menos la voz (lo mismo que hace UVR).
El modelo (~65 MB) se baja la primera vez y se revisa su huella SHA-256.
"""

from __future__ import annotations

import contextlib
import hashlib
import sys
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


STEM_MODELS = {"voice": ("Kim_Vocal_2.onnx", MODEL_SHA256, N_FFT, DIM_F, DIM_T)}  # (los instrumentos: Demucs, abajo)


# 6.1.2: el instalador ya trae los separadores (carpeta «models» junto a ectube.exe): no se bajan la primera vez.
BUNDLED = Path(sys.executable).parent / "models" if getattr(sys, "frozen", False) else None


def bundled(name: str) -> Path | None:
    path = BUNDLED / name if BUNDLED else None
    return path if path and path.is_file() and path.stat().st_size > 10_000_000 else None


def ensure_model(folder: Path, progress=None, cancelled=None, stem: str = "voice") -> Path:
    name, sha, *_ = STEM_MODELS[stem]
    if found := bundled(name):
        return found
    target = folder / name
    if target.is_file() and target.stat().st_size > 10_000_000:
        return target
    url = MODEL_URL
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


LOG = print  # el servidor lo cambia por su registro


def cpu_session(model_path: str):
    """Una sesión solo con el procesador (cuando la tarjeta de video no puede con el modelo)."""
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.log_severity_level = 3
    return ort.InferenceSession(model_path, providers=["CPUExecutionProvider"], sess_options=options)


def run_safe(owner, feeds: dict):
    """session.run, y si la tarjeta de video falla a media separación (en tarjetas integradas pasa: poca memoria,
    o un error de Windows que ni siquiera se puede leer, como «'utf-8' codec can't decode…»), seguir con el procesador."""
    try:
        return owner.session.run(None, feeds)
    except Exception as exc:  # noqa: BLE001
        if "DmlExecutionProvider" not in owner.providers or not getattr(owner, "model_path", ""):
            raise
        LOG(f"La tarjeta de video no pudo con el separador ({type(exc).__name__}); sigo con el procesador.")
        owner.session = cpu_session(owner.model_path)
        owner.providers = ["CPUExecutionProvider"]
        return owner.session.run(None, feeds)


class MDX:
    def __init__(self, model_path: str, session=None, n_fft: int = N_FFT, dim_f: int = DIM_F, dim_t: int = DIM_T, hop: int = HOP,
                 providers: list | None = None) -> None:
        self.n_fft, self.dim_f, self.dim_t, self.hop = n_fft, dim_f, dim_t, hop  # cada modelo trae sus medidas
        self.model_path = model_path
        if session is None:
            import onnxruntime as ort

            with contextlib.suppress(Exception):
                ort.set_default_logger_severity(3)
            # DirectML usa la tarjeta de video que tengas (NVIDIA, AMD o Intel); si no, el procesador.
            available = ort.get_available_providers()
            if providers is None:
                providers = [p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in available]
            providers = [p for p in providers if (p[0] if isinstance(p, tuple) else p) in available] or ["CPUExecutionProvider"]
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
        pred = run_safe(self, {"input": spec})[0]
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




# ---------------------------------------------------------------------------
# Band-X 6.1.0: Demucs de 6 pistas (htdemucs_6s, Meta, MIT) en ONNX, para guitarra y piano.
# La red se convirtió sin su STFT/iSTFT (como en github.com/sevagh/demucs.onnx); aquí se hacen con numpy,
# igual que torch.stft/istft (normalized=True, center=True), y se aplica por tramos como demucs.apply_model.
# ---------------------------------------------------------------------------
DEMUCS_URL = "https://github.com/cesarmugica/EC-Tube/releases/download/modelos-demucs/htdemucs_6s.onnx"
DEMUCS_FILE = "htdemucs_6s.onnx"
DEMUCS_SHA256 = "d5bfc785f2be7918d39f6d13c730f10972041db4c7ae814e1f7d596eb494d20a"  # la que publicó la conversión
DEMUCS_SOURCES = ("drums", "bass", "other", "vocals", "guitar", "piano")
D_NFFT, D_HOP, D_SEGMENT, D_OVERLAP = 4096, 1024, 343980, 0.25


def ensure_demucs(folder: Path, progress=None, cancelled=None) -> Path:
    """Baja el modelo la primera vez. Si se cortó (cerraste EC-Tube, se fue el internet), sigue donde se quedó."""
    if found := bundled(DEMUCS_FILE):
        return found
    target = folder / DEMUCS_FILE
    if target.is_file() and target.stat().st_size > 10_000_000:
        return target
    folder.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    have = tmp.stat().st_size if tmp.is_file() else 0
    headers = {"User-Agent": "EC-Tube"}
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(DEMUCS_URL, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        resumed = have and response.status == 206
        if not resumed:
            have = 0
        size = have + int(response.headers.get("Content-Length") or 0)
        got = have
        with tmp.open("ab" if resumed else "wb") as out:
            while chunk := response.read(256 * 1024):
                if cancelled and cancelled():
                    raise InterruptedError("cancelado")
                out.write(chunk)
                got += len(chunk)
                if progress and size:
                    progress(got / size, got, size)
    digest = hashlib.sha256()
    with tmp.open("rb") as f:
        while block := f.read(1024 * 1024):
            digest.update(block)
    if DEMUCS_SHA256 and digest.hexdigest() != DEMUCS_SHA256:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("El separador se descargó mal. Vuelve a intentar.")
    tmp.replace(target)
    return target


class Demucs6:
    def __init__(self, model_path: str, session=None, providers: list | None = None) -> None:
        self.model_path = model_path
        if session is None:
            import onnxruntime as ort

            available = ort.get_available_providers()
            if providers is None:
                providers = [p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in available]
            providers = [p for p in providers if (p[0] if isinstance(p, tuple) else p) in available] or ["CPUExecutionProvider"]
            options = ort.SessionOptions()
            options.log_severity_level = 3
            options.enable_mem_pattern = False
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            try:
                session = ort.InferenceSession(model_path, providers=providers, sess_options=options)
            except Exception:  # noqa: BLE001
                session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"], sess_options=options)
        self.session = session
        self.providers = list(getattr(session, "get_providers", lambda: [])())
        self.fell_back = False
        self.inputs = [i.name for i in session.get_inputs()]
        n = np.arange(D_NFFT)
        self.window = (0.5 - 0.5 * np.cos(2 * np.pi * n / D_NFFT)).astype(np.float32)

    def _stft(self, x: np.ndarray) -> np.ndarray:
        """torch.stft(n_fft=4096, hop=1024, hann, normalized, center, reflect): (C, L) → (C, 2049, frames) complejo."""
        half = D_NFFT // 2
        padded = np.pad(x, ((0, 0), (half, half)), mode="reflect")
        frames = 1 + (padded.shape[1] - D_NFFT) // D_HOP
        idx = np.arange(D_NFFT)[None, :] + D_HOP * np.arange(frames)[:, None]
        spec = np.fft.rfft(padded[:, idx] * self.window, axis=-1) / np.sqrt(D_NFFT)
        return spec.transpose(0, 2, 1)

    def _istft(self, z: np.ndarray, length: int) -> np.ndarray:
        """torch.istft(normalized, center, length): (..., 2049, frames) → (..., length)."""
        frames = z.shape[-1]
        chunks = np.fft.irfft(np.moveaxis(z, -1, -2) * np.sqrt(D_NFFT), n=D_NFFT, axis=-1) * self.window  # (..., frames, n)
        total = D_NFFT + D_HOP * (frames - 1)
        out = np.zeros((*z.shape[:-2], total), np.float64)
        norm = np.zeros(total, np.float64)
        w2 = self.window.astype(np.float64) ** 2
        for i in range(frames):
            out[..., i * D_HOP:i * D_HOP + D_NFFT] += chunks[..., i, :]
            norm[i * D_HOP:i * D_HOP + D_NFFT] += w2
        half = D_NFFT // 2
        out = out[..., half:] / np.maximum(norm[half:], 1e-11)
        if out.shape[-1] < length:
            out = np.concatenate([out, np.zeros((*out.shape[:-1], length - out.shape[-1]))], -1)
        return out[..., :length].astype(np.float32)

    def _spec(self, x: np.ndarray) -> np.ndarray:  # standalone_spec
        le = -(-x.shape[-1] // D_HOP)
        pad = D_HOP // 2 * 3
        x = np.pad(x, ((0, 0), (pad, pad + le * D_HOP - x.shape[-1])), mode="reflect")
        return self._stft(x)[:, :-1, :][..., 2:2 + le]

    def _ispec(self, z: np.ndarray, length: int) -> np.ndarray:  # standalone_ispec
        z = np.pad(z, [(0, 0)] * (z.ndim - 2) + [(0, 1), (2, 2)])
        pad = D_HOP // 2 * 3
        le = D_HOP * -(-length // D_HOP) + 2 * pad
        return self._istft(z, le)[..., pad:pad + length]

    def _segment(self, chunk: np.ndarray) -> np.ndarray:
        """Una pasada de la red, revisada: las 6 pistas sumadas deben dar la canción (con el procesador sobra ~8 %).
        En algunas tarjetas (p. ej. RTX 4050 con DirectML) Demucs devuelve un pitido constante sin dar ningún error:
        si la suma no cuadra, ese tramo se repite con el procesador y la separación sigue ahí."""
        res = self._segment_once(chunk)
        if not self.looks_right(chunk, res) and "DmlExecutionProvider" in self.providers:
            LOG("Band-X: la tarjeta de video devolvió pistas dañadas (pitido); sigo con el procesador.")
            self.session = cpu_session(self.model_path)
            self.providers = ["CPUExecutionProvider"]
            self.fell_back = True
            res = self._segment_once(chunk)
        return res

    @staticmethod
    def looks_right(chunk: np.ndarray, res: np.ndarray) -> bool:
        if not np.isfinite(res).all():
            return False
        mix_rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
        err_rms = float(np.sqrt(np.mean((res.sum(0).astype(np.float64) - chunk) ** 2)))
        return err_rms <= max(0.5 * mix_rms, 0.03)

    def _segment_once(self, chunk: np.ndarray) -> np.ndarray:
        """Una pasada de la red: (2, D_SEGMENT) → (6, 2, D_SEGMENT)."""
        z = self._spec(chunk)                                                  # (2, 2048, T)
        mag = np.stack([z.real, z.imag], 1).reshape(1, 4, *z.shape[1:]).astype(np.float32)
        out_x, out_xt = run_safe(self, {self.inputs[0]: chunk[None].astype(np.float32), self.inputs[1]: mag})
        s = out_x.shape[1]
        m = out_x[0].reshape(s, -1, 2, *out_x.shape[-2:])                     # (6, 2, re/im, F, T)
        spec = self._ispec(m[:, :, 0] + 1j * m[:, :, 1], D_SEGMENT)
        return out_xt[0] + spec

    def separate(self, mix: np.ndarray, progress=None, cancelled=None) -> dict:
        """mix: (2, L) float32 → {fuente: (2, L)} para drums, bass, other, vocals, guitar y piano."""
        length = mix.shape[-1]
        stride = int((1 - D_OVERLAP) * D_SEGMENT)
        weight = np.concatenate([np.arange(1, D_SEGMENT // 2 + 1), np.arange(D_SEGMENT - D_SEGMENT // 2, 0, -1)]).astype(np.float32)
        weight /= weight.max()
        out = np.zeros((len(DEMUCS_SOURCES), 2, length), np.float32)
        total_w = np.zeros(length, np.float32)
        offsets = list(range(0, length, stride))
        for n, offset in enumerate(offsets):
            if cancelled and cancelled():
                raise InterruptedError("cancelado")
            if progress:
                progress(n / len(offsets))
            size = min(D_SEGMENT, length - offset)
            delta = D_SEGMENT - size  # como TensorChunk.padded: el tramo centrado, con audio real alrededor si hay
            start = offset - delta // 2
            a, b = max(0, start), min(length, start + D_SEGMENT)
            chunk = np.pad(mix[:, a:b], ((0, 0), (a - start, start + D_SEGMENT - b)))
            res = self._segment(chunk)
            if delta:  # center_trim
                res = res[..., delta // 2:delta // 2 + size]
            out[..., offset:offset + size] += weight[:size] * res
            total_w[offset:offset + size] += weight[:size]
        if progress:
            progress(1.0)
        out /= np.maximum(total_w, 1e-8)
        return dict(zip(DEMUCS_SOURCES, out))
