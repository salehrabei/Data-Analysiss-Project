"""Hit every API endpoint and print status + a snippet of the response."""

import json
import sys

import requests

BASE = "http://0.0.0.0:8000"
PREFIX = f"{BASE}/e5999e406a717c6e/90d74936a600ef87"

PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"


def snippet(data, max_len=200):
    """Return a truncated JSON string for display."""
    text = json.dumps(data, default=str, ensure_ascii=False)
    return text if len(text) <= max_len else text[:max_len] + "..."


def test(name: str, url: str, expect_status: int = 200):
    """GET a URL, print result, return True on expected status."""
    try:
        r = requests.get(url, timeout=15)
    except requests.ConnectionError:
        print(f"  [{FAIL}] {name}")
        print(f"         Could not connect to {url}")
        return False

    ok = r.status_code == expect_status
    tag = PASS if ok else FAIL
    print(f"  [{tag}] {name}")
    print(
        f"         {r.status_code}  {snippet(r.json()) if r.headers.get('content-type', '').startswith('application/json') else r.text[:200]}"
    )
    return ok


def main():
    results = []
    print()
    print("=" * 60)
    print("  OO Platform — Endpoint Tests")
    print("=" * 60)

    # ── Health ────────────────────────────────────────────────
    print("\n── Health ──")
    results.append(test("Health check", f"{BASE}/ded729c0bb44125b"))

    # ── List / Latest ────────────────────────────────────────
    print("\n── Listing ──")
    results.append(test("List news (defaults)", f"{PREFIX}/191d3da56f3de717"))
    results.append(
        test(
            "List news (page 2, size 5)",
            f"{PREFIX}/191d3da56f3de717?page=2&page_size=5",
        )
    )
    results.append(test("Get latest 5", f"{PREFIX}/d87d8b3da62dd261?n=5"))

    # ── Time-filtered ────────────────────────────────────────
    print("\n── Time-filtered ──")
    results.append(test("Last 24 hours", f"{PREFIX}/052e56739dd37d11/24"))
    results.append(test("Last 168 hours (max)", f"{PREFIX}/052e56739dd37d11/168"))
    results.append(
        test("Last 0 hours (bad)", f"{PREFIX}/052e56739dd37d11/0", expect_status=400)
    )
    results.append(
        test("Since 2026-03-01", f"{PREFIX}/1b56362a084435fe?since=2026-03-01T00:00:00")
    )

    # ── Text search ──────────────────────────────────────────
    print("\n── Text search ──")
    results.append(test("Text search (7 days)", f"{PREFIX}/238fab0d3d20026e?q=news"))
    results.append(
        test("Text search (30 days)", f"{PREFIX}/238fab0d3d20026e?q=news&days=30")
    )
    results.append(
        test(
            "Text search since date",
            f"{PREFIX}/8956f8a9f1634184?q=news&since=2026-03-01T00:00:00",
        )
    )
    results.append(test("Text search last 48h", f"{PREFIX}/d7d8646604cb46aa/48?q=news"))
    results.append(
        test(
            "Text search 0h (bad)",
            f"{PREFIX}/d7d8646604cb46aa/0?q=news",
            expect_status=400,
        )
    )

    # ── Semantic search ──────────────────────────────────────
    print("\n── Semantic search ──")
    results.append(
        test("Semantic search", f"{PREFIX}/33366a1fd0ce2568?q=economic+crisis&n=5")
    )
    results.append(
        test(
            "Semantic search since date",
            f"{PREFIX}/8046f86f8b2fbf4e?q=conflict&since=2026-03-01T00:00:00&n=5",
        )
    )
    results.append(
        test(
            "Semantic search last 48h",
            f"{PREFIX}/cb9f3aae615340af/48?q=breaking+news&n_results=5",
        )
    )
    results.append(
        test(
            "Semantic search 0h (bad)",
            f"{PREFIX}/cb9f3aae615340af/0?q=test",
            expect_status=400,
        )
    )

    # ── Single item ──────────────────────────────────────────
    print("\n── Single item ──")
    results.append(
        test(
            "Get by ID (missing)",
            f"{PREFIX}/b1fb9b9e7d12ebf7/NonExistent-99999",
            expect_status=404,
        )
    )

    # Try to grab a real ID from the latest results
    try:
        r = requests.get(f"{PREFIX}/d87d8b3da62dd261?n=1", timeout=10)
        items = r.json()
        if items and isinstance(items, list) and "id" in items[0]:
            real_id = items[0]["id"]
            results.append(
                test(f"Get by ID ({real_id})", f"{PREFIX}/b1fb9b9e7d12ebf7/{real_id}")
            )
    except Exception:
        pass

    # ── Summary ──────────────────────────────────────────────
    passed = sum(results)
    total = len(results)
    print()
    print("=" * 60)
    print(f"  Results: {passed}/{total} passed")
    print("=" * 60)
    print()

    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
