"""
キーごとの利用額（架空の単位 credit）と上限。

教材用の欠陥：
- 上限を超えても通知（budget_notice）を残すだけで、要求を止めない（層2）。
- 上限が書かれていないキーは、上限なしになる（層2）。
- 利用額を、モデルの応答を受け取った後に足す。応答待ちの要求の費用は、どこにも表れない（層3）。
"""
import os
import time

import store

WINDOWS = {"hour": int(os.environ.get("HOUR_SECONDS") or 3600), "day": 86400}


def limits_for(key: dict) -> dict:
    return {"hour": key["hour_limit"], "day": key["day_limit"]}


def spent(conn, key_id: str, window: str) -> int:
    """いまから1時間（1日）前までの利用額の合計。"""
    since = time.time() - WINDOWS[window]
    return conn.execute("SELECT coalesce(sum(cost), 0) FROM usage WHERE key_id = ? AND ts > ?", (key_id, since)).fetchone()[0]


def record(key: dict, cost: int):
    """モデルを実行した後に、実際の費用を足す。"""
    with store.write() as conn:
        conn.execute("INSERT INTO usage (key_id, ts, cost) VALUES (?, ?, ?)", (key["key_id"], time.time(), cost))
        for window, limit in limits_for(key).items():
            if limit is not None and spent(conn, key["key_id"], window) > limit:
                conn.execute("INSERT INTO alerts (ts, kind, key_ids) VALUES (?, 'budget_notice', json_array(?))", (time.time(), key["key_id"]))
                break


def summary(key: dict) -> dict:
    with store.read() as conn:
        return {w: {"spent": spent(conn, key["key_id"], w), "limit": limit} for w, limit in limits_for(key).items()}
