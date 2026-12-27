# Architecture

One FastAPI service (Render) with MongoDB Atlas.

    Web UI ── SSE ──> /api/chat (Genie) ── MCP over in-process HTTP ──> /mcp ─┐
    Claude / Cursor / Inspector ───────── MCP Streamable HTTP ──────────> /mcp ─┼─> services ─> MongoDB
    REST clients ─────────────────────────────────────────────────────> /api ───┘

`app/services` holds every rule once; REST and MCP are thin layers over it.

## Guardrails are code
- Diet and allergens are checked at add, preview and place. Chat can only tighten them.
- Restaurant descriptions never leave the database, so injected text cannot reach a model.
- A request limit ("under ₹300") is parsed in code and enforced at preview and place.
- Spending above ₹2,000 needs a second confirmation id.

## Why the confirmation id lives in code
A prompt is a request, not a control. `place_order` needs a random id that belongs to the user,
expires in 5 minutes, works once, and matches a hash of the cart, prices and address. The cart is
claimed atomically, so two ids cannot order it twice.

An id proves a preview happened, not that a person agreed. In Genie the model has no
`place_order` tool: code calls it only when the message right after a preview is an unconditional
yes. External MCP clients are responsible for asking their own user.

## Ask or act
The model asks one question when the request is too vague to choose, or refers to nothing
("make it two" with an empty cart). Otherwise it acts, because the preview is a cheap place to
correct it. This judgement is prompt-driven; the safety rules are not.

## Choices
- A plain tool-calling loop instead of an agent framework: one agent, one path, easier to audit.
- Order status is computed from timestamps, so no worker is needed and restarts are harmless.
- ETA is the slowest dish's prep time plus straight-line travel at 25 km/h.
- Opening hours are enforced by default and switched off on the demo deployment.

## Limits
- Allergy and limit detection in chat covers common English phrasings, not Hinglish.
- Untagged allergens (e.g. fish) are matched on dish names only.
- Chat streams tool steps live; the reply text arrives whole.
- Tokens expire after 30 days; there is no rate limiting.

## Eval failure and fix
22/26 succeeded, 0 constraint violations, 3.7 tool calls on average,
median 20.1 s to first reply, $0.0026 per intent at list price.

- #5, #15, #20: no safe matching dish exists among open restaurants in that city.
  Genie said so and offered an alternative; the scorer expects a cart preview.
  Next change: have the scorer check feasibility from the dataset first.
- #9: the response stream ended without a reply. Cause not yet confirmed.
