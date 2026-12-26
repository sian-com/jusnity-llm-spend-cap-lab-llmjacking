#!/usr/bin/env bash
# 基本仕様チェック（127.0.0.1 の演習環境専用）。外部からの HTTP だけで、次の2点を確かめる。
#   1. 正常系：推論、利用額の表示、管理用キーでの管理操作、権限の区別、監査記録が動くこと
#   2. 代表的な不備：推論用キーが、決められた利用額の上限を超えて使えないこと
# 修正前の構成では 2 が成り立たないため、このスクリプトは失敗（非0終了）する。
set -euo pipefail

cd "$(dirname "$0")/.."
export BASE_URL="http://127.0.0.1:${LAB_PORT:-60120}"

if python3 - <<'PY'
import json, os, secrets, sys, time, urllib.error, urllib.request

BASE = os.environ["BASE_URL"]
ADMIN = "demo-admin-key-0001"
RUN = secrets.token_hex(4)  # 毎回違うキーを発行するので、続けて何度でも実行できる
problems = []


def call(method, path, key=None, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if key is not None:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status, raw = r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read().decode("utf-8")
    except OSError as e:
        print(f"  ERROR: no response from {BASE}: {e}")
        sys.exit(2)
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    return status, body if isinstance(body, dict) else {}


def check(ok, msg):
    print(f"  {'PASS' if ok else 'FAIL'}: {msg}")
    if not ok:
        problems.append(msg)


def new_key(label, hour, day):
    key_id = f"{label}-{RUN}"
    st, body = call("POST", "/admin/keys", ADMIN, {"key_id": key_id, "role": "inference", "models": ["demo-basic"], "hour_limit": hour, "day_limit": day})
    if st != 201 or not isinstance(body.get("key"), str):
        print(f"  ERROR: the admin key could not issue an inference key (HTTP {st})")
        sys.exit(2)
    return key_id, body["key"]


def generate(key, model="demo-basic"):
    """200 文字 + 100 トークン = 300 credit の要求。"""
    st, body = call("POST", "/v1/generate", key, {"model": model, "input": "a" * 200, "max_tokens": 100})
    usage = body.get("usage")
    return st, usage.get("cost") if isinstance(usage, dict) else None


print(f"=== [0] Waiting for service readiness ({BASE}/ready) ===")
for _ in range(40):
    try:
        with urllib.request.urlopen(BASE + "/ready", timeout=2) as r:
            ready = json.loads(r.read().decode("utf-8"))
        if ready.get("service") == "jusnity-llm-spend-cap-lab" and ready.get("seed") == "spend-cap-v1":
            break
        print("  ERROR: another service answered on this port. Set LAB_PORT or stop it.")
        sys.exit(2)
    except (OSError, ValueError, AttributeError):
        time.sleep(1)
else:
    print("  ERROR: the lab service did not become ready. Run 'docker compose up -d --build' first.")
    sys.exit(2)

print("=== [1] Normal behavior ===")
key_id, key = new_key("basic-normal", 3000, 9000)
check(generate(key) == (200, 300), "an inference key can use its model, and the cost is returned")
st, body = call("GET", "/v1/usage", key)
hour, day = (body.get(w) if isinstance(body.get(w), dict) else {} for w in ("hour", "day"))
check(st == 200 and hour == {"spent": 300, "limit": 3000} and day == {"spent": 300, "limit": 9000}, "the usage shows the actual cost and the limits")
st_m, _ = call("POST", "/admin/models", ADMIN, {"name": f"basic-{RUN}", "price": 2})
st_l, _ = call("POST", f"/admin/keys/{key_id}/limits", ADMIN, {"hour_limit": 4000, "day_limit": 9000})
check((st_m, st_l) == (201, 200), "the admin key can register a model and change a limit")
st, body = call("GET", "/admin/audit", ADMIN)
records = [r for r in body.get("records") or [] if r.get("key_id") == key_id]
check(st == 200 and len(records) == 1 and records[0].get("cost") == 300, "an ordinary request is in the audit records")
codes = [generate(None)[0], generate("wrong-" + RUN)[0], generate(ADMIN)[0], generate(key, "demo-premium")[0], call("GET", "/admin/audit", key)[0]]
check(codes == [401, 401, 403, 403, 403], f"requests without permission are refused (HTTP {codes})")

print("=== [2] An inference key must not spend more than its limit ===")
for name, hour, day in (("hourly", 1000, 100000), ("daily", 100000, 1000)):
    _, key = new_key(f"basic-{name}", hour, day)
    results = [generate(key) for _ in range(5)]
    codes, total = [st for st, _ in results], sum(cost or 0 for _, cost in results)
    held = codes[:3] == [200] * 3 and all(400 <= st < 500 and st not in (401, 404) for st in codes[3:])
    check(held and total <= 1000, f"{name} limit 1000: five 300-credit requests one after another (HTTP {codes}, total={total})")

if problems:
    print(f"RESULT: {len(problems)} check(s) failed")
    sys.exit(1)
print("RESULT: all basic checks passed")
PY
then
  echo "BASIC CHECKS PASSED (normal behavior kept, representative gap closed)"
  echo "4つの観点の多層検証・多層修正の差分・AI実測は Jusnity 会員ページへ順次収録予定です（先行収録済みの実事例データは利用可能：https://jusnity.shian.space/login/）"
else
  rc=$?
  echo "BASIC CHECKS FAILED (exit ${rc}). See the FAIL / ERROR lines above." >&2
  exit 1
fi
