#!/usr/bin/env python3
"""Speak the text on standard input into a WAV file with local Kokoro Heart. Downloads nothing.

Usage: kokoro_say.py MODEL_FOLDER OUTPUT.wav
"""
import os
import sys
import wave


def main(folder, out):
    model = os.path.join(folder, "kokoro-v1.0.onnx")
    voices = os.path.join(folder, "voices-v1.0.bin")
    if not (os.path.isfile(model) and os.path.isfile(voices)):
        sys.exit("Kokoro files not found. Supply kokoro-v1.0.onnx and voices-v1.0.bin yourself.")
    import numpy
    from kokoro_onnx import Kokoro

    text = sys.stdin.buffer.read().decode("utf-8", "replace")
    samples, rate = Kokoro(model, voices).create(text, voice="af_heart", speed=1.0, lang="en-us")
    pcm = (numpy.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(out, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(pcm.tobytes())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
