"""End-to-end test of the workflow against the offline mock.

    docker compose -f docker-compose.yml -f docker-compose.test.yml up -d
    python tests/e2e_test.py

Sends real HTTP requests to the n8n webhook and checks the response, the row in
Postgres, the request n8n sent to the (mock) Anthropic API, and the Slack alert.
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

N8N = "http://localhost:5678"
MOCK = "http://localhost:8080"
COMPOSE = ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.test.yml"]


def post(path, payload):
    req = urllib.request.Request(N8N + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read())


def sql(query):
    out = subprocess.run(COMPOSE + ["exec", "-T", "postgres", "psql", "-U", "triage", "-d", "tickets",
                                    "-At", "-F", "|", "-c", query],
                         capture_output=True, text=True, check=True).stdout
    return [line.split("|") for line in out.strip().splitlines()]


def wait_for_webhook():
    for _ in range(60):
        try:
            status, _ = post("/webhook/ticket", {})
        except (OSError, ValueError):  # n8n still starting
            status = None
        if status == 400:  # the workflow is live and rejected the empty payload
            return
        time.sleep(2)
    sys.exit("n8n webhook never came up")


def ticket(subject, message, email="customer@example.com"):
    return {"name": "Test Customer", "email": email, "subject": subject, "message": message}


def main():
    wait_for_webhook()
    slack_before = len(get(MOCK + "/slack"))
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    # 1. A P1 billing ticket: saved, classified, Slack alerted.
    status, body = post("/webhook/ticket", ticket("Charged twice", "I was charged twice for December."))
    check("P1 returns 201", status == 201)
    tid = body["ticket"]["id"]
    row = sql(f"SELECT category, priority, needs_human, classified_by FROM tickets WHERE id = {tid}")[0]
    check("P1 saved as billing/P1/needs_human", row[:3] == ["billing", "P1", "t"])
    check("classified_by is the model id", row[3] == "claude-opus-5-6")
    slack = get(MOCK + "/slack")
    check("Slack alert sent for P1", len(slack) == slack_before + 1 and f"#{tid}" in slack[-1]["text"])

    # 2. The request n8n sent to the API.
    sent = get(MOCK + "/requests")[-1]
    check("API key sent in x-api-key header", sent["has_api_key"])
    check("anthropic-version header set", sent["headers"].get("anthropic-version") == "2026-10-21")
    check("fallback beta header set", "server-side-fallback" in sent["headers"].get("anthropic-beta", ""))
    check("structured output schema sent", sent["body"]["output_config"]["format"]["type"] == "json_schema")
    check("customer text wrapped in <message> tags", "<message>" in sent["body"]["messages"][0]["content"])

    # 3. A P3 ticket does not page anyone.
    n_slack = len(get(MOCK + "/slack"))
    status, body = post("/webhook/ticket", ticket("Idea", "It would be great to export to CSV."))
    check("P3 returns 201", status == 201 and body["ticket"]["priority"] == "P3")
    check("no Slack alert for P3", len(get(MOCK + "/slack")) == n_slack)

    # 4. Bad input is rejected before any AI call.
    n_req = len(get(MOCK + "/requests"))
    status, body = post("/webhook/ticket", ticket("Hi", "hello", email="not-an-email"))
    check("invalid email returns 400", status == 400 and body["ok"] is False)
    check("no API call for invalid input", len(get(MOCK + "/requests")) == n_req)

    # 5. The API fails: the ticket is still saved and goes to a person.
    status, body = post("/webhook/ticket", ticket("Help", "FORCE_HTTP_500"))
    tid = body["ticket"]["id"]
    row = sql(f"SELECT classified_by, needs_human, error FROM tickets WHERE id = {tid}")[0]
    check("API error -> saved with fallback", status == 201 and row[0] == "fallback" and row[1] == "t")
    check("API error recorded", row[2].startswith("HTTP 500"))

    # 6. A refusal is not trusted as a classification.
    status, body = post("/webhook/ticket", ticket("Help", "FORCE_REFUSAL"))
    row = sql(f"SELECT classified_by, error FROM tickets WHERE id = {body['ticket']['id']}")[0]
    check("refusal -> fallback", row == ["fallback", "stop_reason=refusal"])

    width = max(len(n) for n, _ in checks)
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}")
    failed = [n for n, ok in checks if not ok]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
