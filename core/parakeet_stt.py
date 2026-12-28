"""Parakeet Unified EN adapter with the faster-whisper call shape.

Wraps a Parakeet GGUF through transcribe.cpp (PyPI ``transcribe-cpp``)
so the live STT loop consumes it exactly as it consumed
``WhisperModel``: ``transcribe(audio)`` returns ``(segments, info)``
where each segment carries ``text`` and word rows carry
``word``/``start``/``end``/``probability``. Word probability is the
weakest token probability inside the word.

Input is the shape the capture pipeline already produces: float32
samples at 16 kHz mono (RhemaCast ``SAMPLE_RATE``). A WAV path is
also accepted for tools and tests; it must already be 16 kHz mono
16-bit, mirroring the video_cutter adapter this follows.

Parakeet Unified EN is English-only and greedy RNN-T: there is no
language selection, beam search or temperature fallback, so
Whisper decoder kwargs are accepted and ignored.
"""

import logging
import os
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np

logger = logging.getLogger(__name__)

#: Pause between words that starts a new segment, and the longest
#: span one segment may cover. Real segment boundaries are not
#: needed downstream; pauses are the honest cue.
_SEGMENT_PAUSE_SECONDS = 1.0
_SEGMENT_MAX_SECONDS = 25.0

MODEL_FILENAME = "parakeet-unified-en-0.6b-Q8_0.gguf"


def default_model_path(root_dir) -> Path:
    """The GGUF location inside RhemaCast's runtime models folder."""
    return Path(root_dir) / "models" / MODEL_FILENAME


def _load_pcm16k_mono(audio_path) -> np.ndarray:
    """Read a 16 kHz mono PCM16 WAV as float32 samples in [-1, 1]."""
    with wave.open(str(audio_path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if rate != 16000:
        raise RuntimeError(
            f"Parakeet needs 16 kHz audio, got {rate} Hz in {audio_path}; "
            "convert first, e.g. ffmpeg -i in.wav -ar 16000 -ac 1 out.wav"
        )
    if width != 2:
        raise RuntimeError(
            f"Parakeet needs 16-bit PCM WAV, got {width * 8}-bit in {audio_path}"
        )
    pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        usable = (len(pcm) // channels) * channels
        pcm = pcm[:usable].reshape(-1, channels).mean(axis=1).astype(np.float32)
    return pcm


class ParakeetModel:
    """faster-whisper-shaped adapter over a Parakeet GGUF."""

    def __init__(self, model_path, backend="auto", *, _tc=None):
        if _tc is None:
            try:
                import transcribe_cpp as _tc
            except ImportError as exc:
                raise RuntimeError(
                    "Parakeet GGUF models need the transcribe-cpp bindings "
                    "(pip install transcribe-cpp==0.6.0)"
                ) from exc
        self._tc = _tc
        # transcribe.cpp switches Parakeet to a local-attention window
        # past 120 s of audio; full attention to 600 s matches the
        # video_cutter default and avoids its long-form mishearings.
        # The native lib reads this env var; an explicit user setting
        # wins.
        os.environ.setdefault("TRANSCRIBE_PARAKEET_FULL_ATTENTION_MAX_S", "600")
        device = None
        if backend == "auto" and hasattr(_tc, "backends"):
            # "auto" ranking is not stable across processes on hybrid
            # GPU machines (an Intel iGPU can win over the discrete
            # card). Prefer CUDA, then a discrete Vulkan GPU, then any
            # Vulkan device; TRANSCRIBE_BACKEND still overrides the
            # default inside the native lib when device is None.
            try:
                candidates = [d for d in _tc.backends()
                              if getattr(d, "kind", "") in ("cuda", "vulkan")]
            except Exception:
                candidates = []

            def _rank(d):
                kind_rank = 0 if getattr(d, "kind", "") == "cuda" else 1
                type_rank = 0 if getattr(d, "device_type", "") == "gpu" else 1
                return (kind_rank, type_rank)

            if candidates:
                device = sorted(candidates, key=_rank)[0]
        if device is not None:
            self._model = _tc.Model(str(model_path), backend=backend,
                                    device=device)
        else:
            self._model = _tc.Model(str(model_path), backend=backend)
        self._session = self._model.session()

    def close(self) -> None:
        """Release the session and model. Safe to call more than once."""
        session, self._session = getattr(self, "_session", None), None
        if session is not None:
            try:
                session.close()
            except Exception:
                pass
        model, self._model = getattr(self, "_model", None), None
        if model is not None:
            try:
                model.close()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()
        return False

    def transcribe(self, audio, language=None, word_timestamps=True,
                   **_ignored):
        """Transcribe float32 samples or a 16 kHz WAV path.

        Returns ``(segments, info)`` in the faster-whisper shape the
        STT loop consumes. Decoder kwargs are accepted and ignored:
        Parakeet Unified EN is English-only greedy RNN-T.
        """
        if language not in (None, "en"):
            logger.warning(
                "Parakeet Unified EN is English-only; ignoring "
                "language=%r", language)
        if isinstance(audio, (str, Path)):
            pcm = _load_pcm16k_mono(audio)
        else:
            pcm = np.asarray(audio, dtype=np.float32).flatten()
        info = SimpleNamespace(language="en", language_probability=1.0)
        if len(pcm) == 0:
            return [], info
        ts_mode = "token" if word_timestamps else "none"
        result = self._session.run(pcm, timestamps=ts_mode)
        words = self._word_rows(result)
        return self._segment_rows(words), info

    @staticmethod
    def _word_rows(result) -> list:
        tokens = list(getattr(result, "tokens", ()) or ())
        rows: list = []
        native_words = list(getattr(result, "words", ()) or ())
        if native_words:
            for word in native_words:
                span = tokens[
                    max(0, int(word.first_token)):
                    int(word.first_token) + int(word.n_tokens)
                ]
                probability = min((float(tok.p) for tok in span), default=0.0)
                rows.append({
                    "word": str(word.text).strip(),
                    "start": float(word.t0_ms) / 1000.0,
                    "end": float(word.t1_ms) / 1000.0,
                    "probability": round(probability, 3),
                })
            return [row for row in rows if row["word"]]
        # Fallback: group tokens by their word index.
        grouped: dict = {}
        for tok in tokens:
            grouped.setdefault(int(tok.word_index), []).append(tok)
        for index in sorted(grouped):
            span = grouped[index]
            rows.append({
                "word": "".join(str(tok.text) for tok in span).strip(),
                "start": float(span[0].t0_ms) / 1000.0,
                "end": float(span[-1].t1_ms) / 1000.0,
                "probability": round(min(float(tok.p) for tok in span), 3),
            })
        return [row for row in rows if row["word"]]

    @staticmethod
    def _segment_rows(words: list) -> list:
        """Group word rows into pause-delimited whisper-shaped segments."""
        groups: list = []
        for row in words:
            if not groups:
                groups.append([row])
                continue
            group = groups[-1]
            pause = row["start"] - group[-1]["end"]
            span = row["end"] - group[0]["start"]
            if pause > _SEGMENT_PAUSE_SECONDS or span > _SEGMENT_MAX_SECONDS:
                groups.append([row])
            else:
                group.append(row)
        segments = []
        for group in groups:
            segments.append(SimpleNamespace(
                start=round(group[0]["start"], 3),
                end=round(group[-1]["end"], 3),
                text=" ".join(row["word"] for row in group),
                words=[
                    SimpleNamespace(
                        word=row["word"],
                        start=round(row["start"], 3),
                        end=round(row["end"], 3),
                        probability=round(row["probability"], 3),
                    )
                    for row in group
                ],
            ))
        return segments
