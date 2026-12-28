import time
import queue
import logging
import threading
import collections
import numpy as np

from core.queues import audio_buffer, queue_a, queue_b, db_write_queue, transcript_ui_queue
from core.audio_capture import capture_paused, silence_detected
from core.errors import ComputeFailure
from core.service_manager import manager, service_active, compute_failure
from core.model_manager import model_manager

logger = logging.getLogger(__name__)

# Internal state
_stt_running = threading.Event()
_last_processed_time = 0.0
_stt_lock = threading.Lock()
sequence_counter = 0
session_id = time.strftime("%Y-%m-%d_%H-%M")

def _notify_model(model_name: str):
    """Push a model switch notification to the UI transcript panel."""
    try:
        transcript_ui_queue.put_nowait(f"[MODEL:{model_name}]")
    except queue.Full:
        pass

def _stt_thread_target():
    """Primary STT Inference Loop (Thread 2) using the configured engine.

    STT1: the engine is whatever ModelManager loaded as primary
    (Parakeet by default, Faster Whisper when configured); this loop
    only knows the transcribe(audio) -> (segments, info) shape.
    """
    global _last_processed_time, sequence_counter
    try:
        engine_name = ("parakeet"
                       if model_manager.stt_mode == "parakeet_primary"
                       else "whisper")
        logger.info(f"Starting STT Inference (Thread 2) with {engine_name}")
        _notify_model(engine_name)

        with _stt_lock:
            _last_processed_time = time.time()

        stt_engine = (getattr(model_manager, "primary_stt_model", None)
                      or model_manager.whisper_model)
        if stt_engine is None:
            logger.warning("STT: primary engine is None at thread start — not loaded?")
        else:
            logger.info(f"STT: primary engine loaded, type={type(stt_engine).__name__}")
        
        word_buffer = []
        trigger_buffer = collections.deque(maxlen=50)
        wait_state = False
        
        # Audio accumulation buffer (collect chunks to form a longer segment)
        pcm_accumulator = []
        accumulated_chunk_ids = []
        
        while _stt_running.is_set() and service_active.is_set() and not compute_failure.is_set():
            try:
                chunk_id, pcm_data = audio_buffer.pull(block=True, timeout=0.1)
                pcm_accumulator.append(pcm_data)
                accumulated_chunk_ids.append(chunk_id)
                
                with _stt_lock:
                    _last_processed_time = time.time()
                manager.heartbeat("T2")
                
                # Diagnostic: log first few chunks
                if len(pcm_accumulator) <= 3:
                    logger.info(f"STT chunk received: type={type(pcm_data).__name__}, shape={pcm_data.shape if hasattr(pcm_data, 'shape') else 'N/A'}")
                
                # If we have 1 second of audio (10 chunks of 100ms) or silence is detected
                if len(pcm_accumulator) >= 10 or silence_detected.is_set():
                    text_found = False
                    
                    # Transcribe
                    if not stt_engine:
                        logger.warning("STT: primary engine is None — discarding audio, cannot transcribe")
                    else:
                        # Process audio
                        audio_array = np.concatenate(pcm_accumulator).flatten()

                        segments, _ = stt_engine.transcribe(audio_array)
                        
                        for segment in segments:
                            words = segment.text.strip().split()
                            if not words: continue
                            text_found = True
                            
                            word_buffer.extend(words)
                            trigger_buffer.extend(words)
                            
                            # Wait state logic
                            if wait_state:
                                prior = list(trigger_buffer)[-15:]
                                wait_state = False
                            
                            # Sliding window logic
                            while len(word_buffer) >= 15:
                                chunk_words = word_buffer[:15]
                                payload = {
                                    "session_id": session_id,
                                    "sequence_id": sequence_counter,
                                    "timestamp_ms": int(time.time() * 1000),
                                    "text_chunk": " ".join(chunk_words),
                                    "word_count": len(chunk_words)
                                }
                                sequence_counter += 1
                                queue_b.put(payload)
                                
                                # Log to DB Write Queue
                                db_write_queue.put({"type": "raw_stt", "payload": payload})
                                
                                # Push to UI transcript stream
                                try:
                                    transcript_ui_queue.put_nowait(" ".join(chunk_words))
                                except queue.Full:
                                    pass
                                
                                # Retain last 6 words (overlap), drop oldest 9
                                word_buffer = word_buffer[9:]
                    
                    # TTL Override (silence flush)
                    if silence_detected.is_set() and len(word_buffer) > 0:
                        payload = {
                            "session_id": session_id,
                            "sequence_id": sequence_counter,
                            "timestamp_ms": int(time.time() * 1000),
                            "text_chunk": " ".join(word_buffer),
                            "word_count": len(word_buffer)
                        }
                        sequence_counter += 1
                        queue_b.put(payload)
                        db_write_queue.put({"type": "raw_stt", "payload": payload})
                        try:
                            transcript_ui_queue.put_nowait(" ".join(word_buffer))
                        except queue.Full:
                            pass
                        word_buffer.clear()
                        silence_detected.clear()
                    
                    # Ack all processed chunks
                    for cid in accumulated_chunk_ids:
                        audio_buffer.ack(cid)
                    
                    # Diagnostic: log if the engine found no text
                    if not text_found and stt_engine and len(pcm_accumulator) >= 10:
                        logger.debug(f"STT: engine returned no text for {len(pcm_accumulator)} chunks")
                    
                    pcm_accumulator.clear()
                    accumulated_chunk_ids.clear()
                    
            except queue.Empty:
                with _stt_lock:
                    _last_processed_time = time.time()
                manager.heartbeat("T2")
            except Exception as e:
                logger.error(f"STT Inference error: {e}")
    except Exception as e:
        logger.error(f"STT Inference thread CRASHED: {e}", exc_info=True)

