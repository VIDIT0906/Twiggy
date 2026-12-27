# Twiggy Genie

Food ordering for any MCP client, plus Genie, a web agent on the same tools. See ARCHITECTURE.md.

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

## Genie
Set `LLM_API_KEY` (a Gemini key; any OpenAI-compatible endpoint works through `LLM_BASE_URL`
and `LLM_MODEL`), then open `/`.

## Evals
    python evals/run.py --base-url https://HOST
Writes `evals/results.md`.

## Eval results (26 intents)
| Metric | Result |
|---|---|
| Task success | 22/26 |
| Constraint violations | 0 |
| Errored runs | 1 |
| Average tool calls | 3.7 |
| Latency to first reply | median 20.1 s, max 32.6 s |
| Cost at list price | $0.0658 total, $0.00263 per intent |

Failure notes are in ARCHITECTURE.md.

## Streamlit UI
    pip install -r ui/requirements.txt
    API_URL=http://localhost:8000 streamlit run ui/streamlit_app.py
On Streamlit Community Cloud: main file `ui/streamlit_app.py`, secret `API_URL = "https://HOST"`.
