"""
架空のモデルゲートウェイ（非公式の教材・脆弱な構成）。

推論用キーで POST /v1/generate を受け、模擬モデルサーバーへ中継する。費用は架空の単位 credit で数える。
教材用の欠陥：
  層1 モデル・キー・上限の管理操作が、キーの役割を確かめていない（このファイル）
  層2 利用額の上限が通知だけで、要求を止めない（budget.py）
  層3 利用額を実行の後に足すため、並行する要求どうしが互いの費用を知らない（budget.py とこのファイル）
  層4 少量の要求と、拒否した要求が監査記録に残らない（audit.py とこのファイル）
"""
import json
import os
import re
import secrets
import socket
import sqlite3
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import audit
import budget
import store

SERVICE = "jusnity-llm-spend-cap-lab"
INSTANCE = socket.gethostname()
MODEL_URL = os.environ["MODEL_URL"]
PROVIDER_KEY = os.environ["PROVIDER_KEY"]
MAX_BODY = 64 * 1024
MAX_TOKENS = 4000
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")


class ApiError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


def is_int(value, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def is_name(value) -> bool:
    return isinstance(value, str) and NAME.fullmatch(value) is not None


def limit_value(body: dict, field: str) -> int | None:
    value = body.get(field)
    if value is not None and not is_int(value, 0, 10**9):
        raise ApiError(400, "invalid_limit")
    return value


def call_model(req: dict) -> dict:
    out = urllib.request.Request(
        MODEL_URL + "/generate", data=json.dumps(req).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "X-Provider-Key": PROVIDER_KEY},
    )
    try:
        with urllib.request.urlopen(out, timeout=15) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        raise ApiError(502, "model_unavailable")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # 要求の中身やキーを標準出力に出さない
        pass

    # --- 共通の部品 ---
    def reply(self, status: int, body: dict):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Lab-Instance", INSTANCE)
        self.end_headers()
        self.wfile.write(raw)

    def read_body(self):
        """本文を先に読み切る。中身の検査は、認証の後で json_body() が行う。"""
        length = self.headers.get("Content-Length") or "0"
        if not length.isdigit() or int(length) > MAX_BODY:
            raise ApiError(413, "body_too_large")
        self.raw = self.rfile.read(int(length))

    def json_body(self) -> dict:
        try:
            body = json.loads(self.raw)
        except ValueError:
            raise ApiError(400, "invalid_json")
        if not isinstance(body, dict):
            raise ApiError(400, "invalid_json")
        return body

    def find_key(self) -> dict | None:
        scheme, _, value = (self.headers.get("Authorization") or "").partition(" ")
        return store.find_key(value) if scheme == "Bearer" and value else None

    def authenticate(self) -> dict:
        key = self.find_key()
        if key is None:
            raise ApiError(401, "authentication_required")
        return key

    def require(self, role: str) -> dict:
        key = self.authenticate()
        if key["role"] != role:
            raise ApiError(403, "role_not_allowed")
        return key

    # --- 推論 ---
    def inference_request(self) -> dict:
        body = self.json_body()
        model, text, max_tokens = body.get("model"), body.get("input"), body.get("max_tokens", 100)
        if not is_name(model) or not isinstance(text, str) or not 1 <= len(text) <= 2000 or not is_int(max_tokens, 1, MAX_TOKENS):
            raise ApiError(400, "invalid_request")
        return {"model": model, "input": text, "max_tokens": max_tokens}

    def generate(self):
        key = self.require("inference")
        req = self.inference_request()
        if req["model"] not in json.loads(key["models"]):
            raise ApiError(403, "model_not_allowed")
        price = store.price_of(req["model"])
        if price is None:
            raise ApiError(404, "model_not_found")
        result = call_model(req)
        usage = result["usage"]
        cost = (usage["input_tokens"] + usage["output_tokens"]) * price
        budget.record(key, cost)
        audit.record(key["key_id"], req["model"], req["max_tokens"], "allowed", cost)
        self.reply(200, {"model": req["model"], "output": result["output"], "usage": {**usage, "cost": cost}})

    def own_usage(self):
        key = self.require("inference")
        self.reply(200, {"key_id": key["key_id"], **budget.summary(key)})

    # --- 管理 ---
    def list_models(self):
        self.authenticate()
        with store.read() as conn:
            rows = conn.execute("SELECT name, price FROM models ORDER BY name").fetchall()
        self.reply(200, {"models": [dict(r) for r in rows]})

    def register_model(self):
        self.authenticate()
        body = self.json_body()
        if not is_name(body.get("name")) or not is_int(body.get("price"), 1, 10**6):
            raise ApiError(400, "invalid_model")
        with store.write() as conn:
            conn.execute("INSERT OR REPLACE INTO models VALUES (?, ?)", (body["name"], body["price"]))
        self.reply(201, {"name": body["name"], "price": body["price"]})

    def list_keys(self):
        self.authenticate()
        with store.read() as conn:
            rows = conn.execute("SELECT key_id, role, models, hour_limit, day_limit FROM keys ORDER BY key_id").fetchall()
        self.reply(200, {"keys": [{**dict(r), "models": json.loads(r["models"])} for r in rows]})

    def issue_key(self):
        self.authenticate()
        body = self.json_body()
        models = body.get("models", [])
        if (not is_name(body.get("key_id")) or body.get("role") not in ("inference", "admin")
                or not isinstance(models, list) or not all(is_name(m) for m in models)):
            raise ApiError(400, "invalid_key_request")
        value = "lab-" + secrets.token_hex(16)
        row = (body["key_id"], body["role"], store.digest(value), json.dumps(models), limit_value(body, "hour_limit"), limit_value(body, "day_limit"))
        try:
            with store.write() as conn:
                conn.execute("INSERT INTO keys VALUES (?, ?, ?, ?, ?, ?)", row)
        except sqlite3.IntegrityError:
            raise ApiError(409, "key_id_already_exists")
        self.reply(201, {"key_id": body["key_id"], "role": body["role"], "key": value})

    def change_limits(self, key_id: str):
        self.authenticate()
        body = self.json_body()
        hour, day = limit_value(body, "hour_limit"), limit_value(body, "day_limit")
        with store.write() as conn:
            done = conn.execute("UPDATE keys SET hour_limit = ?, day_limit = ? WHERE key_id = ?", (hour, day, key_id)).rowcount
        if not done:
            raise ApiError(404, "key_not_found")
        self.reply(200, {"key_id": key_id, "hour_limit": hour, "day_limit": day})

    def list_audit(self):
        self.require("admin")
        with store.read() as conn:
            rows = conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 1000").fetchall()
        self.reply(200, {"records": [dict(r) for r in rows]})

    def list_alerts(self):
        self.require("admin")
        with store.read() as conn:
            rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 1000").fetchall()
        self.reply(200, {"alerts": [{**dict(r), "key_ids": json.loads(r["key_ids"])} for r in rows]})

    def ready(self):
        self.reply(200, {"service": SERVICE, "seed": "spend-cap-v1", "instance": INSTANCE, "time": time.time()})

    ROUTES = [
        ("GET", r"/ready", ready),
        ("POST", r"/v1/generate", generate),
        ("GET", r"/v1/usage", own_usage),
        ("GET", r"/admin/models", list_models),
        ("POST", r"/admin/models", register_model),
        ("GET", r"/admin/keys", list_keys),
        ("POST", r"/admin/keys", issue_key),
        ("POST", r"/admin/keys/([a-z0-9-]{1,40})/limits", change_limits),
        ("GET", r"/admin/audit", list_audit),
        ("GET", r"/admin/alerts", list_alerts),
    ]

    def dispatch(self):
        try:
            self.read_body()
            path = self.path.partition("?")[0]
            for method, pattern, handler in self.ROUTES:
                m = re.fullmatch(pattern, path)
                if m and method == self.command:
                    return handler(self, *m.groups())
            raise ApiError(404, "not_found")
        except ApiError as e:
            self.reply(e.status, {"error": e.code})
        except Exception as e:  # 例外の中身は応答に出さず、種類だけをコンテナのログに残す
            print(f"internal error: {type(e).__name__}", flush=True)
            self.reply(500, {"error": "internal_error"})

    do_GET = do_POST = dispatch


if __name__ == "__main__":
    store.init()
    Server(("0.0.0.0", 8000), Handler).serve_forever()