def _vosk_thread_target():
    """Vosk Failover Thread."""
    global _last_processed_time, sequence_counter
    try:
        logger.info("Vosk fallback thread waiting in standby (0 CPU)...")
        
        # Block on the failover event flag
        compute_failure.wait()
    
        if not _stt_running.is_set() or not service_active.is_set():
            return
            
        logger.info("Vosk failover activated. Replaying unacknowledged chunks...")
        _notify_model("vosk")
        vosk_model = model_manager.vosk_model
        if not vosk_model:
            logger.critical("Vosk model not available for failover!")
            return
            
        from vosk import KaldiRecognizer
        rec = KaldiRecognizer(vosk_model, 16000)
        
        unacked = audio_buffer.get_unacked_chunks()
        
        while not queue_a.empty():
            try:
                _, pcm = queue_a.get_nowait()
                unacked.append(pcm)
                queue_a.task_done()
            except queue.Empty:
                break
                
        # Replay
        word_buffer = []
        
        for pcm_data in unacked:
            # Convert float32 to int16 for Vosk
            int16_data = (pcm_data * 32767).astype(np.int16).tobytes()
            if rec.AcceptWaveform(int16_data):
                res = rec.Result()
                import json
                text = json.loads(res).get("text", "")
                if text:
                    words = text.split()
                    word_buffer.extend(words)
                    
                    while len(word_buffer) >= 15:
                        chunk_words = word_buffer[:15]
                        payload = {
                            "session_id": session_id,
                            "sequence_id": sequence_counter,
                            "timestamp_ms": int(time.time() * 1000),
                            "text_chunk": " ".join(chunk_words),
                            "word_count": len(chunk_words)
                        }
                        sequence_counter += 1
                        queue_b.put(payload)
                        db_write_queue.put({"type": "raw_stt", "payload": payload})
                        try:
                            transcript_ui_queue.put_nowait(" ".join(chunk_words))
                        except queue.Full:
                            pass
                        word_buffer = word_buffer[9:]
            time.sleep(0.01) # Yield
            
        # Resume live capture
        capture_paused.clear()
        logger.info("Vosk replay complete. Resuming live capture in CPU-only mode.")
        
        # Now continue loop for Vosk
        while _stt_running.is_set() and service_active.is_set():
            try:
                chunk_id, pcm_data = audio_buffer.pull(block=True, timeout=0.1)
                int16_data = (pcm_data * 32767).astype(np.int16).tobytes()
                
                if rec.AcceptWaveform(int16_data):
                    res = rec.Result()
                    import json
                    text = json.loads(res).get("text", "")
                    if text:
                        words = text.split()
                        word_buffer.extend(words)
                        
                        while len(word_buffer) >= 15:
                            chunk_words = word_buffer[:15]
                            payload = {
                                "session_id": session_id,
                                "sequence_id": sequence_counter,
                                "timestamp_ms": int(time.time() * 1000),
                                "text_chunk": " ".join(chunk_words),
                                "word_count": len(chunk_words)
                            }
                            sequence_counter += 1
                            queue_b.put(payload)
                            db_write_queue.put({"type": "raw_stt", "payload": payload})
                            try:
                                transcript_ui_queue.put_nowait(" ".join(chunk_words))
                            except queue.Full:
                                pass
                            word_buffer = word_buffer[9:]
                audio_buffer.ack(chunk_id)
            except queue.Empty:
                pass
    except Exception as e:
        logger.error(f"Vosk thread CRASHED: {e}", exc_info=True)

