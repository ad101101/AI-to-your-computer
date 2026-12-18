"""
Steward's ears (speech-to-text) and mouth (text-to-speech). Both run on your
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
MIN_LOUD_BLOCKS = 8  # need ~0.25 s of real sound before we bother transcribing
# Things Whisper often "hears" in background noise.
HALLUCINATIONS = {"", "you", "thank you", "thanks for watching", "thank you for watching",
                  "bye", "okay", "so", "um", "uh", "hmm", "story", "don't worry"}


# ================================================================= KEYBOARD ===
# In voice mode you can also press Enter to type a question instead of saying it.
# Keys pressed while Steward is talking or thinking are thrown away.

class Keyboard:
    def __init__(self):
        import sys
        self.sys = sys
        self.windows = platform.system() == "Windows"
        self.ok = self.windows or sys.stdin.isatty()
        self.buffer = ""

    def enter_pressed(self):
        """None if Enter hasn't been pressed. Otherwise the text typed before it ("" if none).
        Never waits."""
        if not self.ok:
            return None
        if self.windows:
            import msvcrt
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n"):
                    text, self.buffer = self.buffer, ""
                    print()
                    return text.strip()
                if ch == "\b":
                    if self.buffer:
                        self.buffer = self.buffer[:-1]
                        print("\b \b", end="", flush=True)
                elif ch in ("\x00", "\xe0"):
                    msvcrt.getwch()  # arrow/function keys come as two characters; skip them
                elif ch.isprintable():
                    if not self.buffer:
                        print("Typing: ", end="", flush=True)
                    self.buffer += ch
                    print(ch, end="", flush=True)
            return None
        import select
        ready, _, _ = select.select([self.sys.stdin], [], [], 0)
        if ready:
            return self.sys.stdin.readline().strip()  # the terminal hands us the line on Enter
        return None

    def flush(self):
        """Throw away anything typed so far."""
        if not self.ok:
            return
        try:
            self.buffer = ""
            if self.windows:
                import msvcrt
                while msvcrt.kbhit():
                    msvcrt.getwch()
            else:
                import termios
                termios.tcflush(self.sys.stdin, termios.TCIFLUSH)
        except Exception:
            pass


KEYBOARD = Keyboard()


def read_typed(prompt="Type: ") -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


# ===================================================================== EARS ===

class Ears:
    """Listens on the microphone and turns speech into text with Whisper."""

    last_typed = False

    def __init__(self):
        import numpy as np
        import sounddevice as sd
        from faster_whisper import WhisperModel

        self.np, self.sd = np, sd
        print(f"[ears] Loading Whisper '{config.WHISPER_MODEL}' (the first time, this downloads about 150 MB and can take a few minutes)...")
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
        loud_run, silent_blocks, started, loud_total = 0, 0, False, 0
        KEYBOARD.flush()  # ignore keys pressed while Steward was talking or thinking
        start_time = time.time()
        with self.sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                 blocksize=BLOCK, callback=callback):
            while True:
                if safety.PANIC.is_set():
                    return None
                typed = KEYBOARD.enter_pressed()
                if typed is not None:
                    return typed  # a string: what was typed ("" if just Enter)
                if KEYBOARD.buffer:
                    # You're typing: ignore the mic (key clicks sound like speech) and
                    # wait for Enter, however long you take.
                    started, chunks, preroll, loud_run, loud_total = False, [], [], 0, 0
                    while not q.empty():
                        q.get_nowait()
                    time.sleep(0.05)
                    continue
                try:
                    block = q.get(timeout=0.1)
                except queue.Empty:
                    continue
                loud = float(np.sqrt(np.mean(block ** 2))) > self.threshold
                if not started:
                    preroll = (preroll + [block])[-10:]  # keep ~300 ms before speech starts
                    loud_run = loud_run + 1 if loud else 0
                    if loud_run >= 3:
                        started, chunks, loud_total = True, list(preroll), loud_run
                    elif timeout is not None and time.time() - start_time > timeout:
                        return None
                    continue
                chunks.append(block)
                loud_total += loud
                silent_blocks = 0 if loud else silent_blocks + 1
                if silent_blocks > 27 or len(chunks) * BLOCK / SAMPLE_RATE > max_seconds:
                    if loud_total < MIN_LOUD_BLOCKS:
                        # Just a click, bump or cough: not worth asking Whisper about.
                        started, chunks, preroll, loud_run, silent_blocks, loud_total = False, [], [], 0, 0, 0
                        continue
                    return np.concatenate(chunks)

    def listen(self, timeout=None) -> str:
        self.last_typed = False
        audio = self._record_utterance(timeout=timeout)
        if isinstance(audio, str):  # Enter was pressed: type instead of talking
            self.last_typed = True
            text = audio or read_typed("Type your question (Enter to send): ")
            KEYBOARD.flush()
            return text
        if audio is None:
            return ""
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1,
                                            condition_on_previous_text=False,
                                            without_timestamps=True)
        # Whisper "hears" words in noise. Keep only parts it is fairly sure are speech.
        kept = [s.text for s in segments
                if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0]
        text = " ".join(kept).strip()
        if text.lower().strip(" .!?,") in HALLUCINATIONS:
            text = ""
        if text:
            print(f"You: {text}")
        return text


class TypedEars:
    """Keyboard instead of microphone: handy for testing (python steward.py --text)."""

    last_typed = True

    def listen(self, timeout=None) -> str:
        try:
            return input("You: ").strip()
        except EOFError:
            return "goodbye"


# ==================================================================== MOUTH ===

class Mouth:
    """Speaks Steward's replies.

    First choice: edge-tts, Microsoft's natural online voices (free, no key).
    Backup: your computer's built-in voice, used automatically when you're
    offline or edge-tts fails.
    """

    def __init__(self, silent=False):
        self.silent = silent
        self.system = platform.system()
        self.mac_voice = None
        self.engine = None
        self.edge_ok = config.VOICE_ENGINE == "edge"
        self.edge_failures = 0
        if silent:
            return
        if self.edge_ok:
            try:
                import edge_tts  # noqa: F401
                import miniaudio  # noqa: F401
                import sounddevice  # noqa: F401
                print(f"[mouth] Using edge-tts voice {config.EDGE_VOICE} (system voice as backup).")
            except ImportError as e:
                print(f"[mouth] edge-tts not installed ({e}); using the system voice.")
                self.edge_ok = False
        try:
            self._init_system_voice()
        except Exception as e:
            print(f"[mouth] System voice not available ({e}).")

    # ---- backup: the computer's own voice ----
    def _init_system_voice(self):
        if self.system == "Darwin" and shutil.which("say"):
            # Mac's own `say` command is more reliable than pyttsx3 there. "Daniel" is British.
            voices = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
            self.mac_voice = next((v for v in ("Daniel", "Arthur", "Oliver") if re.search(rf"^{v}\b", voices, re.M)), "")
            return
        import pyttsx3
        self.engine = pyttsx3.init()
        self.engine.setProperty("rate", config.SPEAKING_RATE)
        for v in self.engine.getProperty("voices"):
            desc = f"{v.id} {v.name} {getattr(v, 'languages', '')}".lower()
            if any(k in desc for k in ("en-gb", "en_gb", "george", "hazel", "united kingdom", "british")):
                self.engine.setProperty("voice", v.id)
                break

    def _system_say(self, text: str):
        # Speak sentence by sentence so the panic stop can cut in between.
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if safety.PANIC.is_set():
                return
            if self.mac_voice is not None:
                cmd = ["say", "-r", str(config.SPEAKING_RATE)] + (["-v", self.mac_voice] if self.mac_voice else [])
                proc = subprocess.Popen(cmd + [sentence])
                while proc.poll() is None:
                    if safety.PANIC.is_set():
                        proc.terminate()
                        return
                    time.sleep(0.05)
            elif self.engine is not None:
                self.engine.say(sentence)
                self.engine.runAndWait()

    # ---- first choice: edge-tts ----
    def _edge_say(self, text: str):
        import edge_tts
        import miniaudio
        import numpy as np
        import sounddevice as sd

        # 1. Ask Microsoft's service for the speech as an MP3.
        tts = edge_tts.Communicate(text, config.EDGE_VOICE, rate=config.EDGE_RATE, pitch=config.EDGE_PITCH)
        mp3 = b"".join(chunk["data"] for chunk in tts.stream_sync() if chunk["type"] == "audio")
        if not mp3:
            raise RuntimeError("edge-tts returned no audio")
        # 2. Turn the MP3 into raw sound samples.
        rate = 24000
        decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=rate)
        samples = np.frombuffer(decoded.samples, dtype=np.int16)
        # 3. Play it, checking the panic stop every 50 ms.
        sd.play(samples, rate)
        end = time.time() + len(samples) / rate + 0.3
        while time.time() < end:
            if safety.PANIC.is_set():
                sd.stop()
                return
            time.sleep(0.05)
        sd.wait()

    def say(self, text: str):
        print(f"Steward: {text}")
        if self.silent or not text or safety.PANIC.is_set():
            return
        if self.edge_ok:
            try:
                self._edge_say(text)
                self.edge_failures = 0
                return
            except Exception as e:
                self.edge_failures += 1
                print(f"[mouth] edge-tts failed ({type(e).__name__}: {e}); using the system voice.")
                if self.edge_failures >= 3:
                    print("[mouth] edge-tts keeps failing, sticking with the system voice for now.")
                    self.edge_ok = False
        self._system_say(text)
