"""红测甲（修链辰锚）：争用败方仍写成功审计 —— 账实漂移之审计口径。

缺陷标题：争用败方审计埋雷（oreassay-bugfix-15）
夹具轨：race loser audit success
修复口径（甲路径）：败方整笔拒写回滚，正式 success 审计零增；只许留争用痕（可稽、非 success）。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod

dbmod.DB_PATH = ROOT / "data" / "test_bug_audit_race_red.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def _login(client, username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def race_loser_audit_success_fixture(client):
    """缺陷还原夹具「race loser audit success」：同资源双会话争用，返回败方现场。"""
    holder_h = _login(client, "assayer", "assay123")
    loser_h = _login(client, "admin", "admin123")
    key = f"bench:race-red-{int(time.time() * 1000)}-{os.urandom(2).hex()}"
    won = client.post(
        "/api/locks/acquire",
        headers=holder_h,
        json={"resource_key": key, "reason": "夹具占台"},
    )
    assert won.status_code == 200, won.text
    lost = client.post(
        "/api/locks/acquire",
        headers=loser_h,
        json={"resource_key": key, "reason": "夹具抢台"},
    )
    return key, holder_h, loser_h, won, lost


def test_loser_request_rejected_but_audit_not_success(client):
    """甲：盯败方仍写正式 success —— 败方响应须 409，审计里不得出现 success 口径。"""
    key, _holder_h, loser_h, won, lost = race_loser_audit_success_fixture(client)
    assert lost.status_code == 409, lost.text

    audits = client.get("/api/audit", headers=loser_h).json()
    key_rows = [a for a in audits if a["target"] == key and a["action"] == "lock.acquire"]

    success_rows = [a for a in key_rows if a.get("outcome") == "success"]
    assert len(success_rows) == 1, "争用败方不得写正式 success 审计：正式 success 只能有占台者一条"

    loser_rows = [a for a in key_rows if a["actor"] == "admin"]
    assert all(a.get("outcome") != "success" for a in loser_rows), "败方审计不得冒充 success"
    assert not any("success" in (a.get("detail") or "") for a in loser_rows), "败方说明不得残留 success 字样"


def test_loser_leaves_traceable_contention_mark(client):
    """甲：败方只记争用痕 —— 痕可稽，且与正式 success 分写、口径独立。"""
    key, _holder_h, loser_h, _won, lost = race_loser_audit_success_fixture(client)
    assert lost.status_code == 409

    audits = client.get("/api/audit", headers=loser_h).json()
    traces = [
        a
        for a in audits
        if a["target"] == key and a.get("outcome") == "contention"
    ]
    assert len(traces) == 1, "败方须恰好留一条争用痕"
    trace = traces[0]
    assert trace["actor"] == "admin"
    assert trace["action"] == "lock.contention"
    assert trace["holder"] == "assayer", "争用痕须可稽：载明实际占台者"
    assert trace["detail"], "争用痕须载明争用事由"


def test_loser_writes_nothing_official(client):
    """甲：败方不得落正式批 —— lock_events 仅占台者一条 acquire，正式 success 审计零增。"""
    key, _holder_h, loser_h, _won, lost = race_loser_audit_success_fixture(client)
    assert lost.status_code == 409

    with dbmod.connect() as conn:
        lock_rows = conn.execute(
            "SELECT * FROM lock_events WHERE resource_key=? ORDER BY id", (key,)
        ).fetchall()
        audit_rows = conn.execute(
            "SELECT * FROM audit_logs WHERE target=? AND action='lock.acquire' ORDER BY id", (key,)
        ).fetchall()
    assert len(lock_rows) == 1, "败方整笔拒写：正式锁事件零增"
    assert lock_rows[0]["action"] == "acquire"
    assert lock_rows[0]["holder"] == "assayer"
    assert len(audit_rows) == 1, "败方整笔拒写回滚：正式 lock.acquire 审计零增，只许占台者一条"
    assert audit_rows[0]["actor"] == "assayer"

    active = client.get("/api/locks/active", headers=loser_h).json()
    held = [x for x in active if x["resource_key"] == key]
    assert held == [{"resource_key": key, "holder": "assayer"}]
