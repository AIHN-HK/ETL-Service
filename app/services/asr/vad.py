"""Silero VAD implementation for semantic audio chunking using ONNX Runtime directly."""
import os
import warnings
from pathlib import Path
from typing import List, Optional, Tuple, Dict
import numpy as np
import onnxruntime as ort

from app.core.config import settings
from app.core.logging import logger

# Suppress ONNX Runtime warnings about unused initializers
ort.set_default_logger_severity(3)  # ERROR level only
warnings.filterwarnings("ignore", message=".*Removing initializer.*")


class OnnxWrapper:
    """Wrapper for ONNX Runtime session to handle model execution."""
    
    def __init__(self, path: str, force_onnx_cpu: bool = False):
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1

        if force_onnx_cpu and 'CPUExecutionProvider' in ort.get_available_providers():
            self.session = ort.InferenceSession(path, providers=['CPUExecutionProvider'], sess_options=opts)
        else:
            self.session = ort.InferenceSession(path, sess_options=opts)

        self.reset_states()
        self.sample_rates = [8000, 16000]
        
        # Check support based on filename (rough heuristic from sample)
        if '16k' in str(path):
            warnings.warn('This model supports only 16000 sampling rate!')
            self.sample_rates = [16000]

    def _validate_input(self, x: np.ndarray, sr: int) -> Tuple[np.ndarray, int]:
        if x.ndim == 1:
            x = np.expand_dims(x, axis=0)
        if x.ndim > 2:
            raise ValueError(f"Too many dimensions for input audio chunk: {x.ndim}")

        if sr != 16000 and (sr % 16000 == 0):
            step = sr // 16000
            x = x[:, ::step]
            sr = 16000

        if sr not in self.sample_rates:
            raise ValueError(f"Supported sampling rates: {self.sample_rates} (or multiple of 16000)")
        if sr / x.shape[1] > 31.25:
            raise ValueError("Input audio chunk is too short")

        return x, sr

    def reset_states(self, batch_size: int = 1):
        self._state = np.zeros((2, batch_size, 128), dtype=np.float32)
        self._context = None
        self._last_sr = 0
        self._last_batch_size = 0

    def __call__(self, x: np.ndarray, sr: int) -> np.ndarray:
        x, sr = self._validate_input(x, sr)
        num_samples = 512 if sr == 16000 else 256

        if x.shape[-1] != num_samples:
            raise ValueError(f"Provided number of samples is {x.shape[-1]} (Supported: 256 for 8kHz, 512 for 16kHz)")

        batch_size = x.shape[0]
        context_size = 64 if sr == 16000 else 32

        if self._last_sr != sr or self._last_batch_size != batch_size or self._last_batch_size == 0:
            self.reset_states(batch_size)

        # Prepare inputs for Silero VAD v5
        # Inputs: x (audio), h (hidden state), c (cell state)
        
        # Split state (2, batch, 128) -> h (2, batch, 64), c (2, batch, 64)
        if self._state.shape[2] == 128:
            h = self._state[:, :, :64]
            c = self._state[:, :, 64:]
        else:
            # Fallback initialization if state shape is unexpected
            h = np.zeros((2, batch_size, 64), dtype=np.float32)
            c = np.zeros((2, batch_size, 64), dtype=np.float32)
        
        ort_inputs = {
            'x': x.astype(np.float32),
            'h': h.astype(np.float32),
            'c': c.astype(np.float32),
        }

        outputs = self.session.run(None, ort_inputs)
        
        # Silero V5 returns: output, h, c
        if len(outputs) == 3:
            out = outputs[0]
            h_out = outputs[1]
            c_out = outputs[2]
            
            # Reconstruct state (2, batch, 128) by concatenating h and c
            self._state = np.concatenate((h_out, c_out), axis=2)
            # Remove context update
            # self._context = x[:, -context_size:] 
            self._last_sr = sr
            self._last_batch_size = batch_size
            
            return out
        
        # Fallback for V4 (2 outputs) or other variations
        if len(outputs) == 2:
            out = outputs[0]
            new_state = outputs[1]
            self._state = new_state
            # self._context = x[:, -context_size:]
            self._last_sr = sr
            self._last_batch_size = batch_size
            return out