def _stt_watchdog_target():
    """Watchdog thread for monitoring STT compute stalls."""
    global _last_processed_time
    try:
        logger.info("Starting STT Watchdog")
        
        while _stt_running.is_set() and service_active.is_set():
            time.sleep(0.5)
            
            # If compute_failure is already set, exit watchdog
            if compute_failure.is_set():
                break
                
            with _stt_lock:
                time_since_last = time.time() - _last_processed_time
                
            if time_since_last > 2.0 and queue_a.qsize() > 0:
                logger.critical(f"STT Inference stalled for {time_since_last:.1f}s while audio is incoming!")
                _trigger_failover_sequence()
                break
    except Exception as e:
        logger.error(f"Watchdog thread CRASHED: {e}", exc_info=True)

def _trigger_failover_sequence():
    """Executes the Pause -> Replay -> Resume sequence for Vosk fallback."""
    logger.warning("Initiating STT Failover Sequence...")
    capture_paused.set()
    logger.info("Live audio capture paused.")
    compute_failure.set() # This unblocks _vosk_thread_target

def start_stt():
    """Spawns the STT loop and its watchdog."""
    from core.queues import stt_consuming

    # Wait for background STT preload to finish (if still loading)
    if hasattr(model_manager, '_stt_ready') and not model_manager._stt_ready.is_set():
        logger.info("Waiting for STT models to finish loading...")
        model_manager.wait_for_stt(timeout=30)

    _stt_running.set()
    stt_consuming.set()  # Signal: STT thread will consume from Queue A
    
    if model_manager.stt_mode == "vosk_primary":
        # Start Vosk thread as primary
        compute_failure.set() # Instant unblock
        t_main = threading.Thread(target=_vosk_thread_target, name="STT-Vosk-Primary", daemon=True)
        t_main.start()
        return t_main, None
    else:
        t_main = threading.Thread(target=_stt_thread_target, name="STT-Inference", daemon=True)
        t_watch = threading.Thread(target=_stt_watchdog_target, name="STT-Watchdog", daemon=True)
        t_vosk = threading.Thread(target=_vosk_thread_target, name="STT-Vosk-Failover", daemon=True)
        
        t_main.start()
        t_watch.start()
        t_vosk.start()
        return t_main, t_watch

def stop_stt():
    """Gracefully stops STT threads."""
    from core.queues import stt_consuming
    _stt_running.clear()
    stt_consuming.clear()  # Signal: STT thread no longer consuming from Queue A
    compute_failure.set() # Ensure vosk thread unblocks and exits
