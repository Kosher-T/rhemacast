# STT1: switching speech-to-text from Faster Whisper to Parakeet Unified EN (item 0)

Branch `stt1/parakeet-switch` from the accepted AN10 tip (`995b419`,
which includes the New Theme cherry-pick). Read-only research against
that tip, plus isolated runtime probes of the candidate model. No
app code changes in this item.

## 1. How Faster Whisper plugs in today

- **Loading**: `core/model_manager.py:56-88` `_load_whisper()` imports
  `faster_whisper.WhisperModel` (CTranslate2 backend,
  `requirements.txt`: `faster-whisper==1.2.1`, `ctranslate2==4.8.0`),
  requires a CUDA device via `ctranslate2.get_cuda_device_count()`,
  loads the Hub id `tiny.en` with `device="cuda"`,
  `compute_type="int8"`, and verifies with a dummy 1 s inference.
  Success sets `stt_mode = "whisper_primary"`; any failure falls back
  to `stt_mode = "vosk_primary"` and logs the CUDA Toolkit guidance.
  `preload_stt()` (239-269) loads Vosk and Whisper in parallel
  threads; `startup_checks.check_cuda` reads `stt_mode`
  (`core/startup_checks.py:71`).
- **Call site**: `core/stt_inference.py:79` in `_stt_thread_target`.
  Audio arrives as 100 ms float32 chunks at 16 kHz
  (`core/constants.py:10` `SAMPLE_RATE = 16000`, capture in
  `core/audio_capture.py:68`). The thread accumulates chunks and
  transcribes each batch of at least 1 s (or on silence) with
  `whisper_model.transcribe(audio_array)` where `audio_array` is a
  concatenated float32 numpy array. It consumes the segment
  generator's `segment.text`, splits to words, and feeds a 15-word
  sliding window onto `queue_b` (search input), `db_write_queue`
  (`raw_stt` records) and `transcript_ui_queue` (live transcript
  panel, `ui/panels/stt_panel.py`).
- **Downstream**: `core/search_engine.py:275-322` reads `queue_b`
  text chunks, runs the intent classifier, then BM25 + FAISS +
  topical search and pushes verse suggestions to the operator queue.
  Text shape expected downstream is plain words: `normalize_text`
  and `tokenize` (`core/text_utils.py:32,45`) lowercase, strip
  punctuation and stem, so casing and punctuation differences
  between engines do not change search behaviour.
- **Fallback today**: if Whisper fails to load, the Vosk thread
  (`_vosk_thread_target`, `stt_inference.py:158`) streams with
  `KaldiRecognizer` at 16 kHz. There is no config switch for the
  primary engine today: `config_schema.py:23` has `stt_primary`
  naming the Whisper model id (`tiny.en`), but `_load_whisper`
  hardcodes the id and backend.

So the live path is already batch-shaped: 1-second accumulated
batches through one `transcribe(array)` call, exactly the shape a
Parakeet session `run(array)` takes. No interface change is forced
by streaming: today's primary path has no streaming, and the
streaming consumer (Vosk) is only the fallback.

## 2. What runtime this GGUF actually requires

Verified, not assumed:

- The file is already in production use in
  `video-editing/video_cutter/transcribe.py:147-194`: a
  `ParakeetModel` adapter over **transcribe.cpp**, imported as the
  PyPI package `transcribe-cpp==0.6.0` (`transcribe_cpp` bindings;
  `video_cutter/requirements.txt:2`). Its docstring (lines 3-5)
  names the model: NVIDIA Parakeet Unified EN 0.6B RNN-T, Q8_0 GGUF,
  run through transcribe.cpp. faster-whisper/CTranslate2 and
  whisper.cpp cannot load it; transcribe.cpp is a GGML-family
  runtime with its own Parakeet encoder/RNN-T implementation.
- Backends in the installed 0.6.0 wheel on this machine: Vulkan
  (Intel UHD 630 and NVIDIA GTX 1650 detected), CPU, and CUDA via
  the `transcribe-cpp[cu12]` extra. `Model(path, backend="auto")`
  picked the GTX 1650 here. There is no CUDA requirement like
  Faster Whisper's: CPU and Vulkan both run it, which also removes
  the CUDA-Toolkit hard dependency `_load_whisper` encodes today.
- API shape: `tc.Model(path).session().run(pcm_float32_ndarray,
  timestamps="token")` returns text plus word/token rows
  (`video_cutter/transcribe.py:229`). The same package also exposes
  a true streaming API (`Session.stream()` with `Stream.feed()`,
  `snapshot()`, `finalize()`), and this model advertises
  `supports_streaming = True` (probe below). AN10's live loop does
  not need it in this task because today's Whisper path is batch
  per accumulated second; streaming is recorded as an option, not
  built now.

