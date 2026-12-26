"""
模擬モデルサーバー（非公式の教材）。推論はせず、固定の応答と、架空の数え方のトークン数だけを返す。

- トークンの数え方は架空：入力は文字数、出力は max_tokens と固定の長さ（RESPONSE_TOKENS）の小さいほう。
- 実行した要求を ledger に残す。モデルを提供する側から見た〈実際に使われた量〉にあたる。
- demo-offline という名前のモデルは、障害の代わりにいつも 503 を返す。
"""
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROVIDER_KEY = os.environ["PROVIDER_KEY"]
DELAY = int(os.environ.get("MODEL_DELAY_MS") or 300) / 1000
RESPONSE_TOKENS = 120
OUTPUT = "これは模擬モデルの固定応答です（架空）。"
LEDGER: list[dict] = []
LOCK = threading.Lock()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status: int, body: dict):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/ready":
            return self.reply(200, {"service": "demo-model"})
        if self.path == "/ledger":  # 検査用。backend ネットワークの中からしか届かない
            with LOCK:
                return self.reply(200, {"entries": list(LEDGER)})
        self.reply(404, {"error": "not_found"})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path != "/generate":
            return self.reply(404, {"error": "not_found"})
        if not hmac.compare_digest((self.headers.get("X-Provider-Key") or "").encode(), PROVIDER_KEY.encode()):
            return self.reply(401, {"error": "provider_key_required"})
        req = json.loads(raw)
        time.sleep(DELAY)
        if req["model"] == "demo-offline":
            return self.reply(503, {"error": "model_offline"})
        usage = {"input_tokens": len(req["input"]), "output_tokens": min(req["max_tokens"], RESPONSE_TOKENS)}
        with LOCK:
            LEDGER.append({"model": req["model"], "note": req["input"][:40], **usage})
        self.reply(200, {"output": OUTPUT, "usage": usage})


if __name__ == "__main__":
    Server(("0.0.0.0", 9000), Handler).serve_forever()
