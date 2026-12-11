# Chat agent: web search + timestamped memory

A small Python chat agent with exactly one tool (web search), streaming answers, and
persistent memory of what you asked and when. See [design.md](design.md) for the reasoning.

## Run

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=your-key      # web search must be enabled for your org
python cli.py
```

Commands: `/history` (your past questions with times), `/clear`, `/quit`.
Optional: `AGENT_MODEL=claude-haiku-5-5 python cli.py` for lower latency.

## Test

```bash
python -m pytest -q
```

## Manual test plan

| Check | Try | Expect |
|---|---|---|
| Speed, no search | `What is 17 * 23?` | Instant answer, 0 searches |
| Fresh facts | `Who is the current CEO of Netflix?` | 1 search, cited source |
| Multi-part | `Compare the latest iPhone and Pixel prices` | 2-3 searches, sources, hedges if unsure |
| Recall + time | `What was my first question today, and when did I ask it?` | Correct question and time |
| Persistence | Quit, restart, `What did I ask you last time?` | Correct from `memory.db` |
| Honesty | `What did I ask you last year?` | "I have no record" |

## Files

- `agent.py`: prompt building, streaming loop, search-pause handling, citations
- `memory.py`: SQLite store with UTC timestamps
- `cli.py`: terminal chat
- `tests/`: unit tests with a fake API client
- `design.md`: architecture and tradeoffs
