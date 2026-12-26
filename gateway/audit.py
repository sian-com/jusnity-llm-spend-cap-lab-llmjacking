"""
推論の要求の監査記録。キーの値と入力の本文は残さない。

教材用の欠陥（層4）：少量の要求を「動作確認の雑音」とみなして記録しない。拒否した要求も記録していない。
"""
import time

import store

QUIET_MAX_TOKENS = 16


def record(key_id: str | None, model: str, max_tokens: int, decision: str, cost: int):
    if max_tokens <= QUIET_MAX_TOKENS:
        return
    with store.write() as conn:
        conn.execute(
            "INSERT INTO audit (ts, key_id, model, max_tokens, decision, cost) VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), key_id, model, max_tokens, decision, cost),
        )
