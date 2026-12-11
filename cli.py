"""Terminal chat. Commands: /history  /clear  /quit"""
import sys

from agent import Agent, fmt_ts


def main() -> None:
    agent = Agent()
    print("Chat agent ready (web search + memory). /history, /clear, /quit")
    while True:
        try:
            q = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        if q == "/quit":
            break
        if q == "/clear":
            agent.memory.clear()
            print("memory cleared")
            continue
        if q == "/history":
            for m in agent.memory.recent(50):
                if m.role == "user":
                    print(f"[{fmt_ts(m.ts)}] {m.content}")
            continue
        print("agent> ", end="", flush=True)
        try:
            r = agent.ask(q, on_text=lambda s: print(s, end="", flush=True))
        except Exception as e:  # keep the session alive on API/network errors
            print(f"\n[error] {e}", file=sys.stderr)
            continue
        print()
        for title, url in r.sources:
            print(f"  source: {title} - {url}")
        ft = f"{r.first_token_s:.1f}s" if r.first_token_s is not None else "n/a"
        print(f"  ({r.searches} searches, first token {ft}, total {r.total_s:.1f}s)")


if __name__ == "__main__":
    main()
