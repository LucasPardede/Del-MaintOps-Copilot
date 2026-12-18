"""
Test Suite 13: ReAct Agent Streaming, Retry/Backoff & HITL Confirmation (Milestone 5)
-------------------------------------------------------------------------------------
Menguji method `DelMaintOpsAgent.astream(...)` menggunakan FakeGenAIClient (pola test_11)
serta FastMCP server asli:
1. Urutan event lengkap (status, tool_start, tool_end, step, token, done).
2. Streaming token via `generate_content_stream` dan fallback pseudo-stream via `generate_content`.
3. Hook `confirm_write`: penolakan menghasilkan `USER_DECLINED` tanpa eksekusi DB; `None` mengeksekusi langsung.
4. Retry/backoff eksponensial pada error sementara (429/503/TimeoutError) & error ramah saat gagal total.
5. OOD intent guard menghasilkan `done` secara deterministik tanpa memanggil model.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import agent_core  # noqa: E402
from agent_core import DelMaintOpsAgent  # noqa: E402
from mcp_server import FacilityOpsStore, set_ops_store  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_ops_store(tmp_path):
    store = FacilityOpsStore(db_path=tmp_path / "stream_ops.db")
    set_ops_store(store)
    yield store
    set_ops_store(None)  # type: ignore[arg-type]


def _fake_response(parts):
    content = SimpleNamespace(role="model", parts=parts)
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], function_calls=[], text="")


def _thought(txt: str):
    return SimpleNamespace(thought=True, text=txt, function_call=None)


def _call(name: str, args: dict):
    return SimpleNamespace(thought=False, text=None, function_call=SimpleNamespace(name=name, args=args))


def _answer(txt: str):
    return SimpleNamespace(thought=False, text=txt, function_call=None)


class FakeVectorStore:
    def search(self, query: str, k: int = 3, where=None, threshold: float = 0.35):
        chunk = SimpleNamespace(
            id="SOP-01-c000",
            text="Judul: Penanganan Proyektor/Infokus Rusak. SLA 2 jam.",
            similarity=0.78,
            distance=0.22,
            metadata={
                "doc_id": "SOP-01",
                "title": "Penanganan Proyektor/Infokus Rusak",
                "doc_type": "sop",
                "category": "proyektor",
                "default_urgency": "tinggi",
                "sla_hours": 2,
            },
        )
        return SimpleNamespace(
            query=query, results=[chunk], top_similarity=0.78, threshold=threshold, rejected=False
        )


class FakeNonStreamingClient:
    """FakeGenAIClient tanpa `generate_content_stream` untuk menguji fallback pseudo-stream."""

    def __init__(self, responses: List[Any]):
        self._responses = list(responses)
        self.calls = []

        class _Models:
            def __init__(self, outer):
                self._outer = outer

            def generate_content(self, **kwargs):
                self._outer.calls.append(kwargs)
                if not self._outer._responses:
                    return _fake_response([_answer("Selesai.")])
                item = self._outer._responses.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item

        self.models = _Models(self)


class FakeStreamingClient:
    """FakeGenAIClient dengan `generate_content_stream` bertahap per chunk."""

    def __init__(self, streams: List[Any]):
        self._streams = list(streams)
        self.calls = []

        class _Models:
            def __init__(self, outer):
                self._outer = outer

            def generate_content_stream(self, **kwargs):
                self._outer.calls.append(kwargs)
                item = self._outer._streams.pop(0)
                if isinstance(item, Exception):
                    raise item

                def _gen():
                    for ch in item:
                        if isinstance(ch, Exception):
                            raise ch
                        yield ch

                return _gen()

            def generate_content(self, **kwargs):
                raise AssertionError("generate_content tidak seharusnya dipanggil saat stream berhasil")

        self.models = _Models(self)


async def _collect(agen):
    events = []
    async for ev in agen:
        events.append(ev)
    return events


def test_astream_event_order_with_real_streaming():
    stream_client = FakeStreamingClient([
        [
            _fake_response([_thought("Cari SOP proyektor dulu.")]),
            _fake_response([_answer("Teks pra-tool dianggap thought"), _call("search_sop_knowledge_base", {"query": "proyektor mati"})]),
        ],
        [
            _fake_response([_answer("Berdasarkan ")]),
            _fake_response([_answer("[SOP-01 - Penanganan Proyektor/Infokus Rusak], ")]),
            _fake_response([_answer("SLA adalah 2 jam.")]),
        ],
    ])

    agent = DelMaintOpsAgent(genai_client=stream_client, vector_store=FakeVectorStore())
    events = asyncio.run(_collect(agent.astream("Proyektor Kelas 711 mati, berapa SLA-nya?")))

    types_seq = [e["type"] for e in events]
    assert types_seq[0] == "status" and events[0]["stage"] == "guard"
    assert "tool_start" in types_seq
    assert "tool_end" in types_seq
    assert "step" in types_seq
    assert "token" in types_seq
    assert types_seq[-1] == "done"

    # Pastikan urutan token hanya dari jawaban akhir dan menggabungkan delta secara presisi
    token_texts = [e["text"] for e in events if e["type"] == "token"]
    assert token_texts == [
        "Berdasarkan ",
        "[SOP-01 - Penanganan Proyektor/Infokus Rusak], ",
        "SLA adalah 2 jam.",
    ]

    # Cek urutan step & tool_start/tool_end
    idx_tool_start = types_seq.index("tool_start")
    idx_tool_end = types_seq.index("tool_end")
    idx_first_token = types_seq.index("token")
    assert idx_tool_start < idx_tool_end < idx_first_token

    done_res = events[-1]["result"]
    assert done_res.terminated_reason == "completed"
    assert done_res.final_answer == "Berdasarkan [SOP-01 - Penanganan Proyektor/Infokus Rusak], SLA adalah 2 jam."
    assert any(c["doc_id"] == "SOP-01" and c["cited_in_answer"] for c in done_res.citations)


def test_astream_fallback_pseudo_stream_when_stream_missing():
    non_stream = FakeNonStreamingClient([
        _fake_response([_call("check_ticket_status", {"ticket_id": "TK-020"})]),
        _fake_response([_answer("Tiket TK-020 berada di Labkom 725 dengan status Verified saat ini.")]),
    ])

    agent = DelMaintOpsAgent(genai_client=non_stream, vector_store=FakeVectorStore())
    events = asyncio.run(_collect(agent.astream("Cek status TK-020")))

    tokens = [e["text"] for e in events if e["type"] == "token"]
    assert len(tokens) >= 2
    assert "".join(tokens).strip() == "Tiket TK-020 berada di Labkom 725 dengan status Verified saat ini."
    assert events[-1]["type"] == "done"
    assert events[-1]["result"].iterations_used == 2


def test_astream_confirm_write_declined_blocks_db_mutation(isolated_ops_store):
    before = isolated_ops_store.list_tickets(ticket_id="TK-020")
    assert before[0]["status"] == "Verified"

    seen_confirm = []

    async def decline_write(tool_name: str, args: dict) -> bool:
        seen_confirm.append((tool_name, args))
        return False

    client = FakeNonStreamingClient([
        _fake_response([
            _thought("Coba tugaskan TECH-01 ke TK-020."),
            _call("update_ticket_status", {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-01"}),
        ]),
        _fake_response([
            _answer("Aksi pembaruan tiket TK-020 dibatalkan sesuai keputusan pengguna."),
        ]),
    ])

    agent = DelMaintOpsAgent(genai_client=client, vector_store=FakeVectorStore())
    events = asyncio.run(_collect(agent.astream("Tugaskan TECH-01 ke TK-020", confirm_write=decline_write)))

    assert len(seen_confirm) == 1
    assert seen_confirm[0][0] == "update_ticket_status"

    steps = [e["step"] for e in events if e["type"] == "step"]
    assert steps[0].is_error is True
    assert steps[0].observation["error"]["code"] == "USER_DECLINED"

    tool_end = next(e for e in events if e["type"] == "tool_end")
    assert tool_end["ok"] is False

    # Status di SQLite tidak berubah
    after = isolated_ops_store.list_tickets(ticket_id="TK-020")
    assert after[0]["status"] == "Verified"
    assert "dibatalkan" in events[-1]["result"].final_answer.lower()


def test_astream_confirm_write_none_executes_write_tool(isolated_ops_store):
    client = FakeNonStreamingClient([
        _fake_response([
            _call("update_ticket_status", {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-01"}),
        ]),
        _fake_response([_answer("TK-020 berhasil ditugaskan ke TECH-01.")]),
    ])
    agent = DelMaintOpsAgent(genai_client=client, vector_store=FakeVectorStore())
    events = asyncio.run(_collect(agent.astream("Tugaskan TECH-01 ke TK-020", confirm_write=None)))

    after = isolated_ops_store.list_tickets(ticket_id="TK-020")
    assert after[0]["status"] == "Assigned"
    assert after[0]["assigned_tech_id"] == "TECH-01"
    assert events[-1]["result"].terminated_reason == "completed"


def test_astream_retry_on_transient_errors_and_friendly_failure(monkeypatch):
    sleep_calls = []

    async def fast_sleep(delay: float):
        sleep_calls.append(delay)

    monkeypatch.setattr(agent_core.asyncio, "sleep", fast_sleep)

    class _Http429(Exception):
        status_code = 429

    # 2 kegagalan sementara lalu sukses pada percobaan ke-3
    retrying_stream = FakeStreamingClient([
        _Http429("rate limit"),
        TimeoutError("temporary timeout"),
        [_fake_response([_answer("Berhasil setelah retry.")])],
    ])
    agent = DelMaintOpsAgent(genai_client=retrying_stream, vector_store=FakeVectorStore())
    events = asyncio.run(_collect(agent.astream("Cek info fasilitas")))

    assert len(sleep_calls) == 2
    assert events[-1]["type"] == "done"
    assert events[-1]["result"].final_answer == "Berhasil setelah retry."
    assert not any(e["type"] == "error" for e in events)

    # Semua percobaan habis -> error ramah, tidak melempar exception ke UI
    sleep_calls.clear()
    failing_stream = FakeStreamingClient([_Http429("rate limit") for _ in range(agent_core.MAX_RETRY_ATTEMPTS)])
    agent_fail = DelMaintOpsAgent(genai_client=failing_stream, vector_store=FakeVectorStore())
    fail_events = asyncio.run(_collect(agent_fail.astream("Cek info fasilitas")))

    assert len(sleep_calls) == agent_core.MAX_RETRY_ATTEMPTS - 1
    err_ev = next(e for e in fail_events if e["type"] == "error")
    assert err_ev["recoverable"] is True
    assert "429" in err_ev["message"]
    assert fail_events[-1]["type"] == "done"
    assert fail_events[-1]["result"].terminated_reason == "llm_error"


def test_astream_ood_guard_yields_done_without_calling_model():
    client = FakeStreamingClient([])
    agent = DelMaintOpsAgent(genai_client=client, vector_store=FakeVectorStore())
    events = asyncio.run(_collect(agent.astream("harga tiket pesawat Jakarta ke Medan")))

    assert len(client.calls) == 0
    assert [e["type"] for e in events] == ["status", "done"]
    assert events[0]["stage"] == "guard"
    res = events[1]["result"]
    assert res.rejected_ood is True
    assert res.terminated_reason == "ood_intent_guard"
    assert res.steps == []
