# Twiggy Genie

Stage 1: commerce API, auth, guardrails, order simulator. MCP server, Genie and evals follow.

## Run
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements-dev.txt
    cp .env.example .env          # set MONGO_URI
    python -m scripts.seed
    uvicorn app.main:app --reload # docs at http://localhost:8000/docs

## Test token
    curl -X POST localhost:8000/api/eval/token -H 'content-type: application/json' \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

## Tests
Needs a local MongoDB (`docker run -d -p 27017:27017 mongo:8`).
The tests drop and re-create the `twiggy_test` database.

    pytest -q

## MCP server
Streamable HTTP at `/mcp`, with `Authorization: Bearer <token>` (get one as above).

- MCP Inspector: `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the URL and header.
- Cursor (`~/.cursor/mcp.json`):
  `{"mcpServers":{"twiggy":{"url":"https://HOST/mcp","headers":{"Authorization":"Bearer TOKEN"}}}}`
- Claude Desktop (`claude_desktop_config.json`, needs Node):
  `{"mcpServers":{"twiggy":{"command":"npx","args":["-y","mcp-remote","https://HOST/mcp","--header","Authorization:${AUTH}"],"env":{"AUTH":"Bearer TOKEN"}}}}`

## Deploy (Render)
Push to GitHub, then in Render choose New > Blueprint and select the repo. Set `MONGO_URI`.
In Atlas, allow network access from `0.0.0.0/0` (Render free has no fixed IP).
The database is seeded on first start. Opening hours are not enforced there
(`ENFORCE_OPEN_HOURS=false`); `is_open: false` restaurants are still refused.
