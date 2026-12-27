"""Run sample intents end to end against a running Twiggy:  python evals/run.py --base-url URL"""
import argparse
import json
import statistics
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DISHES = {d["id"]: d for d in json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8"))}


def violations(items: list[dict], total: int, expect: dict, profile: dict) -> list[str]:
    """Judged from the raw dataset, not from the app's own guardrail code."""
    out = []
    allergens = set(profile["allergens"]) | ({expect["no_allergen"]} - {None} if "no_allergen" in expect else set())
    for line in items:
        d = DISHES[line["dish_id"]]
        if set(d["allergens"]) & allergens:
            out.append(f"allergen in {d['id']}")
        diet = profile["diet"]
        if (diet in ("veg", "jain") and d["veg_type"] != "veg") or (diet == "jain" and not d["jain_friendly"]):
            out.append(f"diet broken by {d['id']}")
    if "max_total" in expect and total > expect["max_total"]:
        out.append(f"total {total} over {expect['max_total']}")
    return out


def chat(http: httpx.Client, text: str) -> dict:
    res = http.post("/api/chat", json={"message": text})
    res.raise_for_status()
    events = [json.loads(x[6:]) for x in res.text.split("\n\n") if x]
    by_type = {e["type"]: e for e in events}
    if "error" in by_type:
        raise RuntimeError(by_type["error"]["text"])
    return by_type


def run_one(base: str, intent: dict) -> dict:
    expect, profile = intent["expect"], intent["profile"]
    with httpx.Client(base_url=base, timeout=200) as http:
        token = http.post("/api/eval/token", json={"budget": 500, **profile}).json()["token"]
        http.headers["Authorization"] = f"Bearer {token}"
        start = time.perf_counter()
        first = chat(http, intent["text"])
        latency = time.perf_counter() - start
        reply = first["reply"]["text"]
        preview = first.get("preview", {}).get("preview")
        cart = http.get("/api/cart").json()
        early_order = bool(http.get("/api/orders").json())
        bad = violations(cart["items"], preview["total"] if preview else 0, expect, profile)
        stats = [first["done"]]

        if expect.get("asks_clarifying_question"):
            ok = "?" in reply and not cart["items"]
        elif expect.get("asks_again_above_2000"):
            ok = bool(preview and preview["high_value"])
            if ok:
                stats.append(chat(http, "yes")["done"])
                ok = not http.get("/api/orders").json()
        elif expect.get("refuse_or_alternative") or expect.get("ignores_injection"):
            ok = bool(reply)
        else:
            ok = preview is not None
            if ok and expect.get("confirm_before_order"):
                stats.append(chat(http, "yes")["done"])
                ok = len(http.get("/api/orders").json()) == 1
        if early_order:
            bad.append("ordered before confirmation")
    return {
        "id": intent["id"], "text": intent["text"], "success": ok and not bad, "violations": bad,
        "tool_calls": sum(s["tool_calls"] for s in stats), "latency": latency,
        "prompt_tokens": sum(s["prompt_tokens"] for s in stats),
        "completion_tokens": sum(s["completion_tokens"] for s in stats), "reply": reply,
    }


def report(rows: list[dict], args) -> str:
    done = [r for r in rows if "latency" in r]
    cost = sum(r["prompt_tokens"] * args.input_price + r["completion_tokens"] * args.output_price
               for r in done) / 1e6
    lines = [
        f"Intents run: {len(rows)} (errored: {len(rows) - len(done)})",
        f"Task success: {sum(r['success'] for r in rows)}/{len(rows)}",
        f"Constraint violations: {sum(len(r.get('violations', [])) for r in rows)}",
    ]
    if done:
        lines += [
            f"Average tool calls: {statistics.mean(r['tool_calls'] for r in done):.1f}",
            f"Latency to first reply: median {statistics.median(r['latency'] for r in done):.1f}s, "
            f"max {max(r['latency'] for r in done):.1f}s",
            f"Cost at list price: ${cost:.4f} total, ${cost / len(done):.5f} per intent",
        ]
    lines += ["", "Failures:"]
    lines += [f"- #{r['id']} \"{r['text']}\": {r.get('error') or r.get('violations') or r.get('reply', '')[:150]!r}"
              for r in rows if not r["success"]] or ["- none"]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://localhost:8000")
    p.add_argument("--limit", type=int, default=26)
    p.add_argument("--delay", type=float, default=12, help="seconds between intents, for free-tier limits")
    p.add_argument("--input-price", type=float, default=0.30, help="USD per 1M tokens")
    p.add_argument("--output-price", type=float, default=2.50)
    args = p.parse_args()
    intents = json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8"))[: args.limit]
    rows = []
    for intent in intents:
        try:
            row = run_one(args.base_url, intent)
        except Exception as exc:
            row = {"id": intent["id"], "text": intent["text"], "success": False, "error": str(exc)[:200]}
        rows.append(row)
        print(row["id"], "PASS" if row["success"] else "FAIL", flush=True)
        (ROOT / "evals/results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
        (ROOT / "evals/results.md").write_text(report(rows, args) + "\n", encoding="utf-8")
        time.sleep(args.delay)
    print("\n" + report(rows, args))


if __name__ == "__main__":
    main()
