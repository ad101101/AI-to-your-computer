"""
Steward's settings. Change things here, not in the other files.
"""

# --- The brain ---------------------------------------------------------------
# Which AI does Steward's thinking:
#   "gemini" = Google Gemini. Free key from https://aistudio.google.com/apikey , with
#              daily limits. On the free tier Google may use your requests to improve its products.
#   "claude" = Anthropic's Claude. Paid per request (about 1 to 2 cents a command), smartest.
#   "groq"   = Groq. Free key from https://console.groq.com/keys , very fast, daily limits.
#              If you also have a Gemini key, Gemini is the automatic backup when Groq is busy.
#   "auto"   = Groq (with Gemini as backup) if you gave a Groq key; else Gemini if you only
#              gave a Gemini key; otherwise Claude.
BRAIN = "auto"

# Groq model (must support tools). If it's busy or at its free limit, the backups are tried in order.
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_BACKUP_MODELS = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b"]

# Steward's eyes: the Groq model that looks at pictures you give him (must accept images).
# If Groq can't answer, Gemini (then Claude) looks instead, if you have those keys.
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"

# Gemini model. "gemini-flash-latest" always points to Google's newest Flash model.
GEMINI_MODEL = "gemini-flash-latest"

# Claude model, used when BRAIN is "claude".
# claude-opus-5-5 is the smartest. If you want to spend much less money,
# change this to "claude-haiku-5-5" (about 40x cheaper per word).
MODEL = "claude-opus-5-5"
# Claude model for looking at pictures (only used if Groq and Gemini can't). Haiku is cheapest.
CLAUDE_VISION_MODEL = "claude-haiku-5-5"

# How hard Claude thinks (Claude only) before answering: "low", "medium", "high".
# "low" is fastest and cheapest, and plenty for opening apps and chatting.
EFFORT = "low"

# Steward forgets the conversation after this many back-and-forth messages,
# so each request stays small and cheap.
MAX_HISTORY_MESSAGES = 40

# Save what you and Steward say to each other (in chat_history.jsonl, only on your computer), so you can
# look back at it and ask him about it later. False = save nothing new.
SAVE_CHATS = True

# Pick up your likes from what you say to him, and habits such as the apps you often open, so he can use them later. The first
# time he also looks through your saved chats. It's kept in about_you.json, only on your computer.
# You can also say "stop learning my habits", which wins over what's here. What you ask him to remember is always saved.
LEARN_HABITS = True

# What Steward calls you until you tell him. On the first start he asks your name and saves it
# in my_name.txt; say "Steward, call me ..." to change it (or delete my_name.txt to be asked again).
YOUR_TITLE = "Master Wayne"

# --- Ears (speech-to-text, runs on your computer, free) ---------------------
# Whisper model size: "tiny.en" (fastest), "base.en" (good balance), "small.en" (most accurate, slower)
WHISPER_MODEL = "base.en"

# How Steward listens:
#   "auto"  = Groq's online Whisper large-v3 when you have a Groq key (free, much more
#             accurate), with the local Whisper above as the backup.
#   "local" = only the Whisper on your own computer (works offline, less accurate).
LISTEN_WITH = "auto"
GROQ_LISTEN_MODEL = "whisper-large-v3-turbo"   # or "whisper-large-v3": a bit slower, a bit better

# The word that wakes Steward up. Whisper sometimes hears similar words, so we accept these too.
WAKE_WORDS = ["steward", "stewart", "stuart", "stewards", "steward's"]

# Must you say "Steward" before a question?
#   False = no, just ask. Without his name he only reacts to things that sound like a question
#           or a request, but questions on the TV or from other people can set him off too.
#   True  = yes, always.
# You can also switch by voice: "Steward, only answer to your name" and
# "Steward, answer without your name".
NEED_NAME = False

# When he hears something but isn't sure it was for him, does he say so out loud?
# False = he only writes it in the window. After saying it, he stays quiet about it for this
# many seconds, so he doesn't keep talking over the TV or other people.
SAY_WHEN_SKIPPED = True
SKIPPED_QUIET_SECONDS = 30

# After Steward answers, how many seconds he keeps listening for a follow-up
# without you having to say "Steward" again. Set to 0 to turn this off.
FOLLOW_UP_SECONDS = 15

