"""STT1: Parakeet Unified EN behind the existing STT interface.

The adapter mirrors the faster-whisper shape the live loop already
consumes: ``transcribe(float32 audio)`` returning ``(segments,
info)`` where each segment carries ``text``. Tests cover the
adapter against a fake transcribe.cpp, the real model on a fixed
counting clip (skipped when the local GGUF is absent), the config
selection and Whisper fallback in ModelManager, and the real
integration point: audio chunks in, queue_b payloads out of
``_stt_thread_target``.
"""

from __future__ import annotations

import os
import queue
import re
import threading
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "parakeet-unified-en-0.6b-Q8_0.gguf"
CLIP_PATH = ROOT / "tests" / "fixtures" / "stt_counting_16k.wav"


def _normalize(text: str) -> str:
    """Case/punctuation-insensitive comparison for transcript asserts."""
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


def _read_clip() -> np.ndarray:
    with wave.open(str(CLIP_PATH), "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.getnchannels() == 1
        frames = handle.readframes(handle.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


# ─── adapter shape against a fake transcribe.cpp ────────────────────────────

class _FakeWord:
    def __init__(self, text, t0_ms, t1_ms, first_token=0, n_tokens=1):
        self.text = text
        self.t0_ms = t0_ms
        self.t1_ms = t1_ms
        self.first_token = first_token
        self.n_tokens = n_tokens


class _FakeToken:
    def __init__(self, text, t0_ms, t1_ms, word_index, p):
        self.text = text
        self.t0_ms = t0_ms
        self.t1_ms = t1_ms
        self.word_index = word_index
        self.p = p


class _FakeSession:
    def __init__(self, result):
        self._result = result
        self.calls = []

    def run(self, pcm, timestamps="none"):
        self.calls.append((np.asarray(pcm), timestamps))
        return self._result

    def close(self):
        pass


class _FakeModel:
    def __init__(self, path, backend="auto"):
        self.path = path

    def session(self):
        return _FakeSession(_FakeModel.result)

    def close(self):
        pass


class _FakeTC:
    Model = _FakeModel

    @staticmethod
    def backend_available(name):
        return True


def _fake_result():
    words = [
        _FakeWord("One,", 0, 300, 0, 1),
        _FakeWord("two", 400, 600, 1, 1),
        _FakeWord("three", 3000, 3400, 2, 1),
    ]
    tokens = [
        _FakeToken("One,", 0, 300, 0, 0.9),
        _FakeToken("two", 400, 600, 1, 0.5),
        _FakeToken("three", 3000, 3400, 2, 0.8),
    ]
    return SimpleNamespace(text="One, two three.", words=words,
                           tokens=tokens, language="en")


def test_adapter_returns_whisper_shaped_segments():
    from core.parakeet_stt import ParakeetModel

    _FakeModel.result = _fake_result()
    model = ParakeetModel("fake.gguf", _tc=_FakeTC)
    segments, info = model.transcribe(np.zeros(16000, dtype=np.float32))

    texts = [segment.text for segment in segments]
    # A 2.4 s pause splits segments, as faster-whisper rows would.
    assert texts == ["One, two", "three"], texts
    assert info.language == "en"
    first_words = segments[0].words
    assert [w.word for w in first_words] == ["One,", "two"]
    assert first_words[1].probability == 0.5
    assert first_words[0].start == 0.0 and first_words[0].end == 0.3


def test_adapter_empty_audio_returns_no_segments():
    from core.parakeet_stt import ParakeetModel

    _FakeModel.result = SimpleNamespace(
        text="", words=[], tokens=[], language="en")
    model = ParakeetModel("fake.gguf", _tc=_FakeTC)
    segments, _info = model.transcribe(np.zeros(16000, dtype=np.float32))
    assert list(segments) == []


# ─── real model on a fixed clip ─────────────────────────────────────────────

@pytest.mark.skipif(not MODEL_PATH.is_file(), reason="Parakeet GGUF not copied into models/")
def test_real_model_transcribes_the_counting_clip():
    from core.parakeet_stt import ParakeetModel

    model = ParakeetModel(str(MODEL_PATH))
    try:
        segments, info = model.transcribe(_read_clip())
        text = "".join(segment.text for segment in segments)
    finally:
        model.close()
    assert info.language == "en"
    assert _normalize(text) == "one two three four five", text


# ─── engine selection and fallback in ModelManager ──────────────────────────

def test_primary_loader_selects_parakeet_by_default(monkeypatch):
    import core.model_manager as mm

    manager = mm.ModelManager()
    calls = []
    monkeypatch.setattr(manager, "_configured_stt_engine",
                        lambda: "parakeet")

    def load_parakeet():
        calls.append("parakeet")
        manager.stt_mode = "parakeet_primary"
        return True

    monkeypatch.setattr(manager, "_load_parakeet", load_parakeet)
    monkeypatch.setattr(manager, "_load_whisper",
                        lambda: calls.append("whisper") or True)
    manager._load_primary_stt()
    assert calls == ["parakeet"]
    assert manager.stt_mode == "parakeet_primary"


def test_primary_loader_falls_back_to_whisper_when_parakeet_fails(monkeypatch):
    import core.model_manager as mm

    manager = mm.ModelManager()
    calls = []
    monkeypatch.setattr(manager, "_configured_stt_engine",
                        lambda: "parakeet")

    def fail_parakeet():
        calls.append("parakeet")
        return False

    def load_whisper():
        calls.append("whisper")
        manager.stt_mode = "whisper_primary"
        manager.primary_stt_model = "WHISPER"
        return True

    monkeypatch.setattr(manager, "_load_parakeet", fail_parakeet)
    monkeypatch.setattr(manager, "_load_whisper", load_whisper)
    manager._load_primary_stt()
    assert calls == ["parakeet", "whisper"]
    assert manager.stt_mode == "whisper_primary"
    assert manager.primary_stt_model == "WHISPER"


def test_primary_loader_honours_whisper_selection(monkeypatch):
    import core.model_manager as mm

    manager = mm.ModelManager()
    calls = []
    monkeypatch.setattr(manager, "_configured_stt_engine",
                        lambda: "whisper")
    monkeypatch.setattr(manager, "_load_parakeet",
                        lambda: calls.append("parakeet") or True)
    monkeypatch.setattr(
        manager, "_load_whisper",
        lambda: calls.append("whisper") or True)
    manager._load_primary_stt()
    assert calls == ["whisper"]


# ─── integration: audio chunks in, queue_b payloads out ─────────────────────

class _StubEngine:
    def __init__(self, text):
        self._text = text
        self.calls = 0

    def transcribe(self, audio_array):
        self.calls += 1
        segment = SimpleNamespace(text=self._text)
        return [segment], SimpleNamespace(language="en")


def test_stt_thread_publishes_engine_text_to_queue_b(monkeypatch):
    from core import stt_inference
    from core.model_manager import model_manager
    from core.queues import audio_buffer, queue_b, transcript_ui_queue
    from core.service_manager import compute_failure, service_active

    while not queue_b.empty():
        queue_b.get_nowait()
    while not transcript_ui_queue.empty():
        transcript_ui_queue.get_nowait()

    engine = _StubEngine(
        "one two three four five six seven eight nine ten "
        "eleven twelve thirteen fourteen fifteen")
    monkeypatch.setattr(model_manager, "primary_stt_model", engine)
    monkeypatch.setattr(model_manager, "whisper_model", None)

    service_active.set()
    compute_failure.clear()
    stt_inference._stt_running.set()
    thread = threading.Thread(target=stt_inference._stt_thread_target,
                              daemon=True)
    thread.start()
    try:
        chunk = np.zeros(1600, dtype=np.float32)
        for index in range(10):
            audio_buffer.enqueue(f"stt1-{index}", chunk)
        payload = queue_b.get(timeout=10)
        assert payload["text_chunk"] == (
            "one two three four five six seven eight nine ten "
            "eleven twelve thirteen fourteen fifteen")
        assert payload["word_count"] == 15
        assert engine.calls >= 1
    finally:
        stt_inference._stt_running.clear()
        thread.join(timeout=10)
        assert not thread.is_alive()
