"""
Alfred's settings. Change things here, not in the other files.
"""

# --- The brain (Claude API) -------------------------------------------------
# claude-opus-5-5 is the smartest. If you want to spend much less money,
# change this to "claude-haiku-5-5" (about 40x cheaper per word).
MODEL = "claude-opus-5-5"

# How hard Claude thinks before answering: "low", "medium", "high".
# "low" is fastest and cheapest, and plenty for opening apps and chatting.
EFFORT = "low"

# Alfred forgets the conversation after this many back-and-forth messages,
# so each request stays small and cheap.
MAX_HISTORY_MESSAGES = 40

# What Alfred calls you.
YOUR_TITLE = "Master Wayne"

# --- Ears (speech-to-text, runs on your computer, free) ---------------------
# Whisper model size: "tiny.en" (fastest), "base.en" (good balance), "small.en" (most accurate, slower)
WHISPER_MODEL = "base.en"

# The word that wakes Alfred up. Whisper sometimes hears similar words, so we accept these too.
WAKE_WORDS = ["alfred", "alfredo", "al fred", "alford", "elfred"]

# After Alfred answers, how many seconds he keeps listening for a follow-up
# without you having to say "Alfred" again. Set to 0 to turn this off.
FOLLOW_UP_SECONDS = 8

# How much louder than the room your voice must be to count as speech.
# Raise it (e.g. 3.0) if Alfred reacts to background noise; lower it (e.g. 1.5) if he doesn't hear you.
SPEECH_SENSITIVITY = 2.0

# --- Voice (text-to-speech) --------------------------------------------------
# "edge"   = Microsoft's natural online voices via edge-tts (free, no key, needs internet)
# "system" = your computer's built-in voice (works offline, more robotic)
# With "edge", Alfred falls back to the system voice automatically if edge-tts fails.
VOICE_ENGINE = "edge"

# Aria is a natural American voice. For a British butler try "en-GB-RyanNeural" or "en-GB-ThomasNeural".
# See them all with:  edge-tts --list-voices
EDGE_VOICE = "en-US-AriaNeural"
EDGE_RATE = "+0%"    # speed: "-10%" slower, "+10%" faster
EDGE_PITCH = "+0Hz"  # pitch: "-4Hz" deeper, "+4Hz" higher

SPEAKING_RATE = 175  # system voice speed, words per minute

# --- Safety -----------------------------------------------------------------
# Press this key combo at any time to stop Alfred immediately (the panic stop).
PANIC_HOTKEY = "<ctrl>+<shift>+x"

# Saying any of these also stops whatever Alfred is doing.
STOP_PHRASES = ["stop", "cancel", "that will be all", "never mind", "nevermind"]

# Folders Alfred is allowed to touch with file tools. "~" means your home folder.
ALLOWED_FOLDERS = ["~"]
