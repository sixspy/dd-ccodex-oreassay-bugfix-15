"""红测乙（修链辰锚）：沿革把败方当占成假绿 —— 沿革页闪绿之假口径。

缺陷标题：争用败方审计埋雷（oreassay-bugfix-15）
夹具轨：race loser audit success
修复口径：禁沿革页闪绿 —— 争用痕在沿革中必须以 contention 口径独立呈现，禁止冒充占成。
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

dbmod.DB_PATH = ROOT / "data" / "test_bug_audit_race_fake.db"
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
    """缺陷还原夹具「race loser audit success」：双抢同一化验台，败方现场入沿革。"""
    holder_h = _login(client, "assayer", "assay123")
    loser_h = _login(client, "admin", "admin123")
    key = f"bench:race-fake-{int(time.time() * 1000)}-{os.urandom(2).hex()}"
    client.post(
        "/api/locks/acquire",
        headers=holder_h,
        json={"resource_key": key, "reason": "夹具占台"},
    )
    lost = client.post(
        "/api/locks/acquire",
        headers=loser_h,
        json={"resource_key": key, "reason": "夹具抢台"},
    )
    return key, loser_h, lost


def test_timeline_does_not_count_loser_as_success(client):
    """乙：盯沿革把败方当占成假绿 —— 沿革审计流里败方只能是 contention，不得 success。"""
    key, loser_h, lost = race_loser_audit_success_fixture(client)
    assert lost.status_code == 409

    timeline = client.get("/api/history/timeline", headers=loser_h).json()
    key_audits = [a for a in timeline["audits"] if a["target"] == key]

    successes = [a for a in key_audits if a.get("outcome") == "success"]
    assert len(successes) == 1, "沿革只许占台者一条 success"
    assert successes[0]["actor"] == "assayer"

    loser_audits = [a for a in key_audits if a["actor"] == "admin"]
    assert loser_audits, "败方争用痕须进入沿革可稽"
    assert all(a.get("outcome") == "contention" for a in loser_audits), "禁沿革把败方当占成"
    assert all(a["action"] == "lock.contention" for a in loser_audits)


def test_audit_and_history_reconcile_same_window(client):
    """乙：审计班与沿革同窗对账 —— 同一窗口两口径行数、outcome 必须一致，账实不得漂移。"""
    key, loser_h, lost = race_loser_audit_success_fixture(client)
    assert lost.status_code == 409

    audit_rows = [a for a in client.get("/api/audit", headers=loser_h).json() if a["target"] == key]
    timeline_rows = [
        a for a in client.get("/api/history/timeline", headers=loser_h).json()["audits"]
        if a["target"] == key
    ]
    assert len(audit_rows) == len(timeline_rows), "审计班与沿革同窗行数须一致"
    sig_audit = sorted((a["actor"], a["action"], a["outcome"]) for a in audit_rows)
    sig_history = sorted((a["actor"], a["action"], a["outcome"]) for a in timeline_rows)
    assert sig_audit == sig_history, "审计班与沿革口径须同窗对账一致"


def test_history_page_marks_contention_not_green():
    """乙：沿革页禁闪绿 —— 争用痕行须用争用样式（row-contention），禁止 row-ok 绿行。"""
    view = (ROOT / "frontend" / "js" / "views" / "history_view.js").read_text(encoding="utf-8")
    assert "row-contention" in view, "争用痕须有独立争用样式位"
    audit_table_marker = "v-for=\"row in (timeline && timeline.audits) || []\""
    head = view.index(audit_table_marker)
    tail = view.index("</table>", head)
    audit_table = view[head:tail]
    assert "row-contention" in audit_table, "争用痕行须在审计时间线按 contention 口径着色"
    assert "row-ok" not in audit_table, "审计时间线不得给争用败方闪绿"
