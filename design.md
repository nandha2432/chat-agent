# Design

Goal: a chat agent with one tool (web search) that answers fast, gets things right,
and remembers what you asked and when.

## Architecture

```
cli.py ──> Agent.ask() ──> Anthropic Messages API (streaming, web_search tool)
               │
               └──> Memory (SQLite): every message + UTC timestamp
```

Three small files: `cli.py` (I/O), `agent.py` (prompting + API loop), `memory.py` (storage).
No framework, so there is little to go wrong and nothing adds latency.

## Fast

- **Streaming.** Tokens print as they arrive; the CLI reports time to first token.
- **Search only when needed.** The prompt tells the model to answer stable knowledge directly
  and search only for things that change or that it is unsure about. Searches are capped at 3
  per turn (`max_uses`) so a hard question cannot spiral.
- **Server-side search tool.** The API runs the search inside one request, so there is no
  extra client round trip per search. If the server loop pauses (`pause_turn`) we resume it
  (bounded to 3 continuations).
- **Prompt caching.** The long, static instructions are a separate system block marked
  cacheable; only the small dynamic block (current time, memory log) changes per turn.
- **Bounded context.** Only the last 20 messages go in verbatim, so latency does not grow
  with conversation length.
- The model is configurable (`AGENT_MODEL`); swap in a Haiku-class model for lower latency.

## Correct

- **Search-before-answer rules** for anything time-sensitive (news, prices, office-holders,
  versions, "latest"), plus the current date/time in every request so "today" is never guessed.
- **Citations surfaced.** Source titles and URLs from search citations are printed under each
  answer so claims can be checked.
- **Honesty rules.** If sources conflict or are thin, say so; never invent facts, quotes or
  links; paraphrase instead of copying.
- **Memory is only claimed from the record.** The model is told the conversation plus the
  memory log is the complete record and to say "I have no record" otherwise.

## Remembers what you asked, and when

- Every user and assistant message is stored in SQLite (`memory.db`) with a UTC timestamp,
  so memory survives restarts.
- **Recent window:** the last 20 messages are replayed verbatim. Each user message is prefixed
  `[YYYY-MM-DD HH:MM TZ]` (in the API call only), so the model can answer "what did I ask
  around 9am?" directly from context.
- **Older log:** user questions that have fallen out of the window (up to the latest 200,
  each truncated to 200 chars) are listed with timestamps in the system prompt. Recall of old
  questions therefore works without a second tool (the assignment allows only web search).
- Writes happen only after a successful answer, so a failed API call never leaves a dangling
  question in memory.

## Tradeoffs and limits

- Memory is a single shared store (one user). Multi-user would add a `session_id` column.
- The log truncates and caps old questions; very long histories would need summarisation or
  retrieval. A second tool for that was out of scope.
- Assistant answers are stored as plain text, not the raw search blocks, which keeps the
  history small but means old search results are not replayed (the answer text is).
- Search quality and latency depend on the provider; the 3-search cap trades some depth for speed.

## Testing

`pytest` covers persistence across sessions, timestamp round-trip, the window/log split
(no overlap), prompt contents, and the agent loop (streaming, citations, `pause_turn`
continuation) using a fake client. A manual test plan is in the README.
