"""Chat agent: one tool (web search), fast streaming, timestamped memory."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from memory import Memory

MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")
WINDOW = 20          # recent messages sent verbatim
MAX_PAUSES = 3       # continuations when the server-side search loop pauses

# Static part: identical every turn, so it is prompt-cacheable.
STATIC_PROMPT = """You are a fast, accurate chat assistant with ONE tool: web_search.

Speed
- Answer directly, without searching, for stable knowledge (math, definitions, history, code, explanations).
- Be concise. Lead with the answer; add detail only if it helps.

Accuracy
- Search for anything that may have changed or that you are unsure of: news, prices, scores,
  office-holders, product versions, laws, schedules, anything "latest/current/today".
- Use short, specific queries. Use 1 search for simple facts; up to 3 for multi-part questions.
- Base claims on results you retrieved. If sources conflict or are thin, say so. Never invent facts,
  numbers, quotes or links. If you could not verify something, say that plainly.
- Paraphrase sources; do not paste long passages.

Memory
- Every user message carries a [timestamp] prefix added by the system. Never echo the prefix
  format unless asked, but use it to answer "what did I ask / when did I ask it".
- Questions older than the recent window are listed in the memory log below. Treat that log
  and the conversation as the complete record. If something is not there, say you have no record.
- When reporting times, use the user's local time as given and say "earlier today", "yesterday", etc.
  when it helps.
"""


def fmt_ts(dt: datetime) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M %Z")


def build_system(memory: Memory, now: datetime | None = None) -> list[dict]:
    now = (now or datetime.now()).astimezone()
    dynamic = f"Current local time: {now.strftime('%A, %Y-%m-%d %H:%M %Z')}."
    old = memory.older_questions(skip_recent=WINDOW)
    if old:
        lines = [f"- [{fmt_ts(m.ts)}] {m.content[:200]}" for m in old]
        dynamic += "\n\nMemory log of older user questions (oldest first):\n" + "\n".join(lines)
    return [
        {"type": "text", "text": STATIC_PROMPT, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": dynamic},
    ]


def build_messages(memory: Memory, user_text: str, now: datetime) -> list[dict]:
    msgs: list[dict] = []
    for m in memory.recent(WINDOW):
        text = f"[{fmt_ts(m.ts)}] {m.content}" if m.role == "user" else m.content
        msgs.append({"role": m.role, "content": text})
    msgs.append({"role": "user", "content": f"[{fmt_ts(now)}] {user_text}"})
    return msgs


@dataclass
class Reply:
    text: str
    sources: list[tuple[str, str]] = field(default_factory=list)  # (title, url)
    first_token_s: float | None = None
    total_s: float = 0.0
    searches: int = 0


def _collect(content) -> tuple[list[tuple[str, str]], int]:
    sources, seen, searches = [], set(), 0
    for b in content:
        if b.type == "server_tool_use":
            searches += 1
        if b.type == "text":
            for c in getattr(b, "citations", None) or []:
                url = getattr(c, "url", None)
                if url and url not in seen:
                    seen.add(url)
                    sources.append((getattr(c, "title", "") or url, url))
    return sources, searches


class Agent:
    def __init__(self, memory: Memory | None = None, client=None, model: str = MODEL):
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client
        self.memory = memory or Memory()
        self.model = model
        self.tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]

    def ask(self, user_text: str, on_text: Callable[[str], None] = lambda s: None) -> Reply:
        now = datetime.now().astimezone()
        system = build_system(self.memory, now)
        messages = build_messages(self.memory, user_text, now)
        t0 = time.perf_counter()
        reply = Reply(text="")
        parts: list[str] = []

        def emit(chunk: str):
            if reply.first_token_s is None:
                reply.first_token_s = time.perf_counter() - t0
            parts.append(chunk)
            on_text(chunk)

        for _ in range(MAX_PAUSES + 1):
            with self.client.messages.stream(
                model=self.model, max_tokens=1500, system=system,
                messages=messages, tools=self.tools,
            ) as stream:
                for chunk in stream.text_stream:
                    emit(chunk)
                final = stream.get_final_message()
            srcs, n = _collect(final.content)
            reply.searches += n
            for s in srcs:
                if s not in reply.sources:
                    reply.sources.append(s)
            if final.stop_reason != "pause_turn":
                break
            # Server-side search loop paused: feed assistant turn back and continue.
            messages = messages + [{"role": "assistant", "content": final.content}]

        reply.text = "".join(parts).strip()
        reply.total_s = time.perf_counter() - t0
        # Persist only after a successful answer, with the original timestamp of the question.
        self.memory.add("user", user_text, now)
        self.memory.add("assistant", reply.text)
        return reply
