"""审计日志只读。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from auth import current_user
from db import connect, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/audit", tags=["audit"])

# BUGFIX-15 修复口径：争用痕（lock.contention）独立成档，禁与 success 混读冒充占成。
CONTENTION_ACTION = "lock.contention"


def _holder_of(conn, resource_key: str) -> str | None:
    row = conn.execute(
        """
        SELECT holder FROM lock_events
        WHERE resource_key=? AND action='acquire'
        AND id > COALESCE(
          (SELECT MAX(id) FROM lock_events WHERE resource_key=? AND action='release'), 0
        )
        ORDER BY id DESC LIMIT 1
        """,
        (resource_key, resource_key),
    ).fetchone()
    return row["holder"] if row else None


def classify_audit(conn, row) -> dict:
    """给审计行补 outcome 口径：success 与 contention 分档，争用痕附可稽占台者。"""
    item = row_to_dict(row)
    if item["action"] == CONTENTION_ACTION:
        item["outcome"] = "contention"
        item["holder"] = _holder_of(conn, item["target"]) or ""
    else:
        item["outcome"] = "success"
        item["holder"] = ""
    return item


@router.get("")
def list_audit(
    user=Depends(current_user),
    action: str | None = Query(None),
    limit: int = Query(200, le=500),
):
    # BUGFIX-15 修复：败方争用痕按 contention 口径透出，不再原样当占成 success。
    with connect() as conn:
        q = "SELECT * FROM audit_logs WHERE 1=1"
        args: list = []
        if action:
            q += " AND action LIKE ?"
            args.append(f"%{action}%")
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return [classify_audit(conn, r) for r in conn.execute(q, args).fetchall()]
