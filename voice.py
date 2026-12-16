"""
Alfred's ears (speech-to-text) and mouth (text-to-speech). Both run on your
computer for free: Whisper for listening, your system voice for speaking.
"""
import platform
import queue
import re
import shutil
import subprocess
import time

import config
import safety

SAMPLE_RATE = 16000
BLOCK = 480  # 30 ms of audio per block


# ===================================================================== EARS ===

class Ears:
    """Listens on the microphone and turns speech into text with Whisper."""

    def __init__(self):
        import numpy as np
        import sounddevice as sd
        from faster_whisper import WhisperModel

        self.np, self.sd = np, sd
        print(f"[ears] Loading Whisper '{config.WHISPER_MODEL}' (the first run downloads it, ~150 MB)...")
        self.model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
        self.threshold = self._calibrate()

    def _calibrate(self) -> float:
        print("[ears] Measuring room noise, stay quiet for a second...")
        audio = self.sd.rec(int(SAMPLE_RATE * 1.0), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
        self.sd.wait()
        noise = float(self.np.sqrt(self.np.mean(audio ** 2)))
        threshold = max(noise * config.SPEECH_SENSITIVITY, 0.01)
        print(f"[ears] Ready (noise {noise:.4f}, speech threshold {threshold:.4f}).")
        return threshold

    def _record_utterance(self, timeout=None, max_seconds=15.0):
        """Wait for speech, record until ~0.8 s of silence. Returns audio, or None on timeout."""
        np = self.np
        q = queue.Queue()

        def callback(indata, frames, t, status):
            q.put(indata[:, 0].copy())

        preroll, chunks = [], []
        loud_run, silent_blocks, started = 0, 0, False
        start_time = time.time()
        with self.sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                 blocksize=BLOCK, callback=callback):
            while True:
                if safety.PANIC.is_set():
                    return None
                try:
                    block = q.get(timeout=0.5)
                except queue.Empty:
                    continue
                loud = float(np.sqrt(np.mean(block ** 2))) > self.threshold
                if not started:
                    preroll = (preroll + [block])[-10:]  # keep ~300 ms before speech starts
                    loud_run = loud_run + 1 if loud else 0
                    if loud_run >= 3:
                        started, chunks = True, list(preroll)
                    elif timeout is not None and time.time() - start_time > timeout:
                        return None
                    continue
                chunks.append(block)
                silent_blocks = 0 if loud else silent_blocks + 1
                if silent_blocks > 27 or len(chunks) * BLOCK / SAMPLE_RATE > max_seconds:
                    return np.concatenate(chunks)

    def listen(self, timeout=None) -> str:
        audio = self._record_utterance(timeout=timeout)
        if audio is None:
            return ""
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1)
        text = " ".join(s.text for s in segments).strip()
        if text:
            print(f"You: {text}")
        return text


class TypedEars:
    """Keyboard instead of microphone: handy for testing (python alfred.py --text)."""

    def listen(self, timeout=None) -> str:
        try:
            return input("You: ").strip()
        except EOFError:
            return "goodbye"


# ==================================================================== MOUTH ===

class Mouth:
    """Speaks with a built-in system voice. Picks a British one if available."""

    def __init__(self, silent=False):
        self.silent = silent
        self.system = platform.system()
        self.mac_voice = None
        self.engine = None
        if silent:
            return
        if self.system == "Darwin" and shutil.which("say"):
            # Mac's own `say` command is more reliable than pyttsx3 there. "Daniel" is British.
            voices = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
            self.mac_voice = next((v for v in ("Daniel", "Arthur", "Oliver") if re.search(rf"^{v}\b", voices, re.M)), None)
        else:
            import pyttsx3
            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", config.SPEAKING_RATE)
            for v in self.engine.getProperty("voices"):
                desc = f"{v.id} {v.name} {getattr(v, 'languages', '')}".lower()
                if any(k in desc for k in ("en-gb", "en_gb", "george", "hazel", "united kingdom", "british")):
                    self.engine.setProperty("voice", v.id)
                    break

    def say(self, text: str):
        print(f"Alfred: {text}")
        if self.silent or not text:
            return
        # Speak sentence by sentence so the panic stop can cut in between.
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if safety.PANIC.is_set():
                return
            if self.mac_voice is not None or self.engine is None:
                cmd = ["say", "-r", str(config.SPEAKING_RATE)] + (["-v", self.mac_voice] if self.mac_voice else [])
                proc = subprocess.Popen(cmd + [sentence])
                while proc.poll() is None:
                    if safety.PANIC.is_set():
                        proc.terminate()
                        return
                    time.sleep(0.05)
            else:
                self.engine.say(sentence)
                self.engine.runAndWait()
