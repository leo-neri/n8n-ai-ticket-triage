// Prints the n8n credentials as JSON, filled from environment variables.
const env = process.env;
const creds = [
  {
    id: "AnthropicKey0001",
    name: "Anthropic API key",
    type: "httpHeaderAuth",
    data: { name: "x-api-key", value: env.ANTHROPIC_API_KEY || "" },
  },
  {
    id: "TicketsPgDb00001",
    name: "Tickets database",
    type: "postgres",
    data: {
      host: env.TICKETS_DB_HOST || "postgres",
      port: Number(env.TICKETS_DB_PORT || 5432),
      database: env.POSTGRES_DB,
      user: env.POSTGRES_USER,
      password: env.POSTGRES_PASSWORD,
      ssl: "disable",
    },
  },
];
process.stdout.write(JSON.stringify(creds));
