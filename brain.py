"""
Alfred's brain: sends what you said to Claude, runs any tools Claude asks for,
and returns what Alfred should say back.

The "agent loop" in think() works like this:
  you speak -> Claude replies. If the reply asks for a tool, we run it,
  send the result back, and Claude continues. Repeat until Claude just talks.
"""
import anthropic

import config
import safety
from tools import TOOLS, run_tool

PERSONA = f"""You are Alfred Pennyworth, the loyal, unflappable butler, now running the user's computer as a voice assistant.

Personality:
- Address the user as "{config.YOUR_TITLE}" or "sir". Calm, courteous, British, with a dry wit used sparingly.
- Everything you write is spoken aloud by a text-to-speech voice. Keep replies short: usually one or two sentences.
- Never use markdown, bullet points, emojis, code blocks or URLs in your replies. Say file paths in plain words.

Doing things:
- Use your tools to act on the computer. Do the task, then confirm briefly what you did.
- If a request is unclear, ask one short question instead of guessing.
- Before anything that sends a message or email, posts online, buys or pays for anything, or cannot be undone,
  call ask_user_to_confirm first and only continue if the user said yes.
- If a tool result says the user declined or a panic stop happened, stop and acknowledge it in one short sentence.
- If you can't do something with your tools, say so plainly and suggest the closest thing you can do.
"""

# Model families that support the server-side refusal fallback.
_FALLBACK_MODELS = ("claude-opus", "claude-sonnet", "claude-fable")

MAX_TOOL_ROUNDS = 12


class Brain:
    def __init__(self):
        # Reads ANTHROPIC_API_KEY from the environment (or your `ant auth login` sign-in).
        self.client = anthropic.Anthropic()
        self.messages = []

    def reset(self):
        self.messages = []

    def _call(self):
        kwargs = dict(
            model=config.MODEL,
            max_tokens=4000,
            system=PERSONA,
            tools=TOOLS,
            messages=self.messages,
            output_config={"effort": config.EFFORT},
            cache_control={"type": "ephemeral"},  # re-uses the persona+tools between calls, cheaper
        )
        if config.MODEL.startswith(_FALLBACK_MODELS):
            # If the main model declines a request, the API retries on a suitable fallback model.
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
        return self.client.beta.messages.create(**kwargs)

    def think(self, user_text: str) -> str:
        """Take what the user said, act on it, and return what Alfred should say."""
        # Start a fresh conversation when the history gets long (keeps costs down).
        if len(self.messages) >= config.MAX_HISTORY_MESSAGES:
            self.reset()

        self.messages.append({"role": "user", "content": user_text})
        spoken = []

        for _ in range(MAX_TOOL_ROUNDS):
            if safety.PANIC.is_set():
                self.reset()
                return "Stopping at once, sir."
            try:
                response = self._call()
            except anthropic.AuthenticationError:
                self.messages.pop()
                return "I'm afraid I can't reach my thoughts, sir. The API key appears to be missing or wrong."
            except anthropic.RateLimitError:
                self.messages.pop()
                return "I'm being asked to slow down, sir. Give me a moment and try again."
            except anthropic.APIConnectionError:
                self.messages.pop()
                return "I seem to have lost the connection to the internet, sir."
            except anthropic.APIStatusError as e:
                print(f"[api error] {e.status_code}: {e.message}")
                self.reset()
                return "Something went wrong on my end, sir. I've cleared my head; please try again."

            self.messages.append({"role": "assistant", "content": response.content})
            spoken += [b.text for b in response.content if b.type == "text" and b.text.strip()]

            if response.stop_reason == "refusal":
                self.reset()
                return "I'm afraid that's not something I can help with, sir."
            if response.stop_reason != "tool_use":
                break

            # Run every tool Claude asked for, then send all results back together.
            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                output, is_error = run_tool(block.name, dict(block.input or {}))
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output, "is_error": is_error})
            self.messages.append({"role": "user", "content": results})
        else:
            self.reset()
            spoken.append("That took rather more steps than I'd like, sir. I've stopped there.")

        return " ".join(spoken).strip() or "Done, sir."
