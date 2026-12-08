import onnxruntime as ort
import os

model_path = "model/silero_vad.int8.onnx"
if not os.path.exists(model_path):
    print(f"Model not found: {model_path}")
    exit(1)

print(f"Inspecting: {model_path}")
sess = ort.InferenceSession(model_path)
print("Inputs:")
for i in sess.get_inputs():
    print(f"  Name: {i.name}, Shape: {i.shape}, Type: {i.type}")

model_path_full = "model/silero_vad.onnx"
if os.path.exists(model_path_full):
    print(f"\nInspecting: {model_path_full}")
    sess_full = ort.InferenceSession(model_path_full)
    print("Inputs:")
    for i in sess_full.get_inputs():
        print(f"  Name: {i.name}, Shape: {i.shape}, Type: {i.type}")