# How much louder than the room your voice must be to count as speech.
# Raise it (e.g. 3.0) if Steward reacts to background noise; lower it (e.g. 1.5) if he doesn't hear you.
SPEECH_SENSITIVITY = 2.0

# --- Working on the screen ---------------------------------------------------
# When you ask for something inside an app ("play the second video"), Steward looks at your
# screen and uses the mouse and keyboard. Pictures of the screen go to the AI chosen here:
#   "auto" = Gemini if you have a Gemini key (best at pointing), else Groq, else Claude (paid).
#   "gemini", "groq" or "claude" = only that one.
SCREEN_BRAIN = "auto"
CLAUDE_SCREEN_MODEL = "claude-haiku-5-5"  # only used if Claude is the one looking; Haiku is cheapest

# The most times he looks at the screen in one job. Each look is one free request.
SCREEN_MAX_LOOKS = 25
# How long he waits after acting before looking again. Raise it on a slow computer.
SCREEN_SETTLE_SECONDS = 0.7
# How many minutes he plays a Roblox game when you don't say how long. Every look uses one free request.
ROBLOX_MINUTES = 10

# --- Voice (text-to-speech) --------------------------------------------------
# "edge"   = Microsoft's natural online voices via edge-tts (free, no key, needs internet)
# "system" = your computer's built-in voice (works offline, more robotic)
# With "edge", Steward falls back to the system voice automatically if edge-tts fails.
VOICE_ENGINE = "edge"

# Aria is a natural American voice. For a British butler try "en-GB-RyanNeural" or "en-GB-ThomasNeural".
# See them all with:  edge-tts --list-voices
EDGE_VOICE = "en-US-AriaNeural"
EDGE_RATE = "+0%"    # speed: "-10%" slower, "+10%" faster
EDGE_PITCH = "+0Hz"  # pitch: "-4Hz" deeper, "+4Hz" higher

SPEAKING_RATE = 175  # system voice speed, words per minute

# A short ding when Steward has finished talking and it's your turn. You can also switch it with the
# "Ding on" button in his window or by saying "turn off the ding". That choice wins over what's here.
TURN_SOUND = True

# --- Suggestions --------------------------------------------------------------
# Things Steward tells you without being asked. You can also change these by voice, like "remind me
# to take a break every 2 hours" or "turn off heat warnings". What you say wins over what's here.
BREAK_MINUTES = 60      # suggest a break after this many minutes at the computer. 0 = never
HEAT_WARNINGS = True    # say so when the CPU or GPU gets too hot
CPU_TOO_HOT = 90        # degrees Celsius
GPU_TOO_HOT = 85        # degrees Celsius
OTHER_WARNINGS = True   # laptop battery nearly empty, or disk nearly full

# --- His window and icon -------------------------------------------------------
# A small round icon that stays at the top right of your screen, on top of everything. False = no icon.
SCREEN_ICON = True
# While his window is closed to just the icon, he only answers when he hears his name, so he doesn't join in
# with every talk in the room. False = he answers the same as when his window is open.
CLOSED_NEEDS_NAME = True
# Say "Welcome back, sir", or something like it, each time you open his window again. False = open it quietly.
WELCOME_BACK = True
# Press this key combo anywhere to open Steward's window, ready for a question. Press it again to close it.
# On Windows it also starts him when he's closed. On a Mac or Linux he has to be running.
# "" = no key combo. Keep <ctrl> or <alt> in it: with only Shift, typing a capital letter would open him.
OPEN_HOTKEY = "<ctrl>+<shift>+g"

# --- Safety -----------------------------------------------------------------
# Press this key combo at any time to stop Steward immediately (the panic stop).
PANIC_HOTKEY = "<ctrl>+<shift>+x"

# Saying any of these also stops whatever Steward is doing.
STOP_PHRASES = ["stop", "cancel", "that will be all", "never mind", "nevermind"]

# Folders Steward is allowed to touch with file tools. "~" means your home folder.
ALLOWED_FOLDERS = ["~"]

# --- Updates ----------------------------------------------------------------
# When Steward starts, check the website for a newer version and install it
# (your keys and settings stay). Set to False to turn this off.
AUTO_UPDATE = True
UPDATE_URL = "https://steward-ai.codeswap.workers.dev/download/"
