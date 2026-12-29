"""
Steward's ears (speech-to-text) and mouth (text-to-speech).
Listening: Groq's free online Whisper large-v3 (much more accurate) when you have a
Groq key, with Whisper on your own computer as the backup. Speaking: edge-tts, with
your system voice as the backup.
"""
import collections
import concurrent.futures
import contextlib
import io
import json
import os
import platform
import queue
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave

import chat_history
import config
import countdown
import his_name
import my_name
import safety
import turn_sound
import window_link

SAMPLE_RATE = 16000
# While you dictate, in seconds:
REMIND_AFTER = 8  # silent this long: he says, once, that he's waiting for "done"
GIVE_UP_AFTER = 180  # silent this long: he takes it that you've finished
LONGEST_DICTATION = 30 * 60
BLOCK = 480  # 30 ms of audio per block
MIN_LOUD_BLOCKS = 8  # need ~0.25 s of real sound before we bother transcribing
MIN_LOUD_BLOCKS_ANSWER = 4  # after Steward asks something, ~0.12 s is enough ("Yes.")
# The quietest sound that can count as speech, even in a silent room. Quiet laptop
# microphones often stay below 0.01, so this is kept low.
MIN_SPEECH_LEVEL = 0.003
# Things Whisper often "hears" in background noise.
HALLUCINATIONS = {"", "you", "thank you", "thanks for watching", "thank you for watching",
                  "bye", "okay", "so", "um", "uh", "hmm", "story", "don't worry"}


# ================================================================= KEYBOARD ===
# In voice mode you can also press Enter to type a question instead of saying it.
# Keys pressed while Steward is talking or thinking are thrown away.

LABEL = "Typing: "


class Keyboard:
    def __init__(self):
        import sys
        self.sys = sys
        self.windows = platform.system() == "Windows"
        self.ok = self.windows or sys.stdin.isatty()
        self.buffer = ""
        self.label_shown = False  # is "Typing: " on the screen right now?

    def enter_pressed(self):
        """None if Enter hasn't been pressed. Otherwise the text typed before it ("" if none).
        Never waits."""
        if window_link.active:
            return window_link.next_typed()  # typed in Steward's window
        if not self.ok:
            return None
        if self.windows:
            import msvcrt
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n"):
                    text, self.buffer = self.buffer, ""
                    if self.label_shown:
                        print()
                    self.label_shown = False
                    return text.strip()
                if ch == "\b":
                    if self.buffer:
                        self.buffer = self.buffer[:-1]
                        print("\b \b", end="", flush=True)
                    if not self.buffer and self.label_shown:
                        # Everything was deleted: wipe the "Typing: " label too, so it isn't printed twice.
                        print("\r" + " " * len(LABEL) + "\r", end="", flush=True)
                        self.label_shown = False
                elif ch in ("\x00", "\xe0"):
                    msvcrt.getwch()  # arrow/function keys come as two characters; skip them
                elif ch.isprintable():
                    if not self.label_shown:
                        print(LABEL, end="", flush=True)
                        self.label_shown = True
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
        if window_link.active or not self.ok:  # the window keeps what you typed until he's ready for it
            return
        try:
            self.buffer = ""
            if self.label_shown:
                print()  # finish the half-typed line so the next message starts on its own line
                self.label_shown = False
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

# Set while Steward announces a timer, so the microphone doesn't take his own voice for yours.
ANNOUNCING = threading.Event()

# Set when Steward has said something, until the ding has told you that it's your turn.
YOUR_TURN = threading.Event()


def read_typed(prompt="Type: ") -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


# ===================================================================== EARS ===

