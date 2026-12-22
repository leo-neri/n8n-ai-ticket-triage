#!/bin/sh
# Imports the credentials and the workflow on every start, then runs n8n.
# Credentials are built from environment variables and never written to the repo.
set -e

CREDS=/tmp/credentials.json
node /bootstrap/credentials.js > "$CREDS"
n8n import:credentials --input="$CREDS"
rm -f "$CREDS"

n8n import:workflow --input=/bootstrap/workflows/ticket-triage.json
n8n publish:workflow --id=TicketTriage0001

exec n8n start
