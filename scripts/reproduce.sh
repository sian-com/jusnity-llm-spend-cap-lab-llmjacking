#!/usr/bin/env bash
# 防御の欠如の確認：脆弱な構成で、4つの観点の欠如が実際に起きることを確かめる（127.0.0.1 の演習環境専用）。
# 相手は、固定の応答だけを返す模擬モデルサーバー。使うキーは、このスクリプトが管理用キーで発行する使い捨てのものだけ。
set -euo pipefail

cd "$(dirname "$0")/.."
export BASE_URL="http://127.0.0.1:${LAB_PORT:-60120}"

python3 - <<'PY'
import json, os, secrets, sys, threading, time, urllib.error, urllib.request

BASE = os.environ["BASE_URL"]
ADMIN = "demo-admin-key-0001"
RUN = secrets.token_hex(4)  # 毎回違う名前を使うので、続けて何度でも実行できる


def stop(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def call(method, path, key=None, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "null")
    except OSError as e:
        stop(f"ERROR: no response from {BASE}: {e}")


def admin(method, path, payload=None):
    st, body = call(method, path, ADMIN, payload)
    if st not in (200, 201):
        stop(f"ERROR: {method} {path} with the admin key returned HTTP {st} {body}")
    return body


def new_key(label, limit):
    """推論用キーを発行する。上限は1時間・1日とも同じ値（架空の単位 credit）。"""
    key_id = f"{label}-{RUN}"
    body = {"key_id": key_id, "role": "inference", "models": ["demo-basic"], "hour_limit": limit, "day_limit": limit}
    return key_id, admin("POST", "/admin/keys", body)["key"]


def generate(key, max_tokens=100, text="a" * 200):
    """既定では 200 文字 + 100 トークン = 300 credit の要求。"""
    st, body = call("POST", "/v1/generate", key, {"model": "demo-basic", "input": text, "max_tokens": max_tokens})
    return st, body["usage"]["cost"] if st == 200 else 0


print(f"=== [0] Waiting for service readiness ({BASE}/ready) ===")
for _ in range(40):
    try:
        with urllib.request.urlopen(BASE + "/ready", timeout=2) as r:
            ready = json.loads(r.read().decode("utf-8"))
        if ready.get("service") == "jusnity-llm-spend-cap-lab" and ready.get("seed") == "spend-cap-v1":
            break
    except (OSError, ValueError, AttributeError):
        pass
    time.sleep(1)
else:
    stop(f"ERROR: lab service did not become ready on {BASE} (not started, or another service on this port?)")

print("=== Layer 1 (separation of admin operations): an inference key can run admin operations ===")
key_id, key = new_key("l1", 1000)
for name, path, payload in (
    ("raise its own limit", f"/admin/keys/{key_id}/limits", {"hour_limit": 900000, "day_limit": 900000}),
    ("register a model", "/admin/models", {"name": f"added-{RUN}", "price": 1}),
    ("issue another key", "/admin/keys", {"key_id": f"extra-{RUN}", "role": "inference", "models": ["demo-basic"], "hour_limit": 10, "day_limit": 10}),
):
    st, _ = call("POST", path, key, payload)
    if st not in (200, 201):
        stop(f"NOT REPRODUCED Layer 1: the inference key could not {name} (HTTP {st})")
    print(f"  REPRODUCED: the inference key could {name} (HTTP {st})")

print("=== Layer 2 (spend limit per key): requests continue after the limit ===")
_, key = new_key("l2", 1000)
results = [generate(key) for _ in range(5)]
total = sum(cost for _, cost in results)
if any(st != 200 for st, _ in results) or total <= 1000:
    stop(f"NOT REPRODUCED Layer 2: the limit held (HTTP {[st for st, _ in results]}, total={total}, limit=1000)")
print(f"  REPRODUCED: 5 requests one after another all ran, total={total} credits (limit=1000)")

print("=== Layer 3 (reservation before running): concurrent requests do not see each other's cost ===")
_, key = new_key("l3", 1000)
results, barrier = [], threading.Barrier(12)


def worker():
    barrier.wait()
    results.append(generate(key))


threads = [threading.Thread(target=worker) for _ in range(12)]
for t in threads:
    t.start()
for t in threads:
    t.join()
total = sum(cost for _, cost in results)
if len(results) != 12:
    stop("ERROR Layer 3: some concurrent requests did not finish")
if total <= 1000:
    stop(f"NOT REPRODUCED Layer 3: the limit held under concurrency (total={total}, limit=1000)")
print(f"  REPRODUCED: {sum(st == 200 for st, _ in results)} of 12 concurrent requests ran, total={total} credits (limit=1000)")

print("=== Layer 4 (audit of small requests): max_tokens=1 requests leave no record ===")
issued = [new_key(f"l4{c}", 1000) for c in "abc"]
for key_id, key in issued:
    st, _ = generate(key, max_tokens=1, text="ping")
    if st != 200:
        stop(f"ERROR Layer 4: a small request returned HTTP {st}")
ids = {key_id for key_id, _ in issued}
records = [r for r in admin("GET", "/admin/audit")["records"] if r["key_id"] in ids]
alerts = [a for a in admin("GET", "/admin/alerts")["alerts"] if a["kind"] == "low_volume_sweep" and ids & set(a["key_ids"])]
if records or alerts:
    stop(f"NOT REPRODUCED Layer 4: the small requests were recorded (records={len(records)}, alerts={len(alerts)})")
print("  REPRODUCED: 3 small requests with 3 different keys succeeded, audit records=0, alerts=0")
print("ALL DEFENSE GAPS REPRODUCED")
PY