## 3. Model facts (probed in isolation, 2026-12-25)

- File: `parakeet-unified-en-0.6b-Q8_0.gguf`, **731,357,568 bytes**
  (698 MiB), currently at
  `video-editing/video_cutter/models/`. RhemaCast keeps runtime
  models in repo-root `models/` (gitignored, `.gitignore:44`):
  `vosk-model-small-en-us/` and `all-MiniLM-L6-v2/` live there;
  Faster Whisper's `tiny.en` is instead resolved from the
  HuggingFace cache. STT1 copies the GGUF into `models/` following
  the Vosk/MiniLM convention; it is never committed.
- `Model.arch = "parakeet"`, `variant = "unified-en-0.6b"`.
  Capabilities: `languages = ('en',)`, `native_sample_rate = 16000`,
  `supports_streaming = True`, `supports_language_detect = False`,
  `supports_translate = False`, `max_audio_ms = 0`,
  `max_timestamp_kind = token`.
- Input: 16 kHz mono float32 samples in [-1, 1] (the adapter in
  video_cutter enforces 16 kHz; multi-channel WAV is downmixed by
  mean there). RhemaCast capture is already 16 kHz mono float32, so
  no resampling sits between capture and engine.
- Output: punctuated, capitalised English text (the model's
  built-in punctuation/casing), word rows with millisecond
  timestamps and weakest-token probabilities when
  `timestamps="token"`. Greedy RNN-T decoding: no language
  parameter, no temperature fallback (video_cutter docstring,
  lines 155-157), so Whisper-style decoder kwargs simply do not
  exist here.

## 4. "Unified English" vs what tiny.en outputs today

Unified EN is NVIDIA's single English Parakeet build covering
multiple English varieties/accents in one model, with punctuation,
casing and inverse text normalization built into its output.
Verified empirically on this machine against the incumbent:

- Counting clip (6.4 s): Parakeet `One, two, three, four, five.`
  in 0.29 s (Vulkan GTX 1650, session run incl. decode) vs Faster
  Whisper tiny.en ` One, two, three, four, five.` in 0.24 s.
  Identical words, punctuation and casing; small numerals stayed
  spelled out.
- RhemaCast's own mic recording slice (20 s,
  `data/recordings/recording_2026-07-25_06-57-57.wav` at 40 s):
  both engines transcribed the same speech with only minor word
  differences (for example "This is the filling station." vs
  "filling station that's", "any spills" vs "these spills") and
  equivalent punctuation. Parakeet 0.45 s vs Whisper 0.70 s for
  the 20 s slice, decode included, both on the GTX 1650.
- Streaming probe on the counting clip: feeding 1 s chunks to
  `Session.stream()` and snapshotting gave `One, two, three, four`
  before finalize and the full `One, two, three, four, five`
  after, i.e. the runtime's streaming path works on this file.