class VADIterator:
    """Iterator to stream audio chunks and detect speech segments."""
    
    def __init__(self,
                 model,
                 threshold: float = 0.5,
                 sampling_rate: int = 16000,
                 min_silence_duration_ms: int = 100,
                 speech_pad_ms: int = 30):
        self.model = model
        self.threshold = threshold
        self.sampling_rate = sampling_rate

        if sampling_rate not in [8000, 16000]:
            raise ValueError('VADIterator supports only 8000 and 16000 Hz')

        self.min_silence_samples = int(sampling_rate * min_silence_duration_ms / 1000)
        self.speech_pad_samples = int(sampling_rate * speech_pad_ms / 1000)
        self.reset_states()

    def reset_states(self):
        self.model.reset_states()
        self.triggered = False
        self.temp_end = 0
        self.current_sample = 0

    def __call__(self, x: np.ndarray, return_seconds=False, time_resolution: int = 1) -> Optional[Dict]:
        """
        Process audio chunk.
        
        Args:
           x: Audio chunk (numpy array)
           return_seconds: Output timestamps in seconds
           
        Returns:
           Dict with 'start' or 'end' key if transition detected, else None
        """
        if not isinstance(x, np.ndarray):
            raise TypeError("Input audio must be a NumPy array")

        if x.ndim == 1:
            x = np.expand_dims(x, axis=0)
        elif x.ndim != 2:
            raise ValueError("Input must be 1D or 2D NumPy array")

        window_size_samples = x.shape[1]
        self.current_sample += window_size_samples

        speech_prob = self.model(x, self.sampling_rate).item()

        if speech_prob >= self.threshold and self.temp_end:
            self.temp_end = 0

        if speech_prob >= self.threshold and not self.triggered:
            self.triggered = True
            speech_start = max(0, self.current_sample - self.speech_pad_samples - window_size_samples)
            return {'start': int(speech_start) if not return_seconds else round(speech_start / self.sampling_rate, time_resolution)}

        if speech_prob < self.threshold - 0.15 and self.triggered:
            if not self.temp_end:
                self.temp_end = self.current_sample
            if self.current_sample - self.temp_end < self.min_silence_samples:
                return None
            else:
                speech_end = self.temp_end + self.speech_pad_samples - window_size_samples
                # Check for extremely short segments? min_speech_duration_ms usually handled elsewhere or implicitly
                self.temp_end = 0
                self.triggered = False
                return {'end': int(speech_end) if not return_seconds else round(speech_end / self.sampling_rate, time_resolution)}

        return None


class VADSegmenter:
    """
    Voice Activity Detection using Silero VAD (ONNX) - Custom Implementation.
    """
    
    def __init__(self, model_path: str = None):
        """
        Initialize VAD segmenter.
        """
        if not model_path:
            # Default location
            model_path = str(settings.BASE_DIR / "model/silero_vad.int8.onnx")
            
        logger.info(f"Loading Silero VAD model (ONNX) from: {model_path}")
        if not os.path.exists(model_path):
             # Fallback to standard onnx name if int8 not found
             fallback_path = str(settings.BASE_DIR / "model/silero_vad.onnx")
             if os.path.exists(fallback_path):
                 model_path = fallback_path
             else:
                 raise FileNotFoundError(f"VAD model not found at {model_path}")

        self.model = OnnxWrapper(model_path, force_onnx_cpu=True)
        
    def validate_audio(self, audio: np.ndarray):
        """Ensure audio is valid."""
        if audio.dtype != np.float32:
             audio = audio.astype(np.float32)
        return audio

    def get_speech_timestamps(
        self, 
        audio: np.ndarray, 
        sample_rate: int = 16000,
        threshold: float = 0.5,
        min_speech_duration_ms: int = 250,
        min_silence_duration_ms: int = 100,
        window_size_samples: int = 512
    ) -> List[dict]:
        """
        Get timestamps of speech segments using VADIterator loop.
        
        Returns:
            List of dicts: [{'start': int, 'end': int}, ...] in samples
        """
        audio = self.validate_audio(audio)
        
        vad_iterator = VADIterator(
            self.model,
            threshold=threshold,
            sampling_rate=sample_rate,
            min_silence_duration_ms=min_silence_duration_ms,
            speech_pad_ms=30 # Default padding
        )
        
        speech_segments = []
        current_start = None
        
        # Process audio in chunks
        for i in range(0, len(audio), window_size_samples):
            chunk = audio[i: i + window_size_samples]
            if len(chunk) < window_size_samples:
                break
                
            speech_dict = vad_iterator(chunk, return_seconds=False)
            
            if speech_dict:
                if 'start' in speech_dict:
                    current_start = speech_dict['start']
                if 'end' in speech_dict:
                    if current_start is not None:
                         # Found a completed segment
                         # Check min duration
                         duration_ms = (speech_dict['end'] - current_start) / sample_rate * 1000
                         if duration_ms >= min_speech_duration_ms:
                            speech_segments.append({'start': current_start, 'end': speech_dict['end']})
                         current_start = None
        
        # Determine if we ended in speech
        if current_start is not None:
             # Just close at end of file ? Or discard? use total len
             speech_segments.append({'start': current_start, 'end': len(audio)})
             
        vad_iterator.reset_states()
        return speech_segments