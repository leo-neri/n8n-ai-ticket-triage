"""Stand-in for the Anthropic API and a Slack webhook, for offline tests only.

It answers /v1/messages with a keyword-based classification in the same shape
the real API returns, so the workflow can be tested end to end without an API
key. It says nothing about how well Claude classifies; the eval does that.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SLACK = []
REQUESTS = []

RULES = [
    ("charged twice", ("billing", "P1")),
    ("refund", ("billing", "P2")),
    ("invoice", ("billing", "P3")),
    ("down", ("bug", "P1")),
    ("error", ("bug", "P2")),
    ("password", ("account_access", "P2")),
    ("seats", ("sales_lead", "P1")),
    ("would be great", ("feature_request", "P3")),
]


def classify(text):
    low = text.lower()
    for key, value in RULES:
        if key in low:
            return value
    return ("other", "P3")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/slack":
            return self._send(200, SLACK)
        if self.path == "/requests":
            return self._send(200, REQUESTS)
        self._send(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if self.path == "/slack":
            SLACK.append(body)
            return self._send(200, {"ok": True})
        if self.path != "/v1/messages":
            return self._send(404, {})

        REQUESTS.append({
            "headers": {k.lower(): v for k, v in self.headers.items() if k.lower() != "x-api-key"},
            "has_api_key": bool(self.headers.get("x-api-key")),
            "body": body,
        })
        text = body["messages"][0]["content"]
        if "FORCE_HTTP_500" in text:
            return self._send(500, {"type": "error", "error": {"type": "api_error", "message": "boom"}})
        if "FORCE_REFUSAL" in text:
            return self._send(200, {"type": "message", "model": body["model"], "role": "assistant",
                                    "content": [], "stop_reason": "refusal"})
        category, priority = classify(text)
        result = {"category": category, "priority": priority, "language": "en",
                  "summary": "Mock summary.", "suggested_reply": "Thanks, we are on it.",
                  "needs_human": priority != "P3", "reason": "Mock rule."}
        self._send(200, {
            "type": "message", "model": body["model"], "role": "assistant",
            "content": [{"type": "thinking", "thinking": "", "signature": "x"},
                        {"type": "text", "text": json.dumps(result)}],
            "stop_reason": "end_turn",
        })

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
