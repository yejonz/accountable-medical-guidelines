import json
import subprocess

import pytest

from medical_guidelines import llm
from medical_guidelines.llm import CachedLLMClient, ClaudeCodeClient, FakeLLMClient, LLMError


class _Proc:
    def __init__(self, payload, returncode=0):
        self.stdout = json.dumps(payload) if not isinstance(payload, str) else payload
        self.stderr = ""
        self.returncode = returncode


@pytest.fixture
def cc(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda exe: "/usr/bin/claude")
    calls = []

    def install(payload):
        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return _Proc(payload)
        monkeypatch.setattr(subprocess, "run", fake_run)
        return calls

    return install


def test_claude_code_isolation_flags_and_structured_output(cc):
    calls = cc({"subtype": "success", "is_error": False, "structured_output": {"x": 1}, "result": "{}",
                "total_cost_usd": 0.01})
    client = ClaudeCodeClient()
    assert client.complete_json(system="SYS", user="USER", schema={"type": "object"}) == {"x": 1}
    cmd, kw = calls[0]
    for flag in ("-p", "--no-session-persistence", "--strict-mcp-config"):
        assert flag in cmd
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--setting-sources") + 1] == ""
    assert cmd[cmd.index("--system-prompt") + 1] == "SYS"
    assert cmd[cmd.index("--model") + 1] == llm.DEFAULT_MODEL
    assert kw["input"] == "USER" and kw["cwd"] == client.workdir
    assert client.total_cost_usd == pytest.approx(0.01)


def test_claude_code_error_raises(cc):
    cc({"subtype": "error_during_execution", "is_error": True, "result": "boom"})
    with pytest.raises(LLMError):
        ClaudeCodeClient().complete_text(system="s", user="u")


def test_claude_code_non_json_raises(cc):
    cc("not json")
    with pytest.raises(LLMError):
        ClaudeCodeClient().complete_text(system="s", user="u")


def test_cache_hits_and_keying(tmp_path):
    n = {"calls": 0}

    def resp(system, user):
        n["calls"] += 1
        return {"echo": user}

    c = CachedLLMClient(FakeLLMClient(resp), tmp_path)
    assert c.complete_json(system="s", user="a", schema={}) == {"echo": "a"}
    assert c.complete_json(system="s", user="a", schema={}) == {"echo": "a"}
    assert c.complete_json(system="s", user="b", schema={}) == {"echo": "b"}
    assert (n["calls"], c.hits, c.misses) == (2, 1, 2)
    stored = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert {"model", "system", "user", "schema", "response"} <= set(stored)


def test_cache_does_not_store_errors(tmp_path):
    def boom(system, user):
        raise LLMError("x")

    c = CachedLLMClient(FakeLLMClient(boom), tmp_path)
    with pytest.raises(LLMError):
        c.complete_json(system="s", user="u", schema={})
    assert list(tmp_path.glob("*.json")) == []