Downstream impact is nil by construction: search and intent
handling lowercase and strip punctuation (`text_utils.py:32`), and
the transcript panel shows whatever words arrive. The visible
change for the operator is accuracy on accented speech (this
model's purpose) at similar latency, not format.

## 5. Verdict and plan

Viable, with the adapter shape video_cutter already proves in
production. STT1 will:

1. Add `transcribe-cpp==0.6.0` to `requirements.txt` (the version
   video_cutter pins and runs) and copy the GGUF to `models/`
   (gitignored; setup step documented, file never committed).
2. Add a Parakeet adapter behind the same
   `transcribe(array) -> (segments, info)` shape
   `_stt_thread_target` consumes, selected by a new
   `stt_primary` config value (the key already exists naming the
   Whisper id), keeping the Faster Whisper path intact as the
   documented fallback behind the other value. Whether the
   fallback stays long-term is Kosher's call (KOSHER_DECIDES).
3. Prove transcription on fixed clips through the app's own
   interface, compare against the Whisper path on the same
   clips, and add automated tests for the Parakeet path, the
   Whisper fallback path, and the queue-B integration point.

No blocker found. The one genuine shape difference from Whisper
is decoder control (greedy RNN-T: no language, beam or
temperature options), which the current call site does not use:
`whisper_model.transcribe(audio_array)` passes no kwargs today.

## 6. Item 1 done: dependency and model placement

- Dependency: `transcribe-cpp==0.6.0` added to `requirements.txt`
  (the version video_cutter pins; its native wheel pulls
  `transcribe-cpp-native` with the ggml Vulkan/CPU backends).
  Installed into RhemaCast's venv from the local pip cache, no
  network needed.
- Model: copied to `models/parakeet-unified-en-0.6b-Q8_0.gguf`
  (731,357,568 bytes on disk, same byte size as the source),
  following the existing `models/` convention for Vosk and
  MiniLM. The directory is gitignored (`.gitignore:44`), so the
  file is a local runtime asset, not a repository artifact: a
  fresh setup copies the GGUF into `models/` by hand, exactly as
  the Vosk and MiniLM folders got there. This differs from
  Faster Whisper, whose `tiny.en` resolves from the HuggingFace
  cache instead of a repo-local file.
- Isolation proof (RhemaCast venv, standalone script, before any
  app integration): model loads, reports `arch: parakeet`,
  `variant: unified-en-0.6b`, backend `Vulkan1` (GTX 1650),
  languages `('en',)`, native sample rate 16000, streaming
  supported; transcribes the counting clip as
  `One, two, three, four, five.`

## 7. Items 2 to 4 done: swap, proof, tests

- **Swap (item 2)**: `core/parakeet_stt.py` adapts the GGUF to the
  faster-whisper shape (`transcribe(audio) -> (segments, info)`);
  `ModelManager._load_primary_stt()` selects by the new
  `models.stt_engine` config key (default `parakeet`, absent key
  included), chaining parakeet -> whisper -> vosk on failure.
  Faster Whisper's path is untouched behind `"whisper"`. The STT
  loop consumes `primary_stt_model` and no longer names an engine.
- **Proof (item 3)**, same clips through both engines:
  counting clip (6.4 s): Parakeet `One, two, three, four, five.`
  0.29 s vs Whisper tiny.en identical text 0.24 s (GTX 1650).
  RhemaCast mic recording, 20 s slice: both engines agree bar
  minor words ("This is the filling station." vs "filling
  station that's"; "any spills" vs "these spills"); Parakeet
  0.45 s vs Whisper 0.70 s. Simulated live chunks through
  `Session.stream()`: first text appeared after feeding 3 s of
  audio (snapshot `See if the whole`), finalised text matched
  the batch output. The adapter's batch path is what the live
  loop uses (1 s accumulated batches, as Whisper did); true
  streaming remains available in the runtime if a later task
  wants partial hypotheses.
- **Environment caveat found while measuring**: mid-session the
  GTX 1650 became unreachable (`nvidia-smi`: NVML
  driver/library version mismatch after a system update; ggml
  then enumerates only the Intel UHD 630). On the Intel iGPU
  Parakeet still runs at roughly 4x realtime (20 s slice in
  about 5 s, counting clip 6.4 s in about 2.4 s), so the live
  1 s batch loop stays sustainable, but GPU timings above are
  from before the mismatch. The adapter picks a discrete GPU
  device explicitly when one is present, because `backend="auto"`
  ranking flipped between the two Vulkan devices across
  processes here. Reboot/driver repair restores the fast path;
  nothing in STT1 depends on it.
- **Tests (item 4)**: `tests/test_stt1_parakeet.py` covers the
  adapter against a fake backend, the real model on the fixed
  counting clip (`tests/fixtures/stt_counting_16k.wav`, expected
  `one two three four five` after case/punctuation
  normalisation), engine selection and the Whisper fallback in
  ModelManager, and the real `_stt_thread_target` publishing to
  `queue_b`. The Whisper fallback path itself is covered by the
  pre-existing `tests/test_phase4_stt.py`.

## 8. Windows target check (2026-12-28)

RhemaCast's Windows target runs Python 3.12.3
(`windows_update/docs/CHECKLIST.md:123`). Verified for that
platform by downloading the exact wheels pip would resolve there
(`--platform win_amd64 --python-version 3.12`):

- `transcribe-cpp==0.6.0` (pure Python) and
  `transcribe-cpp-native==0.6.0` (`py3-none-win_amd64`, 18.3 MB)
  both exist. The native wheel ships ggml CPU backends (x64 and
  several microarchitectures) plus `ggml-vulkan.dll`. So Parakeet
  runs on Windows over Vulkan or CPU out of the box.
- The `cu12` extra (`transcribe-cpp-native-cu12`) has **no**
  win_amd64 wheel: there is no CUDA Parakeet path on Windows via
  this package today. CPU and Vulkan are the Windows options.
  The base pin in `requirements.txt` deliberately does not take
  the extra, so `pip install -r requirements.txt` resolves
  correctly on both platforms.
- If Parakeet fails to load on a Windows machine anyway (no
  suitable Vulkan driver, missing model file), the STT1 chain
  falls back to Faster Whisper, then Vosk, exactly as a load
  failure on Linux does. Nothing in the adapter is POSIX-only:
  paths go through `pathlib`, the one env var is read by the
  native lib.
- Not yet measured: Parakeet speed on the 1.2 GHz Windows target
  itself (no Windows hardware in this environment). CPU
  inference there may lag the 1 s batch cadence; if it does, the
  honest options are the Whisper switch value or the runtime's
  streaming API, and that decision needs the Windows machine in
  front of us, not a guess here.
