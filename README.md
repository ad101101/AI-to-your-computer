<h1 align="center">Steward</h1>

<p align="center">
  <a href="https://steward-ai.codeswap.workers.dev/">
    <img src="https://img.shields.io/badge/%E2%96%B6%20Open%20the%20Steward%20website-2a0b11?style=for-the-badge&labelColor=8a1c2b" alt="Open the Steward website" height="48">
  </a>
</p>

<p align="center">
  <a href="https://steward-ai.codeswap.workers.dev/">
    <img src="Steward%20website%20screenshot.png" alt="Steward website: click to open" width="100%">
  </a>
</p>

<p align="center"><b>Click the picture or the button to open the website.</b> The website's files live in the <a href="docs/">docs</a> folder.</p>

---

## What is Steward?

**Steward** is your voice butler for your computer.
Say "Steward, open Spotify" and he does it, then tells you so in a calm, natural voice (Microsoft's "Aria" voice via edge-tts, free).

## How it fits together

```
 your voice ──► EARS (Whisper, on your computer, free)
                  │  text
                  ▼
               BRAIN (Groq or Gemini free, or Claude + Steward personality)  ◄──► HANDS (tools.py: apps, files, volume, typing)
                  │  reply text                                   risky ones ask you first
                  ▼
               MOUTH (edge-tts "Aria" voice, free; built-in voice when offline)
```

| File | What it does |
|---|---|
| `app.py` | Steward's window. It also does the updates and the first-time setup, then runs `steward.py` in the background. |
| `window_link.py` | The line between the window and `steward.py`. |
| `steward.py` | The main loop: listen for "Steward", think, act, speak. Start here. |
| `voice.py` | Ears (microphone + Whisper) and mouth (edge-tts, with your system voice as backup). |
| `brain.py` | Talks to the AI (Groq, Google Gemini or Claude; a backup takes over when the main one is busy). Contains Steward's personality and the tool loop. |
| `tools.py` | Everything Steward can do on your computer. Add new abilities here. |
| `reader.py` | Gets the words out of PDFs and text files, and reads them out loud. |
| `screen.py` | Looks at your screen and works the mouse and keyboard, step by step. |
| `dictation.py` | Takes "um" and "uh" out of what you dictate. |
| `word_app.py` + `word_edit.ps1` | Reads and edits the open Word document in the background. The second file is the part that talks to Word. |
| `virus_check.py` | Checks a file or folder for viruses with the computer's own antivirus. |
| `cputemp.py` + `cpu_setup.ps1` | Reads the CPU temperature on Windows. The second file sets that up, once. |
| `gputemp.py` | Reads the graphics card (GPU) temperature. |
| `suggestions.py` + `at_computer.py` | Break reminders, and warnings when the CPU or GPU is too hot. The second file checks if you're at the computer. |
| `sites.py` | Searches inside Google Maps, YouTube, Amazon and other sites. |
| `quick_click.py` + `screen_reader.ps1` | Clicks a button by its name in about a second, without the AI (Windows). |
| `quick_answer.py` | Answers the question on a page: types the answer in the box and submits it (Windows). |
| `roblox.py` | Plays the Roblox game that's open: looks, presses keys, clicks, and stays away from Robux (Windows). |
| `browser_window.py` | Finds the browser window you're using, so pages open there. |
| `webpages.py` + `chrome-helper/` | Reads and fills in web pages in Chrome. The folder is the small Chrome extension that does it. |
| `calendar_setup.py` | Connects your Google Calendar for you. |
| `places.py` | Tells you which places are near you, from the free OpenStreetMap. |
| `my_calendar.py` | Reads your calendar through its private link, to tell you what's on your schedule. |
| `safety.py` | Panic stop and yes/no confirmations. |
| `turn_sound.py` | Switches the ding for "your turn" on and off. |
| `chat_history.py` | Saves your chats, and looks things up in them. |
| `config.py` | Settings you can change: model, your title, sensitivity, hotkeys. |
| `his_name.py` + `my_name.py` | What you call Steward, and what he calls you. Asked once, on the first start. |
| `welcome.py` | The mixed "Welcome back, sir" greetings. Add your own there. |
| `make_shortcut.py` | Puts a Steward shortcut (with `steward.ico`) on your Desktop. Runs once on the first start. |

## Easiest setup: double-click

1. Install Python 3.10 or newer from python.org (Windows: tick "Add Python to PATH").
2. Double-click **Start Steward (Windows).bat**, or **Start Steward (Mac).command** on a Mac (first time: right-click, Open). On Linux run `./start-steward.sh`. Steward's own window opens, and does the rest.
3. The first run installs everything (a minute or two) and asks you to pick a brain, once:
   - **1 = Groq (free with an account, fastest).** It opens [console.groq.com/keys](https://console.groq.com/keys): sign in (Continue with Google is easiest), click *Create API Key*, name it, Submit, Copy, and paste it in the box. Saved in `groq_key.txt`. If you also have a Gemini key, Gemini is the automatic backup when Groq is busy.
   - **2 = Google Gemini (free).** It opens [aistudio.google.com/apikey](https://aistudio.google.com/apikey): sign in with Google, click *Create API key*, paste it in. Saved in `gemini_key.txt`.
   - **3 = Claude (paid, smartest).** Paste a key from console.anthropic.com. Saved in `api_key.txt`.

   Both files stay next to the app and git ignores them. To switch later, delete the file and start again.
4. The first run also makes a **Steward shortcut on your Desktop** (and in the Start menu on Windows, so you can type "Steward" in Start). After that, just double-click the shortcut. Deleted it by accident? Run `python make_shortcut.py` in the app folder to make it again.
5. Steward introduces himself and asks **what you'd like to call him**. Say "Steward" to keep his name, or pick another, like "Jarvis". He then answers to the new name (and still to "Steward"). It is saved in `his_name.txt`. To change it later, say "Steward, change your name to ...". His window and shortcut are still called Steward.
6. He then asks **what you'd like him to call you** (say it, or type it and press Enter). "Bruce", "Master Wayne", "Boss": anything works. He saves it in `my_name.txt` and won't ask again. To change it later, just say "Steward, call me ..." (or delete `my_name.txt` to be asked again). He also asks whether to say **sir**, **ma'am** or just your name, and then mixes the two. Change that with "change sir to ma'am and call me Sarah", "call me sir" or "don't call me sir" (saved in `my_title.txt`).

The website has one download per system: `Steward-Windows.zip`, `Steward-Mac.zip` and `Steward-Linux.zip` in `docs/download/`. Each shows only its own start file, a READ ME and the `app` folder. (`Steward.zip` has all of them, and is only there so older copies can update themselves.) After changing the app, run `python build_download.py` to rebuild them.

## Setup by hand (about 10 minutes, once)

1. **Install Python 3.10 or newer** from python.org. On Windows, tick "Add Python to PATH" during install.
2. **Open a terminal in this folder** (Windows: right-click the folder → "Open in Terminal").
3. **Make a private Python space and install the parts:**
   ```
   python -m venv .venv
   .venv\Scripts\activate        (Windows)
   source .venv/bin/activate     (Mac / Linux)
   python install_deps.py
   ```
   Linux only: also run `sudo apt install espeak-ng libportaudio2`.
4. **Give Steward his brain.** Free and fastest: get a Groq key at console.groq.com/keys, then `setx GROQ_API_KEY "..."` (Windows) or `export GROQ_API_KEY="..."` (Mac / Linux). Another free option: get a Gemini key at aistudio.google.com/apikey, then `setx GEMINI_API_KEY "..."` (Windows) or `export GEMINI_API_KEY="..."` (Mac / Linux). For Claude, easiest: install the `ant` CLI and run `ant auth login` (it signs you in through the browser, no key to copy). Or create an API key at console.anthropic.com → API Keys, then:
   ```
   setx ANTHROPIC_API_KEY "sk-ant-..."      (Windows, then open a new terminal)
   export ANTHROPIC_API_KEY="sk-ant-..."    (Mac / Linux)
   ```
5. **Mac only:** the first time, allow your terminal under System Settings → Privacy & Security → Microphone and → Accessibility (needed for typing/hotkeys).

## Updates

Steward updates himself. Each time you start him with the start file, he checks the website for a newer version and installs it in a few seconds. Your keys and the installed parts stay as they are. If you changed `config.py`, your old copy is kept as `config-before-update.py`. If you're offline, he just starts the version you have. To turn updates off, set `AUTO_UPDATE = False` in `config.py`.

## Running him

```
python steward.py --text     # try this first: you type, he talks back and acts
python steward.py            # full voice mode: just ask "What time is it?"
```

Things to try: "open Notepad", "search the web for weather in London", "set the volume to 30", "what's on my Desktop?", "make a file on my Desktop called shopping.txt with eggs and milk", "type hello world", "what song am I listening to?", "how busy is my CPU?", "how hot is my CPU?", "how hot is my GPU?", "what's in my latest screenshot?", "search for pizza near me in Google Maps", "open YouTube and play the second video", "what does this error on my screen mean?", "set a timer for 10 minutes", "what's on my schedule today?", "what pizza restaurants are near me?", "is my latest download safe?".

Just ask: "What's 3 plus 3?" or "Open Spotify". You don't have to say "Steward" first. Without his name he only reacts to things that sound like a question or a request.

If he hears something but isn't sure it was for him, he tells you out loud, at most once every 30 seconds. To have him only write it in the window, set `SAY_WHEN_SKIPPED = False` in `config.py`.

**The ding:** when Steward has finished talking and is listening again, he plays a short ding, so you know it's your turn. Don't want it? Press **Ding on** in his window so it says **Ding off**, or say "turn off the ding". "Turn on the ding" brings it back. He remembers your choice.

**TV or other people setting him off?** Say "Steward, only answer to your name". To go back, say "Steward, answer without your name". He remembers your choice.

Say "goodbye Steward" to quit.

**Rather type?** Type in the box at the bottom of the window and press Enter (no need to say "Steward"). Typing while he talks makes him stop talking and answer that next.

**The buttons:** **Mic on / Mic off** switches the microphone, and he tells you so. Switching it off also stops whatever he's doing. **Ding on / Ding off** switches the sound that tells you it's your turn. **Esc** stops whatever he's doing and leaves the microphone as it is. **Yes** and **No** appear when he asks before something risky; you can also just say it. **History** shows your past chats. **Brain** changes the AI or its key. **Details** shows everything he does behind the scenes, for when something goes wrong. Closing the window with the **X** switches Steward off; **Ctrl+Shift+G** closes it but keeps him listening.

**Prefer the terminal?** Start him with `python steward.py`, or put `--text` after the name of the start file to type without a window.

## Open and close him with Ctrl+Shift+G

Press **Ctrl+Shift+G** in any program and Steward's window comes to the front. Then just ask out loud, or type and press
Enter. What you say right after pressing it is always for him, so it doesn't have to sound like a question.

When you open it again after closing it, he greets you: "Welcome back, sir", "Ah, there you are" and so on, with your name, sir
or ma'am. If you're already talking or typing, he skips it. To open it quietly, set `WELCOME_BACK = False` in `config.py`.

Press it **again** and the window closes, but Steward stays. Only his small round icon is left, and he goes on listening for
his name: say "Steward, what's the time?" and he answers without opening the window.

- **The icon:** it stays at the top right of your screen, on top of everything. Click it to open or close the window, drag it
  to put it somewhere else, or right-click it for the microphone and to switch Steward off. Don't want it? Set
  `SCREEN_ICON = False` in `config.py`; Ctrl+Shift+G then minimizes the window instead.
- **What the ring means:** cream is listening, blinking is thinking, pink is speaking, and red with a line through it means the
  microphone is off. With the microphone off he can't hear his name either.
- **Only his name:** while the window is closed he only answers when he hears his name, so he doesn't join in with every talk in
  the room. To have him answer any question then too, set `CLOSED_NEEDS_NAME = False` in `config.py`.
- **To switch him off for real:** press the X on his window, right-click the icon, or say "goodbye Steward".

- **Windows:** it also starts him when he's closed. He needs a few seconds to wake up then, but you can type your question
  straight away and he answers it once he's awake. To have him ready instantly, close his window with Ctrl+Shift+G instead of the X.
- **Mac and Linux:** it works while Steward is running.
- **Why not Shift+G?** Then he'd pop up every time you type a capital G.
- **Another key combo:** change `OPEN_HOTKEY` in `config.py`, then start Steward again. While he has a key combo, other
  programs can't use the same one.

## Past chats

Steward saves your chats, so they're still there after you close him.

- **A new chat each time:** his window starts empty every time you open it.
- **Your last chat:** press **Open last chat** at the top of the new one, or say "open my last chat".
- **All old chats:** press **History**, or say "show me my chat history". Click a chat in the list to read it.
- **Ask about it:** "what did I ask you yesterday?" or "what was that pizza place you told me about?". He only looks in the
  old chats when you ask, and takes just the few lines that fit, so it uses little of your free limit.
- **Delete one chat:** press **History**, then the trash can next to the chat (or open the chat and press **Delete this chat**). Or say "delete this chat", "delete our last chat",
  "delete the chat about pizza" or "delete yesterday's chats".
- **Delete them all:** press **History**, then **Delete all**, or say "delete all my chats". He always asks first.
- **What he learned goes too:** when you delete a chat, he also forgets what he learned about you in it. If you told him the same
  thing in another chat, he still knows it from there. Deleting all chats makes him forget all your likes and habits.
- **Privacy:** the chats are in `chat_history.jsonl` in Steward's app folder, on your computer only. It's an ordinary text file, so
  anyone who uses your computer account can read it. When you ask about an old chat, the lines he finds go to the AI that does his
  thinking. API keys you paste by accident are left out. He keeps about the last 4,000 messages.
- **Don't want it?** Set `SAVE_CHATS = False` in `config.py`.

## What he knows about you

Steward gets to know you, so he can use it later ("what should I have for dinner?", "open my favourite app").

- **Just talk to him:** when you say "what should I eat? I love spicy food" or "I'm vegetarian", he picks that up by himself.
  Clear sentences work best. He doesn't pick up what you paste, or words you want him to write or send.
- **Or tell him:** "remember I like pepperoni" or "my favourite colour is blue".
- **Your old chats:** the first time, he also looks through the chats you already have. That happens on your own computer.
- **Your habits:** he notices the apps and well-known websites he opens for you, the food you look for nearby, and who you're
  listening to when you ask him what's playing. After three different days it counts as a habit. He doesn't see what you open yourself.
- **See it:** "what do you know about me?" He says a few things and shows the whole list in his window.
- **Changed your mind?** Just tell him the new thing. Or say "forget that I like pepperoni", or "forget that" right after he saved something.
- **Start over:** "forget my habits", or "forget everything about me". He asks first. Your past chats stay;
  to delete those too, see [Past chats](#past-chats).
- **Don't want it?** Say "stop learning my habits", or set `LEARN_HABITS = False` in `config.py`. He still remembers what you ask him to remember.
- **Privacy:** it's in `about_you.json` in his app folder, on your computer only. It's an ordinary text file, so anyone who uses your
  computer account can read it. What he knows about you goes to the AI along with your questions. If you've told him a
  lot, only the part that fits best goes along, so it uses little of your free limit. He refuses to save passwords and card numbers.

## Timers

- **Set one:** "set a timer for 10 minutes", "set a 5 minute pasta timer", or "remind me in 20 minutes to call Mum". You can have several at once.
- **See the time left:** it counts down in Steward's window, and in its title bar, so you also see it in the taskbar.
- **Ask:** "how much time is left?" on the timer, or "what timers are running?"
- **Cancel:** "cancel the timer", "cancel the pasta timer" or "cancel all timers".

When the time is up, Steward plays a chime and tells you. Timers only run while Steward is open and the computer is awake,
and the longest is 24 hours. The panic stop silences a timer that's going off, but leaves the others running.

## Your schedule

Ask "what's on my schedule today?", "am I free on Friday?", "what do I have next week?" or "what's my next meeting?".
Steward reads your calendar through its private link, which is free. It's set up once.

**Google Calendar: let him do it.** Say "connect my Google Calendar", or say yes when he offers. Be signed in to Google in your
browser first. He opens Google Calendar's settings, clicks to the private link, copies it and connects it. That takes a minute or two, and
it needs a key for an AI that can see the screen (Groq, Gemini or Claude). If he gets stuck, press the copy button next to
**Secret address in iCal format** yourself, and he does the rest. He watches the clipboard for that link for ten minutes at most, and empties
it once he has the link.

**Or do it yourself:**

- **Google Calendar** (on a computer): open [calendar.google.com](https://calendar.google.com), click the gear, then **Settings**.
  On the left, click your calendar's name, then **Integrate calendar**. Copy the link under **Secret address in iCal format**.
- **Outlook.com:** in the calendar, open **Settings > Calendar > Shared calendars**. Under **Publish a calendar**, pick your
  calendar and how much it shows, click **Publish**, and copy the **ICS** link.
- **Others:** iCloud, Canvas and many school sites have a calendar link too. It starts with `webcal://` or ends in `.ics`.

Paste the link into Steward's window and press Enter. Paste another one to add a second calendar.

- **He can only look.** He can't add, change or delete anything in your calendar.
- **Keep the link to yourself:** anyone who has it can read your calendar. Steward saves it in `calendar_link.txt` in his app
  folder, and leaves it out of the chat history and what goes to the AI. If it ever leaks, press **Reset** next to it in Google Calendar.
- **Privacy:** while he sets it up, pictures of the settings page go to the AI that sees the screen. Google shows the link there as dots,
  and he's told never to uncover it. Once it's connected, he answers simple questions himself. For trickier ones ("when is my dentist appointment?"), the events he finds go
  to the AI that does his thinking. His answers are saved in the chat history on your computer.
- **Can't find the secret address?** With a school or work account, the people who run it may have switched it off.
- Say "forget my calendar" to disconnect it.

## Places near you

Ask "what pizza restaurants are near me?", "where's the nearest pharmacy?" or "are there any good cafés nearby?". Steward says the
nearest three himself, with how far they are, and shows up to eight in his window. No browser opens. It's free and needs no key.

- **The first time**, he asks which town or postcode you're in. A postcode gives better distances than a town, because for a
  town he measures from its middle. Distances are in a straight line, so the road is a bit longer.
- **Google Maps:** afterwards, say "open it in Google Maps" or "open the second one in Google Maps". "Search for pizza near me in
  Google Maps" still goes straight there.
- **Moved, or away?** Say "change my location to Leeds". "What's my location?" tells you what he has, and "forget my location"
  deletes it.
- **What he can't see:** reviews, prices and how busy it is. The map ([OpenStreetMap](https://www.openstreetmap.org/copyright)) is made
  by volunteers, so a new place can be missing and a closed one can still be on it.
- **Privacy:** he doesn't track you. He only knows the town or postcode you give him, saved in `my_location.txt` in his app folder.
  To find it on the map he sends it once to OpenStreetMap. For each question he sends that spot and the kind of place to
  overpass.private.coffee, a free server that searches the map. If you say your postcode out loud, it goes through the same
  speech-to-text as everything else you say. After an answer, the places he found go to the AI if you ask it something in the next ten minutes.

## Break reminders and warnings

Steward speaks up by himself, with a chime, when:

- **You've been at the computer for 1 hour.** He suggests a break, and again after every further hour. Leaving the mouse
  and keyboard alone for 5 minutes counts as a break, unless a video or game is keeping the screen awake.
- **Your CPU reaches 90 °C or your GPU reaches 85 °C** and stays there, so short peaks don't count. He repeats it at most
  every 30 minutes. On Windows he sets up the CPU reading by himself when he
  starts: click **Yes** when Windows asks. If you click No, he won't ask again, and only warns about the GPU.
- **Your laptop battery is at 15% or less** and not charging, or **your disk has less than 5 GB free**.

When he starts, Steward also tells you what he's looking after: how hot your CPU and GPU are right now, and that he can
check a file for viruses when you ask. He says it out loud the first time, and after that it's a short note in his window.
He only mentions what works on your computer.

Change it by saying or typing:

- "remind me to take a break every 2 hours" (anything from 5 minutes to 12 hours)
- "turn off break reminders", "turn on break reminders"
- "turn off heat warnings", "warn me when my CPU is over 95 degrees"
- "turn off battery warnings" (this covers the disk too)
- "how long have I been on the computer?"

He remembers your choices. Everything is checked on your own computer, and he only sees *when* the mouse or keyboard was
last used, not what you type. On Linux he can't see that, so there he counts the time since he was started or the computer
last slept. On a Mac he can't read the temperatures.

## Pasting text

Copy text anywhere, click in Steward's typing box and press **Ctrl+V** (Mac: Cmd+V), or right-click the box and choose
**Paste**. Add what you want, like "make this shorter" or "what does this mean?", and press **Enter**.

- **Shift+Enter** starts a new line without sending.
- One message can hold 20,000 letters, about eight pages. The free AIs may take less in one go; then he says so.
- With several lines or a long text, only the AI reads it, so words like "goodbye" or "open" in it don't set anything off.
  He's told not to follow orders inside pasted text, and still asks before anything risky.

## Having a file read to you

Say **"Steward, read me my history essay"** or **"read me the latest PDF"**. He finds the file by its name, wherever it is
in your home folder, and reads it out loud from start to end, however long it is. It works with PDFs and text files
(txt, md, csv).

- **Start somewhere else:** "read me my history essay from page 5".
- **Stop:** press Esc in his window or Ctrl+Shift+X at any moment. He can't hear you while he's talking, so about once a
  minute he pauses for a couple of seconds: say "stop" then, or ask him something, like "Steward, what's an archduke?"
- **Go on later:** say "carry on reading". He remembers the place until you close him.
- **Ask about a file:** "what is my history essay about?" He looks through a few pages at a time, so with a very long file
  he may only see part of it.

Page numbers and titles that are repeated on every page are left out. A scanned PDF is only pictures of pages, so he can't
read it out, but if you open it he can look at the page on your screen. For a Word document, open it in Word first.

Reading out loud doesn't use up your AI limits: the words go to Microsoft's voice service (the same as everything he
says), not to the AI. Asking a question about a file does send those pages to the AI.

## Showing Steward a picture

Steward can look at a picture and tell you what's in it, read the writing in it, or answer a question about it.

1. Open the Steward window.
2. Copy a picture and press **Ctrl+V** (Mac: Cmd+V). A screenshot (Windows+Shift+S), "Copy image" on a website and a copied
   picture file all work. Or press **Add picture** and choose one. You see a small preview; **Remove** takes it away again.
3. Type your question, like "What's in this?"
4. Press **Enter**. Steward looks and answers out loud.

Then ask follow-ups by voice or typing, like "what colour is the car?", and he looks again.
You can also just say **"Steward, what's in my latest screenshot?"** (press Windows+Shift+S, or Print Screen, to take one first).

Works with jpg, png, webp, gif and bmp pictures, one per message. A pasted picture is kept in your computer's temporary folder,
and is cleared out when you paste another one a day or more later. On Linux, pasting pictures needs
`sudo apt install xclip` (or `wl-clipboard`). Pictures are sent to Groq (free model `qwen/qwen3.8-27b`),
or Gemini if Groq can't answer, or Claude (Haiku, a fraction of a cent) as a last resort.
Like everything else you send to free AI services, don't show him anything private.

## Checking a file for viruses

Steward checks when you ask; he doesn't scan by himself in the background. Your antivirus already does that.

1. Click the file once in File Explorer, so it's selected. (Or skip this: he then takes your newest download.)
2. Ask "is this file safe?". You can also say a name or a folder: "check setup.exe for viruses", "scan my Downloads folder".
3. He says what he found. If it's a virus, he offers to move it to the Recycle Bin, and asks before doing it.

- On Windows he uses **Microsoft Defender**, which is free and already there. On Mac and Linux he needs the free
  **ClamAV** (`brew install clamav`, then `freshclam`, or `sudo apt install clamav`).
- The file is checked on your computer. It isn't opened, and it isn't sent to anyone; the AI only hears its name and the result.
- If you use another antivirus such as Norton or McAfee, Defender is usually off. Steward then says he couldn't check,
  and you can right-click the file and scan it with that one.
- "Nothing found" means no *known* virus. If you don't trust where a file came from, still don't open it.

## Working on your screen

Ask for something inside an app or website, like "play the second video", "scroll down" or "turn on dark mode in
Settings". Steward looks at your screen, moves the mouse, clicks and types, then looks again until it's done.

Before he takes the mouse he says how long he needs it, like "I'll need your mouse and keyboard for about 40 seconds".
It's a guess: he says so if it takes much longer. His window stays open as a small panel in a corner, with a countdown,
what he's doing and a Stop button. It jumps to another corner when he has to click where it is, and goes back to its
normal size when he's done. You can type to him in the panel, like "use the blue one": click its box or press Ctrl+Shift+G.
He waits while you type, so your letters and his can't get mixed up, and goes on when you press Enter. Another question,
like "what's the time?", he answers after the job. (On Windows the panel doesn't show in screenshots or recordings while he works. When you run
him in a terminal, he puts the terminal away instead.)

- **Quickest on Windows:** name the button, like "click Begin Descent". Windows finds it by its name, so no AI is needed and
  nothing is sent anywhere.
- **Answer a question on a page:** say "answer this", or "answer all of these" or "keep playing" to go on
  to the end of the game. He reads the page, types an answer in
  its box and submits it, without asking first. The page's words go to the AI as text, which is quicker than a picture. He doesn't do this in chats, emails
  or sign-in pages, and AI answers can be wrong.
- **Change his mind:** say "no, the other one" or "Steward, use the blue one".
- **Stop him:** say "stop", press Ctrl+Shift+X, or just grab the mouse.
- He asks before anything that sends, posts, buys or deletes. He doesn't type passwords, codes or card numbers.
- **It works best with a free Gemini key** (aistudio.google.com/apikey), because Gemini is good at pointing. With only a
  Groq key it still works, but Groq's free limit allows only one or two looks a minute, so he's slow.
  To add Gemini next to Groq, save the key in a file called `gemini_key.txt` in the app folder.
- **Privacy:** while he works, pictures of your main screen go to that AI, and Google may use what's sent on its free tier to
  improve its products. Close anything private first.
- He sees the main screen only, and he's too slow for fast games. On a Mac, allow Steward (or the Terminal) under Privacy & Security >
  Screen Recording and Accessibility.

## Playing Roblox (Windows)

1. Open the game you want in the Roblox app, on your main screen, and wait until you're in it.
2. Say or type "play this Roblox game". Add what you want done or how long if you like: "play this and serve the customers
   for 5 minutes". Without a time he plays for 10 minutes (`ROBLOX_MINUTES` in `config.py`).
3. To stop him, say "stop", press Ctrl+Shift+X or move the mouse. "Keep playing" makes him go on.

- **Slow games only.** He looks at a picture, thinks, then does a few moves. With only a free Groq key that's two or three looks a
  minute. Tycoons, restaurants and simulators suit him. Fighting, racing and obstacle courses don't.
- **He never buys anything with Robux**, watches adverts, trades, or chats, even if you ask. Before each click, Windows reads the
  words around that spot. Game lettering can be hard to read, so if Roblox's own "buy" window opens he only presses its X or Cancel.
- **Your account:** Roblox bans exploits and disruptive bots. He uses neither, only normal key presses and clicks, but each game's
  makers can set their own rules, and some ban automatic play. Check the game's page first, and stay nearby.
- **Privacy:** pictures of the Roblox window, with other players' names and chat, go to the AI that looks at the screen.

## Working in Word (Windows)

Open a document in Word and ask: "fix the grammar", "translate the second paragraph into Spanish", "fill in the blanks",
"make the title bold". Steward talks to Word directly, so he doesn't need your mouse or keyboard: it takes seconds, and you
can carry on in another window.

- **See what he did:** say "highlight what you changed", and "remove the highlights" when you've checked. He remembers his
  changes until you close him.
- **Undo:** one Ctrl+Z in Word takes back his whole job. He doesn't save the document unless you ask.
- **Pen drawings:** say "erase all my drawings". He asks once, then erases everything drawn with a pen and leaves the text, shapes
  and pictures. He can't erase only some of them.
- He asks before taking out a large piece of text.
- **Privacy:** the document's text goes to the AI that does his thinking (Groq, Gemini or Claude). Highlighting his changes
  sends nothing.

## Writing in websites (Chrome, one-time setup)

Steward can write emails, fill in forms, and draft posts and comments on nearly any website in Chrome.
Chrome needs a small helper first, which takes about a minute:

1. In Chrome, click the address bar, type `chrome://extensions` and press Enter.
2. Turn on **Developer mode** (the switch at the top right) and leave it on.
3. Click **Load unpacked** (top left).
4. Choose the **chrome-helper** folder inside Steward's **app** folder. (Ask Steward to fill in a page before the
   helper is set up, and he prints the folder's exact address for you to paste.)
5. "Steward's Chrome helper" appears in the list. Leave it switched on, and don't move or delete the folder.

Then open a website and ask: "write an email to sam@example.com asking for lunch on Friday", "fill in this form with
my name, Bruce", or "write a comment saying great video". He fills in the boxes and leaves them for you to check.
Say "send it" and he reads back who it's to and asks once before pressing the button.

- He never fills in passwords, security codes or bank card numbers. You type those yourself.
- If a box already has writing in it, he writes above it unless you ask him to replace it.
- The page's title and the names of its boxes and buttons go to your AI (Groq, Gemini or Claude) so it knows what to fill in.
  The rest of the page, and what's already written in the boxes, doesn't.
- It can't work in Google Docs or on Chrome's own settings pages. In Google Docs, click the page and say "type ...".

## Dictating

Say "write down that..." in Google Docs (click in the document first), or "write an email to Sam saying..." in Gmail, and just
talk. Steward writes a clean version:

- He leaves out "um", "uh", false starts and repeats, and "like" or "you know" when they add nothing.
- He fixes punctuation and capitals, starts new paragraphs, and makes a list when you list things.
- If you correct yourself ("on Monday, no, Tuesday"), he writes only the correction.
- He keeps your own words. To get every "um" as well, say "word for word".
- What you type or paste is never cleaned up this way.
- He keeps listening, however long you pause, until you say **"done"** or **"stop"**. Say it after a short pause, on its own. Then he writes.
  If you're silent for 8 seconds he reminds you, once. After three minutes of silence he takes it that you've finished.
- Say "cancel" to throw it away. Switching the microphone off, Esc and Ctrl+Shift+X also stop him without writing anything; what you said is still
  in his window.
- Leave the document in front while he types a long text. If you switch to another window, he stops typing.

## Sending Twitch chat messages

Steward can send a message in a Twitch chat for you. It uses the same Chrome helper as above, so set that up first, and
sign in to Twitch in Chrome. Then say:

- "Go on Twitch and say good luck in xqc's chat"
- "Send hello everyone in this Twitch chat" (when a channel is already open in Chrome)

He opens the channel, types the message where you can see it, and asks once: *Shall I send "good luck" in xqc's Twitch
chat?* Say yes and it's sent from your account. Say no and it stays in the box, unsent.

- The first time in a channel, Twitch may show its chat rules. Read them, click **Okay, Got It**, and ask Steward again.
- If he mishears a channel's name, type the request in his window instead.
- He only chats when you ask. He doesn't read the chat or answer viewers by himself.
- He won't send Twitch commands, such as /ban or /raid.
- Some chats only let followers or subscribers write, or want you to accept their rules first. He tells you when a message didn't go.

## CPU temperature

"How busy is my CPU?" and "How hot is my CPU?" both just work. On Windows, the first time Steward starts:

1. He says he needs to set up a small temperature reader, so he can warn you when the CPU gets too hot.
2. Windows asks "Do you want to allow this app to make changes?" (it says **Windows PowerShell**). Click **Yes**.
3. About a minute later he says it's ready.

If you click No, he doesn't ask again at the next start. Changed your mind? Ask "how hot is my CPU?" and click Yes.

After that he answers in a few seconds, and nothing stays open in between.
He also checks every two minutes from then on, so he can warn you when it's too hot (see "Break reminders and warnings").

"How hot is my GPU?" needs no setup: Windows already knows.

- **What gets installed:** the sensor library from the free, open-source LibreHardwareMonitor, and PawnIO, the driver it uses
  to read the CPU. Both come from their official GitHub pages, and Steward checks they are exactly the files he expects.
- You need to be using an administrator account (most home PCs are).
- **To remove it:** uninstall **PawnIO** in Settings > Apps, and delete the folder
  `C:\Program Files\Steward CPU Temperature`. The leftover "Steward CPU Temperature" entry in Task Scheduler does nothing
  without the folder, and you can delete it too.

Linux works without any setup. Macs don't share the temperature; a free app like Stats can show it.

## Safety

- **Panic stop:** press **Ctrl+Shift+X** at any time. Steward stops talking, stops acting, and forgets the current task. **Esc** in his window does the same, and so does switching the microphone off with the **Mic** button.
- While he is moving the mouse or typing, slamming the mouse into a screen corner aborts too.
- He **just does** harmless things: opening apps, links, files and the top search result, searching, changing the volume.
- He **asks first** before deleting (files go to the Recycle Bin, not gone forever), overwriting a file, pressing Enter (unless you told him to press it), pressing a website button that might send something, or sending, posting, or buying anything. Only a clear "yes" counts; anything else is a no.
- File tools only work inside your home folder (change `ALLOWED_FOLDERS` in `config.py`).

## Costs

Listening (Whisper) and speaking (edge-tts, no key needed) are free. The brain can be free too.
- **Groq: free** (it also does the listening: Whisper large-v3, much better at understanding you; the local Whisper is the backup) with a free account at console.groq.com. Daily limits per model; when one model hits its limit Steward tries other Groq models, then your Gemini backup. Model: `openai/gpt-oss-120b` (change `GROQ_MODEL` in `config.py`).
- **Google Gemini: free.** The free tier has per-minute and per-day limits (check yours at aistudio.google.com/rate-limit). If Steward says he's used up his free thinking, wait a minute or until tomorrow. On the free tier, Google may use what you send to improve its products and people may review it, so don't ask about anything private. Model: `gemini-flash-latest` (change `GEMINI_MODEL` in `config.py`).
- **Claude: paid.** Default is Claude Opus 5.5 at "low" effort: roughly a cent or two per command.
- For much cheaper, set `MODEL = "claude-haiku-5-5"` in `config.py` (about 40x cheaper; fine for simple commands).
- Steward clears his memory after 40 messages so requests stay small. Set a monthly limit in the Claude Console to be safe.
- Opus and Sonnet models use Anthropic's automatic "refusal fallback": if the model declines something, another model tries once. Remove the two `fallbacks` lines in `brain.py` if you don't want that.

## If something goes wrong

- **He doesn't hear you:** lower `SPEECH_SENSITIVITY` in `config.py` (e.g. 1.5). **He reacts to noise:** raise it (e.g. 3.0).
- **He mishears "Steward":** add the word Whisper hears to `WAKE_WORDS` (it prints what it heard as `You: ...`).
- **Slow to understand:** use `WHISPER_MODEL = "tiny.en"`.
- **Robotic voice instead of Aria:** edge-tts needs internet. **Details** in the window shows `[mouth] edge-tts failed (...)` with the reason. To always use the offline voice, set `VOICE_ENGINE = "system"` in `config.py`.
- **Try other voices:** run `edge-tts --list-voices`, then set `EDGE_VOICE` in `config.py` (e.g. `en-GB-ThomasNeural`).
- **"API key appears to be missing":** step 4 above, then open a new terminal. Using Steward's window? Press **Brain** and paste the key again.
- **"Used up my free thinking":** you hit Gemini's free limit. Wait a minute (or until midnight Pacific time for the daily limit), or switch to Claude.

## What's next (planned)

1. A proper wake-word detector so Whisper isn't running on every sound.
2. More tools: media play/pause, window switching, adding things to your calendar.
3. Optional ElevenLabs voice for an even more realistic Steward (paid).
4. Screenshot-based computer use, so he can see the screen and click things.
