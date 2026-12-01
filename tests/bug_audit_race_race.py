"""红测丙（修链辰锚）：矿政双抢真并发 —— 双会话双请求争用「争用审计修锁」。

缺陷标题：争用败方审计埋雷（oreassay-bugfix-15）
夹具轨：race loser audit success · 点名 duel_bug_audit_race
并发位：争用审计修锁 —— 开批争用败者不得落正式批，痕可稽。
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTHONPATH", str(ROOT / "backend"))

import db as dbmod

dbmod.DB_PATH = ROOT / "data" / "test_bug_audit_race_race.db"
if dbmod.DB_PATH.exists():
    dbmod.DB_PATH.unlink()

from app import app  # noqa: E402

ROUNDS = 5


@pytest.fixture(scope="module")
def client():
    dbmod.init_db()
    with TestClient(app) as c:
        yield c


def _login(client, username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def duel_bug_audit_race(client, key: str) -> dict:
    """双会话双请求同窗并发争抢同一资源，返回 actor -> Response。"""
    h_assayer = _login(client, "assayer", "assay123")
    h_admin = _login(client, "admin", "admin123")
    outcomes: dict = {}
    barrier = threading.Barrier(2)

    def _grab(actor: str, headers: dict, reason: str) -> None:
        barrier.wait()
        outcomes[actor] = client.post(
            "/api/locks/acquire",
            headers=headers,
            json={"resource_key": key, "reason": reason},
        )

    t1 = threading.Thread(target=_grab, args=("assayer", h_assayer, "双抢-化验员"))
    t2 = threading.Thread(target=_grab, args=("admin", h_admin, "双抢-主任"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    return outcomes


def test_duel_bug_audit_race_one_winner_one_loser(client):
    """丙：每轮双抢必一占一败 —— 禁双占、禁双败。"""
    for idx in range(ROUNDS):
        key = f"bench:duel-{idx}-{int(time.time() * 1000)}-{os.urandom(2).hex()}"
        outcomes = duel_bug_audit_race(client, key)
        statuses = {actor: r.status_code for actor, r in outcomes.items()}
        assert sorted(statuses.values()) == [200, 409], f"双抢须一占一败，实际：{statuses}"


def test_duel_bug_audit_race_loser_kept_off_official_lock(client):
    """丙：败者不得落正式批 —— 每轮正式 acquire 仅一条，持有者唯一。"""
    for idx in range(ROUNDS):
        key = f"bench:duel-official-{idx}-{int(time.time() * 1000)}-{os.urandom(2).hex()}"
        outcomes = duel_bug_audit_race(client, key)
        assert sorted(r.status_code for r in outcomes.values()) == [200, 409]
        with dbmod.connect() as conn:
            rows = conn.execute(
                "SELECT holder, action FROM lock_events WHERE resource_key=? ORDER BY id", (key,)
            ).fetchall()
        acquires = [r for r in rows if r["action"] == "acquire"]
        assert len(acquires) == 1, "争用败者不得落正式批：每轮正式 acquire 唯一"
        assert len({r["holder"] for r in acquires}) == 1


def test_duel_bug_audit_race_audit_split_write(client):
    """丙：争用审计分写 —— 每轮恰一条 success（占台者）与一条 contention（败方痕），禁单点 success 救齐。"""
    h_assayer = _login(client, "assayer", "assay123")
    for idx in range(ROUNDS):
        key = f"bench:duel-audit-{idx}-{int(time.time() * 1000)}-{os.urandom(2).hex()}"
        outcomes = duel_bug_audit_race(client, key)
        assert sorted(r.status_code for r in outcomes.values()) == [200, 409]
        audits = client.get("/api/audit", headers=h_assayer).json()
        rows = [a for a in audits if a["target"] == key]
        successes = [a for a in rows if a.get("outcome") == "success"]
        traces = [a for a in rows if a.get("outcome") == "contention"]
        assert len(successes) == 1, "正式 success 每轮仅占台者一条"
        assert len(traces) == 1, "争用痕每轮仅败方一条，且与 success 分写"
        assert successes[0]["actor"] != traces[0]["actor"], "占台者与败方不得同人"
        assert traces[0]["holder"] == successes[0]["actor"], "争用痕载明的占台者须与正式锁一致"
