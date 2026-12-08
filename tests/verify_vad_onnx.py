import numpy as np
import sys
import os

# Add app to path to allow importing app modules
sys.path.append(os.getcwd())

def test_vad():
    print("Testing VADSegmenter with silero-vad ONNX...")
    
    try:
        from app.services.asr.vad import VADSegmenter
        print("[OK] Successfully imported VADSegmenter")
    except ImportError as e:
        print(f"[FAIL] Failed to import VADSegmenter: {e}")
        print("Please ensure 'silero-vad' is installed: pip install silero-vad")
        return

    try:
        # Initialize
        vad = VADSegmenter()
        print("[OK] Successfully initialized VADSegmenter")
    except Exception as e:
        if "silero_vad library not found" in str(e):
             print(f"[FAIL] {e}")
             return
        print(f"[FAIL] Failed to initialize VADSegmenter: {e}")
        return

    # Create synthetic audio: 3 seconds, silence -> noise(speech) -> silence
    sr = 16000
    duration = 3
    audio = np.zeros(int(sr * duration), dtype=np.float32)
    
    # Add "speech" (random noise) between 1.0 and 2.0 seconds
    # Amplitude needs to be significant for VAD to detect
    start_speech = int(1.0 * sr)
    end_speech = int(2.0 * sr)
    audio[start_speech:end_speech] = np.random.uniform(-0.5, 0.5, end_speech - start_speech).astype(np.float32)

    print("Running VAD on synthetic audio (Silence -> Speech -> Silence)...")
    try:
        segments = vad.get_speech_timestamps(audio, sample_rate=sr)
        print(f"Detected segments: {segments}")
        
        if len(segments) > 0:
            # Check if segment is roughly correct
            seg = segments[0]
            # Convert samples to seconds
            start_sec = seg['start'] / sr
            end_sec = seg['end'] / sr
            print(f"Segment detected from {start_sec:.2f}s to {end_sec:.2f}s")
            
            if 0.9 <= start_sec <= 1.1 and 1.9 <= end_sec <= 2.1:
                print("[PASS] VAD detected speech correctly.")
            else:
                print("[WARN] VAD detected speech but timing is slightly off (expected 1.0-2.0). This might be due to padding/thresholds.")
        else:
            print("[FAIL] No speech detected.")
            
    except Exception as e:
        print(f"[FAIL] Error during processing: {e}")

if __name__ == "__main__":
    test_vad()