class Ears:
    """Listens on the microphone and turns speech into text with Whisper."""

    last_typed = False
    interrupt = threading.Event()  # set to make a listen() in the background give up at once
    hearing = False  # True while somebody is in the middle of saying something
    in_background = False  # True while Steward is busy on the screen and only half listening
    short_ok = False  # True while waiting for an answer like "Yes.", which is a very short sound
    ding = None  # steward.py sets this to Mouth.ding
    goes_on = staticmethod(lambda text: False)  # steward.py: is this the start of a dictation? Then the microphone stays on
    live = None  # (stream, queue) while it stays on

    def __init__(self):
        import numpy as np
        import sounddevice as sd

        self.np, self.sd = np, sd
        self.threshold = self._calibrate()
        self.model = None
        self.loading = threading.Lock()
        if config.LISTEN_WITH == "auto" and os.environ.get("GROQ_API_KEY", "").strip():
            print("[ears] Listening with Groq's Whisper large-v3 (local Whisper as backup).")
            # The backup gets ready in the background, so you don't have to wait for it.
            threading.Thread(target=self._load_backup, daemon=True).start()
        else:
            self._local_whisper()

    def _local_whisper(self, what="Loading"):
        """The Whisper on this computer. Loaded once; a second caller waits for the first."""
        with self.loading:
            if self.model is None:
                print(f"[ears] {what} Whisper '{config.WHISPER_MODEL}' (the first time, this downloads about "
                      "150 MB and can take a few minutes)...")
                from faster_whisper import WhisperModel
                self.model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
            return self.model

    def _load_backup(self):
        try:
            self._local_whisper("In the background, loading the backup")
            print("[ears] The backup Whisper is ready.")
        except Exception as e:  # tried again if it's ever needed
            print(f"[ears] Couldn't load the backup Whisper ({type(e).__name__}: {e}).")

    def _calibrate(self) -> float:
        print("[ears] Measuring room noise, stay quiet for a second...")
        audio = self.sd.rec(int(SAMPLE_RATE * 1.5), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
        self.sd.wait()
        # Skip the first half second: many Windows microphones send silence while they wake up,
        # which made the room look perfectly quiet.
        audio = audio[int(SAMPLE_RATE * 0.5):]
        self.noise = float(self.np.sqrt(self.np.mean(audio ** 2)))
        # Loudness of recent quiet moments, used to keep the noise level up to date.
        blocks = audio[: len(audio) // BLOCK * BLOCK].reshape(-1, BLOCK)
        self.levels = collections.deque((float(x) for x in self.np.sqrt(self.np.mean(blocks ** 2, axis=1))),
                                        maxlen=100)
        if self.noise < 0.00005:
            self.levels.clear()  # measure again once the mic is awake
            print("[ears] The microphone was silent just now. That's fine if I answer when you speak. "
                  "If I don't hear you, check that Windows lets apps use it: Start > type 'Microphone privacy settings' > turn on 'Let desktop apps access your microphone'. "
                  "Also check the right microphone is picked in Sound settings > Input.")
        threshold = self._threshold()
        print(f"[ears] Ready (noise {self.noise:.4f}, speech threshold {threshold:.4f}).")
        return threshold

    def _threshold(self) -> float:
        """How loud a sound must be to count as speech: a bit above the room's noise."""
        return max(self.noise * config.SPEECH_SENSITIVITY, MIN_SPEECH_LEVEL)

    def _record_utterance(self, timeout=None, max_seconds=15.0):
        """Wait for speech, record until ~0.8 s of silence. Returns audio, or None on timeout."""
        try:
            return self._record(timeout, max_seconds)
        finally:
            self.hearing = False
            countdown.hide_line()

    def after_announcement(self):
        """Put back what you were typing when a timer went off."""
        if KEYBOARD.label_shown:
            print(LABEL + KEYBOARD.buffer, end="", flush=True)

    def _record(self, timeout, max_seconds):
        np = self.np
        q = queue.Queue()

        def callback(indata, frames, t, status):
            q.put(indata[:, 0].copy())

        preroll, chunks = [], []
        loud_run, silent_blocks, started, loud_total = 0, 0, False, 0
        KEYBOARD.flush()  # ignore keys pressed while Steward was talking or thinking
        self.close_live()
        start_time = time.time()
        with contextlib.ExitStack() as microphone:
            microphone.enter_context(self.sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                                         blocksize=BLOCK, callback=callback))
            while True:
                if safety.PANIC.is_set() or self.interrupt.is_set() or window_link.muted.is_set():
                    return None
                typed = KEYBOARD.enter_pressed()
                if typed is not None:
                    return typed  # a string: what was typed ("" if just Enter)
                if ANNOUNCING.is_set():
                    started, chunks, preroll, loud_run, loud_total = False, [], [], 0, 0
                    self.hearing = False
                    while not q.empty():
                        q.get_nowait()
                    start_time = time.time()
                    time.sleep(0.05)
                    continue
                if KEYBOARD.buffer:
                    # You're typing: ignore the mic (key clicks sound like speech) and
                    # wait for Enter, however long you take.
                    started, chunks, preroll, loud_run, loud_total = False, [], [], 0, 0
                    self.hearing = False
                    while not q.empty():
                        q.get_nowait()
                    time.sleep(0.05)
                    continue
                if not self.in_background:
                    countdown.show_line()  # the time left on the timers, if there are any
                try:
                    block = q.get(timeout=0.1)
                except queue.Empty:
                    continue
                level = float(np.sqrt(np.mean(block ** 2)))
                if not self.in_background:
                    window_link.level(level / self.threshold / 6)
                loud = level > self.threshold
                if not started:
                    # Keep learning how noisy the room is (the quieter 30% of the last 3 seconds),
                    # so the threshold fits your mic and room even if the first measurement was off.
                    self.levels.append(level)
                    self.noise = float(np.percentile(self.levels, 30))
                    self.threshold = self._threshold()
                    loud = level > self.threshold
                    if len(self.levels) < 30:
                        continue  # still learning the room (about a second)
                    # Only now is he really listening. If you're already talking, you don't need the ding.
                    if self.ding and YOUR_TURN.is_set() and not self.in_background and not loud and not loud_run:
                        if self.ding():
                            while not q.empty():
                                q.get_nowait()  # the microphone heard the ding too
                            preroll, start_time = [], time.time()
                            continue
                if not started:
                    preroll = (preroll + [block])[-20:]  # keep ~600 ms before speech starts, so the first word isn't cut off
                    loud_run = loud_run + 1 if loud else 0
                    if loud_run >= 3:
                        started, chunks, loud_total = True, list(preroll), loud_run
                        YOUR_TURN.clear()
                        self.hearing = True
                    elif timeout is not None and time.time() - start_time > timeout:
                        return None
                    continue
                chunks.append(block)
                loud_total += loud
                silent_blocks = 0 if loud else silent_blocks + 1
                if silent_blocks > 27 or len(chunks) * BLOCK / SAMPLE_RATE > max_seconds:
                    if loud_total < (MIN_LOUD_BLOCKS_ANSWER if self.short_ok else MIN_LOUD_BLOCKS):
                        # Just a click, bump or cough: not worth asking Whisper about.
                        started, chunks, preroll, loud_run, silent_blocks, loud_total = False, [], [], 0, 0, 0
                        self.hearing = False
                        continue
                    if not self.in_background:
                        self.live = microphone.pop_all(), q  # until it's clear whether this is a dictation
                    return np.concatenate(chunks)

    def close_live(self):
        live, self.live = self.live, None
        if live:
            live[0].close()

    def still_talking(self) -> bool:
        """Has the user gone on talking since the last thing they said?"""
        blocks = list(self.live[1].queue) if self.live else []
        return sum(float(self.np.sqrt(self.np.mean(b ** 2))) > self.threshold for b in blocks) >= MIN_LOUD_BLOCKS_ANSWER

    def dictate(self, ending, remind) -> tuple:
        """Keep listening, however often you pause, until ending(text) says it's finished. Returns (what was said in pieces,
        how it ended): "done", "cancel", or "stopped" by a panic stop. remind() is called once, when you're silent.
        One thread records without a gap while another turns it into text."""
        np = self.np
        if self.live is None:
            q = queue.Queue()
            stream = contextlib.ExitStack()
            stream.enter_context(self.sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=BLOCK,
                                                     callback=lambda data, *_: q.put(data[:, 0].copy())))
            self.live = stream, q
        q, work = self.live[1], queue.Queue()
        pieces, how, over = [], [], threading.Event()

        def understand():
            while (item := work.get()) is not None:
                try:
                    if over.is_set() or safety.PANIC.is_set():
                        continue
                    text = item if isinstance(item, str) else self._words(item[0])
                    plain = text.lower().strip(" .!?,")
                    if not plain or plain in HALLUCINATIONS and (isinstance(item, str) or item[1] < MIN_LOUD_BLOCKS
                                                                or plain not in ("thank you", "okay", "bye")):
                        continue
                    if not isinstance(item, str):
                        print(f"You: {text}")
                        window_link.send("you", text=text)
                    rest, end = ending(text)
                    if rest:
                        pieces.append(rest)
                    if end:
                        how.append(end)
                        over.set()
                except Exception as e:  # one bad piece mustn't end it
                    print(f"[ears] I missed a piece ({type(e).__name__}: {e}).")
                finally:
                    work.task_done()

        worker = threading.Thread(target=understand, daemon=True)
        worker.start()
        chunk, before, loud_run, loud_total, silent = [], [], 0, 0, 0
        began = last_words = time.time()
        reminded = False

        def hand_over():
            nonlocal chunk, before, loud_run, loud_total, silent
            if chunk and loud_total >= MIN_LOUD_BLOCKS_ANSWER:
                work.put((np.concatenate(chunk), loud_total))
            chunk, before, loud_run, loud_total, silent = [], [], 0, 0, 0
            self.hearing = False

        def forget():
            nonlocal before, loud_run
            before, loud_run = [], 0
            while not q.empty():
                q.get_nowait()

        window_link.status("dictating")
        try:
            while not over.is_set():
                now = time.time()
                if safety.PANIC.is_set():
                    break
                if window_link.muted.is_set():
                    time.sleep(0.3)  # the Mic button switches the microphone off just before it stops him
                    hand_over()
                    break
                typed = KEYBOARD.enter_pressed()
                if typed:
                    hand_over()
                    work.put(typed)
                    last_words = now
                if ANNOUNCING.is_set() or KEYBOARD.buffer:  # his own voice, or key clicks
                    hand_over()
                    forget()
                    time.sleep(0.05)
                    continue
                if work.unfinished_tasks:
                    last_words = now
                elif not chunk and not reminded and now - last_words > REMIND_AFTER:
                    reminded = True
                    remind()
                    YOUR_TURN.clear()
                    time.sleep(0.3)  # let the echo die down
                    forget()
                    window_link.status("dictating")
                    last_words = time.time()
                    continue
                elif not chunk and now - last_words > GIVE_UP_AFTER or now - began > LONGEST_DICTATION:
                    hand_over()
                    print("[ears] You didn't say done, but I stopped listening.")
                    break
                try:
                    block = q.get(timeout=0.1)
                except queue.Empty:
                    continue
                level = float(np.sqrt(np.mean(block ** 2)))
                window_link.level(level / self.threshold / 6)
                loud = level > self.threshold
                if not chunk:
                    before = (before + [block])[-20:]
                    loud_run = loud_run + 1 if loud else 0
                    if loud_run >= 3:
                        chunk, loud_total, silent, self.hearing = before, loud_run, 0, True
                    continue
                chunk.append(block)
                last_words = now
                loud_total += loud
                silent = 0 if loud else silent + 1
                seconds = len(chunk) * BLOCK / SAMPLE_RATE
                # In a long stretch without a real pause, cut at a tiny one, so no word is cut in half.
                if silent > 27 or (seconds > 15 and silent >= 5) or seconds > 28:
                    hand_over()
        finally:
            self.hearing = False
            self.close_live()
            work.put(None)
            window_link.status("thinking")
        while worker.is_alive() and not safety.PANIC.is_set():
            worker.join(0.1)  # the last words
        self.last_typed = False
        return pieces, "stopped" if safety.PANIC.is_set() else (how or ["done"])[0]

    def listen(self, timeout=None) -> str:
        self.last_typed = False
        if not self.in_background:
            window_link.status("listening")
        if window_link.muted.is_set():  # microphone switched off in the window: only typing counts
            audio = window_link.wait_typed(timeout, lambda: safety.PANIC.is_set() or self.interrupt.is_set()
                                           or not window_link.muted.is_set())
        else:
            audio = self._record_utterance(timeout=timeout)
        if audio is not None and not self.in_background:
            window_link.status("thinking")
        if isinstance(audio, str):  # Enter was pressed: type instead of talking
            self.last_typed = True
            if self.in_background and not audio:
                return ""  # don't stop to ask for typing in the middle of a job
            text = audio or read_typed("Type your question (Enter to send): ")
            KEYBOARD.flush()
            return text
        if audio is None:
            return ""
        text = self._words(audio)
        if text.lower().strip(" .!?,") in HALLUCINATIONS or safety.PANIC.is_set():
            text = ""  # just noise, or you pressed Stop while he was working out what you said
        if not text or not self.goes_on(text):
            self.close_live()
        if text:
            print(f"You: {text}")
            if not self.in_background:
                window_link.send("you", text=text)
        return text

    def _words(self, audio) -> str:
        """Turn a recording into text."""
        text = self._groq_transcribe(audio)
        if text is None:  # no Groq key, or Groq couldn't answer: use the local Whisper
            try:
                model = self._local_whisper()
            except Exception as e:
                if not os.environ.get("GROQ_API_KEY", "").strip():
                    raise
                print(f"[ears] Couldn't load the backup Whisper ({type(e).__name__}: {e}).")
                return ""
            segments, _ = model.transcribe(audio, language="en", beam_size=1,
                                           condition_on_previous_text=False,
                                           without_timestamps=True,
                                           initial_prompt=hint())
            text = " ".join(_keep_speech(segments, lambda s, k: getattr(s, k))).strip()
        return text

    # ---- Groq's online Whisper (free with a Groq key) ----
    groq_failures = 0
    groq_paused_until = 0.0

    def _groq_transcribe(self, audio):
        """Text from Groq's Whisper, or None to fall back to the local one."""
        key = os.environ.get("GROQ_API_KEY", "").strip()
        if config.LISTEN_WITH != "auto" or not key or time.time() < self.groq_paused_until:
            return None
        np = self.np
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
        fields = {"model": config.GROQ_LISTEN_MODEL, "language": "en", "temperature": "0",
                  "response_format": "verbose_json", "prompt": hint()}
        boundary = uuid.uuid4().hex
        body = b"".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            for k, v in fields.items())
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\n'
                 f"Content-Type: audio/wav\r\n\r\n").encode() + buf.getvalue() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/audio/transcriptions", data=body,
            headers={"Authorization": f"Bearer {key}", "User-Agent": "Steward",
                     "Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.load(r)
            self.groq_failures = 0
        except Exception as e:
            self.groq_failures += 1
            detail = e.read().decode(errors="replace")[:150] if isinstance(e, urllib.error.HTTPError) else e
            print(f"[ears] Groq listening failed ({detail}); using the local Whisper this time.")
            if self.groq_failures >= 3:
                print("[ears] Groq listening keeps failing, so I'll use the local Whisper for 5 minutes.")
                self.groq_paused_until, self.groq_failures = time.time() + 300, 0
            return None
        segments = data.get("segments")
        if not segments:
            return (data.get("text") or "").strip()
        return " ".join(_keep_speech(segments, lambda s, k: s.get(k, 0))).strip()


# Helps Whisper spell the wake word and common commands right.
def hint() -> str:
    return f"Talking to {his_name.current}, my computer assistant."


def _keep_speech(segments, get):
    """Whisper "hears" words in noise. Keep only the parts it's fairly sure are speech."""
    return [get(s, "text") for s in segments
            if get(s, "no_speech_prob") < 0.6 and get(s, "avg_logprob") > -1.0]


class TypedEars:
    """Keyboard instead of microphone: handy for testing (python steward.py --text)."""

    last_typed = True
    hearing = False
    waiting = False  # True while the "You: " prompt is on the screen
    interrupt = threading.Event()  # set to make a listen() in the background give up at once
    in_background = False  # True while he works on the screen

    def listen(self, timeout=None) -> str:
        if window_link.active:
            if not self.in_background:
                window_link.status("listening")
            text = window_link.wait_typed(timeout, lambda: safety.PANIC.is_set() or self.interrupt.is_set()) or ""
            if text and not self.in_background:
                window_link.status("thinking")
            return text
        self.waiting = True
        try:
            return input("You: ").strip()
        except EOFError:
            return "goodbye"
        finally:
            self.waiting = False

    def after_announcement(self):
        if self.waiting:
            print("You: ", end="", flush=True)


# ==================================================================== MOUTH ===

class Mouth:
    """Speaks Steward's replies.

    First choice: edge-tts, Microsoft's natural online voices (free, no key).
    Backup: your computer's built-in voice, used automatically when you're
    offline or edge-tts fails.
    """

    def __init__(self, silent=False):
        self.silent = silent
        self.lock = threading.RLock()  # one voice at a time: a timer waits until he's finished talking
        self.made_in = threading.get_ident()
        self.panics = None  # while announcing a timer: how many panic stops there had been before it
        self.system = platform.system()
        self.mac_voice = None
        self.engine = None
        self.edge_ok = config.VOICE_ENGINE == "edge"
        self.edge_failures = 0
        self.prepared = {}  # text -> its sound, see prepare()
        if silent:
            return
        if self.edge_ok:
            try:
                import edge_tts  # noqa: F401
                import miniaudio  # noqa: F401
                import sounddevice  # noqa: F401
                print(f"[mouth] Using edge-tts voice {config.EDGE_VOICE} (system voice as backup).")
            except (ImportError, OSError) as e:
                print(f"[mouth] edge-tts can't be used ({e}); using the system voice.")
                self.edge_ok = False
        if not self._has_speakers():
            # Without this, Windows' own voice waits forever for speakers that aren't there.
            print("[mouth] No speakers or headphones found, so I'll only write. Plugged some in? Start me again.")
            window_link.send("note", text="I couldn't find speakers or headphones, so I'll only write. Plugged some in? "
                                          "Close me and start me again.")
            self.silent = True
            return
        try:
            self._init_system_voice()
        except Exception as e:
            print(f"[mouth] System voice not available ({e}).")

    @staticmethod
    def _has_speakers() -> bool:
        try:
            import sounddevice as sd
        except (ImportError, OSError):
            return True  # can't tell, so just try
        try:
            sd.query_devices(kind="output")
            return True
        except Exception:
            return False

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

    def _stopped(self) -> bool:
        """Has a panic stop, or something you typed, asked for silence?"""
        if window_link.hush.is_set():
            return True
        if self.panics is not None:  # an old panic mustn't silence a new timer, but a new one must
            return safety.panic_count != self.panics
        return safety.PANIC.is_set()

    def _run_speech(self, cmd, **kwargs):
        """Run a program that speaks, and end it at a panic stop."""
        proc = subprocess.Popen(cmd, **kwargs)
        while proc.poll() is None:
            if self._stopped():
                proc.terminate()
                return
            time.sleep(0.05)

    def _system_say(self, text: str):
        if self.system == "Windows" and threading.get_ident() != self.made_in:
            # Windows only lets the voice be used by the part of the program that made it, and timers
            # run in another part. So ask PowerShell to say it.
            self._run_speech(
                ["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Speech; "
                 "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak($env:STEWARD_SAYS)"],
                env={**os.environ, "STEWARD_SAYS": text}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return
        # Speak sentence by sentence so the panic stop can cut in between.
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if self._stopped():
                return
            if self.mac_voice is not None:
                cmd = ["say", "-r", str(config.SPEAKING_RATE)] + (["-v", self.mac_voice] if self.mac_voice else [])
                self._run_speech(cmd + [sentence])
            elif self.engine is not None:
                self.engine.say(sentence)
                self.engine.runAndWait()

    # ---- first choice: edge-tts ----
    def _edge_say(self, text: str):
        self._play(*(self.prepared.pop(text, None) or self._edge_sound(text)))

    def prepare(self, text: str):
        """Make the sound for something he may say soon, so he can say it at once. Runs in the background."""
        def make():
            try:
                self.prepared[text] = self._edge_sound(text)
            except Exception as e:  # then he makes it when he says it
                print(f"[mouth] Couldn't get that ready ({type(e).__name__}).")
        if self.edge_ok and not self.silent and text not in self.prepared:
            threading.Thread(target=make, daemon=True).start()

    @staticmethod
    def _edge_sound(text: str):
        """Turn text into sound: (samples, how many per second)."""
        import edge_tts
        import miniaudio
        import numpy as np

        # 1. Ask Microsoft's service for the speech as an MP3.
        tts = edge_tts.Communicate(text, config.EDGE_VOICE, rate=config.EDGE_RATE, pitch=config.EDGE_PITCH)
        mp3 = b"".join(chunk["data"] for chunk in tts.stream_sync() if chunk["type"] == "audio")
        if not mp3:
            raise RuntimeError("edge-tts returned no audio")
        # 2. Turn the MP3 into raw sound samples.
        rate = 24000
        decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=rate)
        return np.frombuffer(decoded.samples, dtype=np.int16), rate

    def _play(self, samples, rate):
        """Play it, checking the panic stop every 50 ms."""
        import numpy as np
        import sounddevice as sd
        sd.play(samples, rate)
        start = time.time()
        end = start + len(samples) / rate + 0.3
        while time.time() < end:
            if self._stopped():
                sd.stop()
                return
            now = samples[int((time.time() - start) * rate):][:rate // 20]
            if len(now):
                window_link.level(np.sqrt(np.mean((now / 32768.0) ** 2)) * 5)
            time.sleep(0.05)
        sd.wait()

    def _chime(self):
        """Ding-dong, twice, to get your attention before a timer is announced."""
        try:
            import numpy as np
            rate = 24000
            t = np.arange(int(rate * 0.45)) / rate
            ding, dong = (np.sin(2 * np.pi * hz * t) * np.exp(-5 * t) for hz in (880, 660))
            self._play((np.concatenate([ding, dong] * 2) * 0.5 * 32767).astype(np.int16), rate)
        except Exception as e:
            print(f"\a[mouth] Couldn't play the chime ({type(e).__name__}: {e}).")

    def ding(self) -> bool:
        """One short ding: he's listening, so it's your turn. Returns False if a timer is just about to talk;
        then it can be tried again afterwards."""
        if not self.lock.acquire(blocking=False):
            return False
        try:
            YOUR_TURN.clear()
            if self.silent or not turn_sound.on:
                return True
            import numpy as np
            import sounddevice as sd
            rate = 24000
            t = np.arange(int(rate * 0.22)) / rate
            sound = (np.sin(2 * np.pi * 1175 * t) + 0.3 * np.sin(2 * np.pi * 2350 * t)) * np.exp(-18 * t)
            sound *= np.minimum(1, t / 0.004)  # a soft start, or it clicks
            sd.play((sound * 0.22 * 32767).astype(np.int16), rate)
            sd.wait()
        except Exception as e:
            print(f"[mouth] Couldn't play the ding ({type(e).__name__}: {e}).")
        finally:
            self.lock.release()
        return True

    def announce(self, text: str, ears, chime=True, save=True, wanted=lambda: True):
        """Say something nobody asked for just now: a timer that's done. Runs in the background.
        wanted: is it still worth saying, once it's his turn to speak?"""
        text = my_name.mix(text)
        panics = safety.panic_count
        give_up = time.time() + 20
        while ears.hearing and time.time() < give_up:
            time.sleep(0.05)  # let you finish your sentence
        if not wanted():
            return
        ANNOUNCING.set()
        countdown.hide_line()
        window_link.send("said", text=text, name=his_name.current)
        if save:
            chat_history.add("said", text)
        print(f"\n{his_name.current}: {text}" + ("\a" if self.silent else ""))  # \a = the window's own beep
        ears.after_announcement()
        try:
            if self.silent:
                return
            ANNOUNCING.clear()  # keep listening while waiting for a turn to speak
            with self.lock:
                if not wanted():
                    return
                ANNOUNCING.set()
                self.panics = panics
                before = window_link.now
                window_link.hush.clear()
                window_link.status("speaking")
                try:
                    if chime:
                        self._chime()
                    if not self._stopped():
                        self._speak(text)
                    time.sleep(0.3)  # let the echo die down
                finally:
                    self.panics = None
                    if window_link.now == "speaking":  # else he has gone on with something else meanwhile
                        window_link.status(before)
        finally:
            ANNOUNCING.clear()

    def say(self, text: str, save=True):
        """save=False: not worth keeping in the chat history."""
        text = my_name.mix(text)
        with self.lock:
            window_link.hush.clear()
            window_link.send("said", text=text, name=his_name.current)
            if save:
                chat_history.add("said", text)
            window_link.status("speaking")
            print(f"{his_name.current}: {text}")
            try:
                if not (self.silent or not text or safety.PANIC.is_set()):
                    YOUR_TURN.set()
                    self._speak(text)
            finally:
                window_link.status("thinking")

    def read_out(self, texts: list, go_on):
        """Read a long text out loud, piece by piece. go_on(i) is called after piece i, and says whether to carry on.
        A panic stop or something typed ends it at once, in the middle of a piece; go_on isn't called for that one."""
        YOUR_TURN.clear()  # no ding in the short pauses: he carries on reading by himself
        maker = concurrent.futures.ThreadPoolExecutor(1)  # makes the next piece while this one plays, so there are no gaps
        try:
            ahead = None
            for i, text in enumerate(texts):
                with self.lock:  # only for one piece at a time, so a timer can have its say in between
                    window_link.hush.clear()
                    if safety.PANIC.is_set() or window_link.typed_waiting():
                        return
                    window_link.status("speaking")
                    sound = None
                    if self.edge_ok:
                        ahead = ahead or maker.submit(self._edge_sound, text)
                        while not ahead.done():
                            if self._stopped():
                                return
                            time.sleep(0.02)
                        sound = None if ahead.exception() else ahead.result()
                    ahead = maker.submit(self._edge_sound, texts[i + 1]) if self.edge_ok and i + 1 < len(texts) else None
                    if sound:
                        self._play(*sound)
                    else:
                        self._speak(text)  # tries once more, then uses the system voice
                    if self._stopped():
                        return
                time.sleep(0.05)
                if not go_on(i):
                    return
        finally:
            maker.shutdown(wait=False, cancel_futures=True)
            window_link.status("thinking")

    def _speak(self, text: str):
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
