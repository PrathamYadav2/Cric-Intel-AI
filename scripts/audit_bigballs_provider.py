"""Read-only compatibility probe for Big Balls Sports Data Cricket API (Free tier).

Usage:
    python scripts/audit_bigballs_provider.py

Security & safety guarantees:
- Reads `BBS_API_KEY` from environment or local gitignored `.env`.
- Refuses to execute network probes when `BBS_API_KEY` is missing/blank.
- Never prints or logs API keys or Authorization/x-api-key headers.
- Enforces a strict request budget (`MAX_REQUESTS = 8`) and halts immediately on 429/401/403.
- Does not write to production SQLite (`data/app.db`) or Parquet datasets.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Optional

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config.env import get_bbs_api_key  # noqa: E402

BASE_URL = "https://api.bigballsdata.com"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
MAX_REQUESTS = 8

RATE_LIMIT_HEADERS = (
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "x-ratelimit-limit-minute",
    "x-ratelimit-limit-day",
    "x-ratelimit-4xx-cooldown",
    "retry-after",
)


def _sanitize_text(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


def _extract_quota_headers(headers: httpx.Headers) -> dict[str, str]:
    found: dict[str, str] = {}
    for key in RATE_LIMIT_HEADERS:
        val = headers.get(key)
        if val is not None:
            found[key] = val
    return found


def _summarize_structure(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"type": type(payload).__name__}
    data = payload.get("data")
    meta = payload.get("meta")
    summary: dict[str, Any] = {
        "top_keys": sorted(payload.keys()),
        "meta_keys": sorted(meta.keys()) if isinstance(meta, dict) else None,
    }
    if isinstance(data, list):
        summary["data_type"] = "list"
        summary["data_count"] = len(data)
        if data and isinstance(data[0], dict):
            summary["first_item_keys"] = sorted(data[0].keys())
    elif isinstance(data, dict):
        summary["data_type"] = "object"
        summary["data_keys"] = sorted(data.keys())
    else:
        summary["data_type"] = type(data).__name__
    return summary


class ProbeRunner:
    """Bounded read-only HTTP probe enforcing quota and header sanitization."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self.requests_made = 0
        self.aborted_reason: Optional[str] = None
        self.client = httpx.Client(
            base_url=BASE_URL,
            timeout=TIMEOUT,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
            },
        )

    def close(self) -> None:
        self.client.close()

    def get_json(self, path: str, params: Optional[dict[str, Any]] = None) -> Optional[dict[str, Any]]:
        if self.aborted_reason is not None:
            return None
        if self.requests_made >= MAX_REQUESTS:
            self.aborted_reason = f"Reached strict probe budget ({MAX_REQUESTS} requests)."
            print(f"[STOP] {self.aborted_reason}")
            return None

        self.requests_made += 1
        try:
            resp = self.client.get(path, params=params)
        except httpx.HTTPError as exc:
            msg = _sanitize_text(f"{type(exc).__name__}: {exc}", self._api_key)
            print(f"[REQ {self.requests_made}] GET {path} params={params} -> TRANSPORT_ERROR: {msg}")
            return None

        quota_hdrs = _extract_quota_headers(resp.headers)
        print(
            f"[REQ {self.requests_made}] GET {path} params={params} -> HTTP {resp.status_code} "
            f"| quota_headers={json.dumps(quota_hdrs)}"
        )

        if resp.status_code in (401, 403, 429):
            try:
                err_body = resp.json()
            except ValueError:
                err_body = {"raw": resp.text[:300]}
            safe_err = _sanitize_text(json.dumps(err_body), self._api_key)
            print(f"  [HALT] Auth/Quota/Access stop: {safe_err}")
            self.aborted_reason = f"Stopped on HTTP {resp.status_code} to protect key & quota."
            return None

        if resp.status_code >= 400:
            try:
                err_body = resp.json()
            except ValueError:
                err_body = {"raw": resp.text[:300]}
            print(f"  [ERROR] {_sanitize_text(json.dumps(err_body), self._api_key)}")
            return None

        try:
            payload = resp.json()
        except ValueError:
            print("  [ERROR] Response was not valid JSON.")
            return None

        print(f"  [SHAPE] {json.dumps(_summarize_structure(payload))}")
        return payload


def main() -> int:
    api_key = get_bbs_api_key()
    if not api_key:
        print(
            "REFUSED: BBS_API_KEY is missing or empty. Set BBS_API_KEY in local .env or "
            "the process environment before running this probe.",
            file=sys.stderr,
        )
        return 2

    runner = ProbeRunner(api_key)
    try:
        series = runner.get_json("/v1/cricket/series", params={"limit": 100})
        if series and isinstance(series.get("data"), list):
            names = [row.get("name") for row in series["data"][:15] if isinstance(row, dict)]
            print(f"  [SERIES TOP 15] {names}")

        matches = runner.get_json("/v1/cricket/matches", params={"limit": 25})
        sample_id: Optional[str] = None
        if matches and isinstance(matches.get("data"), list):
            statuses: dict[str, int] = {}
            leagues: set[str] = set()
            for item in matches["data"]:
                if not isinstance(item, dict):
                    continue
                st = str(item.get("status") or "unknown")
                statuses[st] = statuses.get(st, 0) + 1
                if item.get("league"):
                    leagues.add(str(item["league"]))
                if sample_id is None and item.get("id"):
                    sample_id = str(item["id"])
            print(f"  [MATCHES SAMPLE] statuses={statuses} leagues={sorted(leagues)[:10]}")

        games = runner.get_json("/v1/games", params={"sport": "cricket"})
        live_id: Optional[str] = None
        if games and isinstance(games.get("data"), list):
            g_statuses: dict[str, int] = {}
            for g in games["data"]:
                if not isinstance(g, dict):
                    continue
                st = str(g.get("status") or "unknown")
                g_statuses[st] = g_statuses.get(st, 0) + 1
                if live_id is None and st in ("live", "in_progress") and g.get("id"):
                    live_id = str(g["id"])
            print(f"  [GAMES STRIP] count={len(games['data'])} statuses={g_statuses}")

        runner.get_json("/v1/matches", params={"sport": "cricket", "limit": 25})

        target_id = live_id or sample_id
        if target_id:
            sc = runner.get_json(f"/v1/cricket/matches/{target_id}/scorecard")
            runner.get_json(f"/v1/cricket/matches/{target_id}/state")
            if sc and isinstance(sc.get("data"), dict):
                print(f"  [SCORECARD META] keys={sorted(sc['data'].keys())}")
    finally:
        runner.close()

    print(f"Probe complete: requests_made={runner.requests_made}, aborted={runner.aborted_reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
