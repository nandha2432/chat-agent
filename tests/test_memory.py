import os, sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from memory import Memory
import agent as A


def test_persistence_and_order(tmp_path):
    p = str(tmp_path / "m.db")
    m = Memory(p)
    m.add("user", "q1"); m.add("assistant", "a1")
    m2 = Memory(p)  # new connection = new session
    assert [x.content for x in m2.recent(10)] == ["q1", "a1"]


def test_timestamp_roundtrip(tmp_path):
    m = Memory(str(tmp_path / "m.db"))
    t = datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)
    m.add("user", "hi", t)
    assert m.recent(1)[0].ts == t


def test_older_questions_excludes_window(tmp_path):
    m = Memory(str(tmp_path / "m.db"))
    for i in range(30):
        m.add("user", f"q{i}"); m.add("assistant", f"a{i}")
    old = [x.content for x in m.older_questions(skip_recent=A.WINDOW)]
    assert old[0] == "q0" and "q29" not in old
    recent = [x.content for x in m.recent(A.WINDOW)]
    assert not set(old) & set(recent)


def test_prompt_contains_time_and_log(tmp_path):
    m = Memory(str(tmp_path / "m.db"))
    for i in range(30):
        m.add("user", f"question {i}", datetime.now(timezone.utc) - timedelta(days=1))
        m.add("assistant", "ok")
    sysmsg = A.build_system(m)
    assert "Current local time" in sysmsg[1]["text"]
    assert "question 0" in sysmsg[1]["text"]
    msgs = A.build_messages(m, "new?", datetime.now().astimezone())
    assert msgs[-1]["role"] == "user" and msgs[-1]["content"].endswith("new?")


class FakeStream:
    def __init__(self, stop): self.stop = stop
    def __enter__(self): return self
    def __exit__(self, *a): pass
    @property
    def text_stream(self): yield "Hello "; yield "world"
    def get_final_message(self):
        cite = SimpleNamespace(url="https://x.test", title="X")
        blocks = [SimpleNamespace(type="server_tool_use"),
                  SimpleNamespace(type="text", text="Hello world", citations=[cite])]
        return SimpleNamespace(content=blocks, stop_reason=self.stop)


def test_agent_roundtrip_and_pause(tmp_path):
    stops = iter(["pause_turn", "end_turn"])
    client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **k: FakeStream(next(stops))))
    ag = A.Agent(memory=Memory(str(tmp_path / "m.db")), client=client)
    r = ag.ask("hi")
    assert r.sources == [("X", "https://x.test")] and r.searches == 2
    assert [m.role for m in ag.memory.recent(5)] == ["user", "assistant"]
