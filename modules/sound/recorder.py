"""Capture audio pour biometrie vocale (SpeechBrain)."""

from __future__ import annotations

from pathlib import Path
import threading
import time
from typing import Callable

import numpy as np
from scipy.io import wavfile

try:
    import pyaudio
except ImportError:  # pragma: no cover
    pyaudio = None


class SoundRecorder:
    """Enregistreur micro en float32 16kHz avec pre-emphasis."""

    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        chunk: int = 1024,
        pre_emphasis: float = 0.97,
    ):
        self.sample_rate = int(sample_rate)
        self.channels = int(channels)
        self.chunk = int(chunk)
        self.pre_emphasis = float(pre_emphasis)
        self.format = getattr(pyaudio, "paFloat32", None)
        self.last_error: Exception | None = None

    def list_devices(self) -> list[dict]:
        """Retourne uniquement les peripheriques d'entree."""
        if pyaudio is None:
            raise RuntimeError("PyAudio n'est pas installe.")

        pa = pyaudio.PyAudio()
        devices: list[dict] = []
        try:
            for idx in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(idx)
                if int(info.get("maxInputChannels", 0)) > 0:
                    devices.append(
                        {
                            "index": int(idx),
                            "name": str(info.get("name", f"Micro {idx}")),
                        }
                    )
        finally:
            pa.terminate()

        return devices

    def _format_devices_for_error(self) -> str:
        try:
            devices = self.list_devices()
        except Exception:
            return "(liste des microphones indisponible)"

        if not devices:
            return "Aucun microphone detecte."

        lines = [f"- {item['index']}: {item['name']}" for item in devices]
        return "\n".join(lines)

    def record(
        self,
        mic_index: int,
        duration: int,
        frame_cb: Callable[[np.ndarray], None] | None = None,
    ) -> np.ndarray:
        """Capture `duration` secondes, applique pre-emphasis et retourne un vecteur 1D."""
        if pyaudio is None:
            raise RuntimeError("PyAudio n'est pas installe.")

        safe_duration = max(1, int(duration))
        target_samples = safe_duration * self.sample_rate

        pa = pyaudio.PyAudio()
        stream = None
        chunks: list[np.ndarray] = []

        try:
            stream = pa.open(
                format=self.format,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                input_device_index=int(mic_index),
                frames_per_buffer=self.chunk,
            )

            total_chunks = int(np.ceil(target_samples / self.chunk))
            for _ in range(total_chunks):
                raw = stream.read(self.chunk, exception_on_overflow=False)
                frame = np.frombuffer(raw, dtype=np.float32).copy()
                chunks.append(frame)

                if frame_cb is not None:
                    frame_cb(frame)

        except OSError as exc:
            devices_text = self._format_devices_for_error()
            raise RuntimeError(
                f"Microphone index={mic_index} introuvable ou inaccessible.\n"
                f"Peripheriques disponibles:\n{devices_text}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Erreur capture audio: {exc}") from exc
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                except Exception:
                    pass
                stream.close()
            pa.terminate()

        if not chunks:
            raise RuntimeError("Aucun echantillon audio capture.")

        audio = np.concatenate(chunks).astype(np.float32)

        if audio.size < target_samples:
            padding = np.zeros(target_samples - audio.size, dtype=np.float32)
            audio = np.concatenate([audio, padding])
        elif audio.size > target_samples:
            audio = audio[:target_samples]

        audio = np.nan_to_num(audio, nan=0.0, posinf=0.0, neginf=0.0)
        peak = float(np.max(np.abs(audio)))
        if peak > 1.0:
            audio = audio / peak

        if audio.size > 1:
            emphasized = np.empty_like(audio)
            emphasized[0] = audio[0]
            emphasized[1:] = audio[1:] - self.pre_emphasis * audio[:-1]
            audio = emphasized

        return np.clip(audio, -1.0, 1.0).astype(np.float32)

    def record_with_countdown(
        self,
        mic_index: int,
        duration: int,
        countdown_cb: Callable[[int | str], None],
        done_cb: Callable[[np.ndarray | None], None],
        frame_cb: Callable[[np.ndarray], None] | None = None,
    ) -> None:
        """Capture asynchrone avec countdown puis signal REC."""

        def _safe_countdown(value: int | str) -> None:
            try:
                countdown_cb(value)
            except Exception:
                pass

        def _safe_done(audio: np.ndarray | None) -> None:
            try:
                done_cb(audio)
            except Exception:
                pass

        def _worker() -> None:
            self.last_error = None
            try:
                safe_duration = max(1, int(duration))
                for second in range(safe_duration, 0, -1):
                    _safe_countdown(second)
                    time.sleep(1.0)

                _safe_countdown("REC")
                audio = self.record(
                    mic_index=int(mic_index),
                    duration=safe_duration,
                    frame_cb=frame_cb,
                )
                _safe_done(audio)
            except Exception as exc:
                self.last_error = exc
                _safe_done(None)

        threading.Thread(target=_worker, daemon=True).start()

    def save_wav(self, audio: np.ndarray, path: str) -> None:
        """Sauvegarde WAV en 16kHz/int16."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)

        arr = np.asarray(audio, dtype=np.float32).flatten()
        arr = np.clip(arr, -1.0, 1.0)
        wavfile.write(str(out), 16000, (arr * 32767).astype(np.int16))
