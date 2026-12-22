# AI Ticket Triage with n8n and Claude

An n8n workflow that reads every inbound support or sales message, classifies
it with Claude, stores it in Postgres, and pages Slack only when something is
urgent. It runs with one `docker compose up`, and the workflow ships as an
exported JSON that imports itself on start.

![The workflow in n8n](docs/workflow.png)

## What it does

1. **Webhook** receives a message (`name`, `email`, `subject`, `message`, `channel`).
2. **Validate input** normalizes the fields and rejects bad payloads with a 400,
   before any AI call is made.
3. **Classify with Claude** returns, as JSON that must match a schema:
   - `category`: billing, bug, account_access, sales_lead, feature_request, other
   - `priority`: P1 / P2 / P3, with a one-line reason
   - `language`, a one-sentence `summary`, and a `suggested_reply` in the customer's language
   - `needs_human`: false only for simple questions the reply fully answers
4. **Save ticket** writes everything to Postgres. A `triage_queue` view lists what
   a person must look at, most urgent first.
5. **Alert Slack** fires only for P1 tickets.
6. **Reply** returns the ticket id and classification to the caller.

### It never drops a message

If the API call fails, times out, refuses, or returns output that doesn't parse,
the ticket is still saved with `classified_by = 'fallback'`, the error, and
`needs_human = true`. Every P1 is forced to `needs_human = true`, whatever the
model said. The customer text is wrapped in `<message>` tags so it is read as
data, not as instructions.

### Model setup

The request is built in a Code node (`Build Claude request`), so the prompt and
the JSON schema are versioned with the workflow:

- `claude-opus-5-6`, adaptive thinking, `effort: low` (triage is short and frequent)
- structured outputs (`output_config.format` with a JSON schema)
- server-side fallbacks (`fallbacks: "default"`): a declined request is retried
  on a fallback model instead of failing
- the response is used only when `stop_reason` is `end_turn`

The API is called through n8n's HTTP Request node, with the key stored as an n8n
credential, not in the workflow.

## Run it

```bash
cp .env.example .env        # set POSTGRES_PASSWORD, N8N_ENCRYPTION_KEY, ANTHROPIC_API_KEY
docker compose up -d
```

Get the API key with `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
On start, `n8n/bootstrap.sh` builds the credentials from `.env`, imports the
workflow and publishes it. Then:

```bash
curl -X POST http://localhost:5678/webhook/ticket \
  -H 'Content-Type: application/json' \
  -d '{"name":"Ana","email":"ana@example.com","subject":"Charged twice","message":"My card was charged twice this month."}'
```

Open http://localhost:5678 to see the workflow and each execution. Set
`SLACK_WEBHOOK_URL` to receive P1 alerts.

## Tests

The end-to-end test runs the real workflow in n8n against a local mock of the
Anthropic API and Slack (`tests/mock/server.py`), so it needs no API key:

```bash
docker compose -f docker-compose.yml -f docker-compose.test.yml up -d
python tests/e2e_test.py
```

It checks 16 things, including: the ticket lands in Postgres with the right
fields, the API gets the right headers and the JSON schema, P1 pages Slack and
P3 doesn't, invalid input never reaches the API, and an HTTP 500 or a refusal
still saves the ticket for a person.

## Eval

`eval/tickets.jsonl` has 24 labelled tickets (English, Portuguese and Spanish),
including the hard cases: a legal threat about billing, a 502 error that still
delivers the invoice, a 60-seat lead blocked on a security review.

```bash
docker compose up -d          # with a real ANTHROPIC_API_KEY
python eval/run_eval.py
```

It sends each ticket through the live workflow and prints category accuracy,
priority accuracy, P1 recall (urgent tickets caught) and the category mix-ups,
and saves `eval/results.csv`. Change the prompt, run it again, compare.

## Files

```
docker-compose.yml           Postgres + n8n
docker-compose.test.yml      adds the offline mock for tests
db/init.sql                  tickets table and triage_queue view
n8n/workflows/ticket-triage.json   the exported workflow
n8n/bootstrap.sh             imports credentials and workflow on start
n8n/credentials.js           builds n8n credentials from environment variables
tests/                       end-to-end test and mock server
eval/                        labelled tickets and the eval script
```

Tested with n8n 2.50.17 (pinned in `docker-compose.yml`). All tickets are made up.

## License

MIT
