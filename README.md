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
