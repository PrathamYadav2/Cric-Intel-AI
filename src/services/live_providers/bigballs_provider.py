"""Big Balls Sports Data Free-tier adapter implementing `LiveCricketProvider`.

Official documented endpoints used (Free tier):
- `GET /v1/cricket/matches` (batch match discovery via `?date=START:END&limit=100`)
- `GET /v1/games?sport=cricket` (batch live/recent/today ribbon with venue & scores)
- `GET /v1/cricket/matches/{id}` (single-match detail fallback for scorecard context)
- `GET /v1/cricket/matches/{id}/scorecard` (innings batting & bowling scorecards)
- `GET /v1/cricket/matches/{id}/state` (5-minute live innings state when in progress)

Pro-only `/v1/cricket/matches/{id}/deliveries` is intentionally NOT used.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Any, Callable, Optional

import httpx

from src.config.env import get_bbs_api_key
from src.services.live_providers.base import (
    LiveProviderError,
    RawMatchStatus,
    RawProviderBattingRow,
    RawProviderBowlingRow,
    RawProviderCreaseState,
    RawProviderInningsCard,
    RawProviderInningsScore,
    RawProviderMatch,
    RawProviderScorecard,
    RawProviderTeam,
)

BIGBALLS_BASE_URL = "https://api.bigballsdata.com"
DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=5.0)

_FRANCHISE_T20_KEYWORDS: tuple[str, ...] = (
    "indian premier league",
    "women's premier league",
    "big bash league",
    "women's big bash league",
    "pakistan super league",
    "bangladesh premier league",
    "caribbean premier league",
    "women's caribbean premier league",
    "sa20",
    "international league t20",
    "major league cricket",
    "super smash",
    "vitality blast",
    "syed mushtaq ali",
    "lanka premier league",
)
_FIRST_CLASS_KEYWORDS: tuple[str, ...] = (
    "county championship",
    "ranji trophy",
    "sheffield shield",
    "plunket shield",
)
_LIST_A_KEYWORDS: tuple[str, ...] = (
    "one-day cup",
    "vijay hazare",
    "rachael heyhoe flint",
    "ford trophy",
)
_FEMALE_CUES: tuple[str, ...] = (
    "women",
    "women's",
    "wbbl",
    "wpl",
    "wcpl",
    "rachael heyhoe flint",
    "fairbreak",
)


def _safe_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def _sum_overs_text(overs_list: list[str], balls_per_over: int) -> str:
    total_balls = 0
    bpo = max(1, balls_per_over)
    for ov in overs_list:
        raw = str(ov or "").strip()
        if not raw:
            continue
        if "." in raw:
            whole_s, rem_s = raw.split(".", 1)
            try:
                total_balls += int(whole_s) * bpo + int(rem_s)
            except ValueError:
                continue
        else:
            try:
                total_balls += int(float(raw) * bpo)
            except ValueError:
                continue
    return f"{total_balls // bpo}.{total_balls % bpo}"


def _infer_format_and_type(league: str) -> tuple[str, Optional[str], int]:
    low = (league or "").strip().lower()
    if "hundred" in low:
        return ("Hundred", "club", 5)
    if low == "test cricket" or "test championship" in low:
        return ("Test", "international", 6)
    if low in ("odi cricket", "one day internationals") or "world cup" in low and "t20" not in low:
        return ("ODI", "international", 6)
    if low in ("t20i cricket", "t20 internationals") or "t20 world cup" in low:
        return ("T20I", "international", 6)
    if any(kw in low for kw in _FIRST_CLASS_KEYWORDS):
        return ("First-Class", "club", 6)
    if any(kw in low for kw in _LIST_A_KEYWORDS):
        return ("List-A", "club", 6)
    if any(kw in low for kw in _FRANCHISE_T20_KEYWORDS):
        return ("T20", "club", 6)
    if "tour of" in low or "tri-series" in low or "asia cup" in low:
        return ("International", "international", 6)
    return (league or "Unknown", None, 6)


def _infer_gender(league: str, team1_name: str, team2_name: str) -> Optional[str]:
    joined = f"{league} {team1_name} {team2_name}".lower()
    if any(cue in joined for cue in _FEMALE_CUES):
        return "female"
    low_league = (league or "").lower()
    if (
        "men's" in low_league
        or low_league in ("test cricket", "odi cricket", "t20i cricket", "indian premier league", "big bash league", "pakistan super league", "bangladesh premier league", "caribbean premier league", "sa20", "international league t20", "major league cricket", "ranji trophy", "sheffield shield", "plunket shield", "county championship", "syed mushtaq ali trophy", "vijay hazare trophy")
        or "men" in low_league.split()
    ):
        return "male"
    return None


def _map_status(raw_status: Optional[str]) -> tuple[RawMatchStatus, Optional[str]]:
    s = (raw_status or "").strip().lower()
    if s in ("live", "in_progress"):
        return ("live", None if s == "live" else "In Progress")
    if s in ("finished", "final", "completed"):
        return ("completed", None)
    if s in ("scheduled", "upcoming"):
        return ("scheduled", None)
    if s in ("cancelled", "canceled", "abandoned"):
        return ("abandoned", f"Provider status: {s}")
    if s in ("postponed", "suspended"):
        return ("scheduled", f"Provider status: {s}")
    return ("scheduled", f"Provider status: {s or 'unknown'}")


def _parse_retry_after(headers: httpx.Headers, now_dt: datetime, fallback: int = 120) -> int:
    ra = headers.get("retry-after")
    if ra:
        try:
            return max(1, int(float(ra.strip())))
        except ValueError:
            pass
    reset = headers.get("x-ratelimit-reset")
    if reset:
        try:
            delta = int(float(reset.strip()) - now_dt.timestamp())
            if 0 < delta <= 86400:
                return delta
        except ValueError:
            pass
    return fallback


class BigBallsProvider:
    """Read-only Big Balls Sports Data Free-tier adapter (`LiveCricketProvider`)."""

    provider_name: str = "bigballs"
    is_mock: bool = False

    def __init__(
        self,
        api_key: Optional[str] = None,
        client: Optional[httpx.Client] = None,
        max_live_state_enrich: int = 4,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> None:
        resolved_key = (api_key if api_key is not None else get_bbs_api_key()) or ""
        self._api_key = resolved_key.strip()
        self._owns_client = client is None
        self._client = client
        self.max_live_state_enrich = max(0, max_live_state_enrich)
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def _sanitize(self, text: str) -> str:
        if self._api_key and self._api_key in text:
            return text.replace(self._api_key, "[REDACTED]")
        return text

    def _get_client(self) -> httpx.Client:
        if not self._api_key:
            raise LiveProviderError(
                code="MISSING_API_KEY",
                message="BBS_API_KEY is not configured; cannot call Big Balls Sports Data API.",
                status_code=503,
                retry_after_seconds=60,
            )
        if self._client is None:
            self._client = httpx.Client(
                base_url=BIGBALLS_BASE_URL,
                timeout=DEFAULT_TIMEOUT,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Accept": "application/json",
                },
            )
        return self._client

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    def _request_json(self, path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        client = self._get_client()
        try:
            resp = client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise LiveProviderError(
                code="NETWORK_ERROR",
                message=self._sanitize(f"Big Balls request error on {path}: {type(exc).__name__}"),
                status_code=503,
                retry_after_seconds=60,
            ) from exc

        now_dt = self._now_fn()
        if resp.status_code == 429:
            is_cb = bool(resp.headers.get("x-ratelimit-4xx-cooldown"))
            retry_s = _parse_retry_after(resp.headers, now_dt, fallback=300 if is_cb else 60)
            raise LiveProviderError(
                code="CIRCUIT_BREAKER_4XX" if is_cb else "RATE_LIMITED",
                message=f"Big Balls API rate limited (HTTP 429; retry after {retry_s}s).",
                status_code=429,
                retry_after_seconds=retry_s,
            )

        if resp.status_code in (401, 403):
            raise LiveProviderError(
                code="AUTH_OR_PLAN_ERROR",
                message=f"Big Balls API rejected credentials or plan scope (HTTP {resp.status_code}).",
                status_code=resp.status_code,
                retry_after_seconds=300,
            )

        if resp.status_code >= 500:
            raise LiveProviderError(
                code="UPSTREAM_5XX",
                message=f"Big Balls API upstream error (HTTP {resp.status_code}).",
                status_code=resp.status_code,
                retry_after_seconds=120,
            )

        if resp.status_code >= 400:
            raise LiveProviderError(
                code=f"UPSTREAM_{resp.status_code}",
                message=f"Big Balls API returned HTTP {resp.status_code} on {path}.",
                status_code=resp.status_code,
                retry_after_seconds=60,
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise LiveProviderError(
                code="INVALID_JSON",
                message=f"Big Balls API returned non-JSON payload on {path}.",
                status_code=502,
                retry_after_seconds=60,
            ) from exc

        if not isinstance(payload, dict):
            raise LiveProviderError(
                code="INVALID_ENVELOPE",
                message=f"Big Balls API envelope on {path} was not a JSON object.",
                status_code=502,
                retry_after_seconds=60,
            )
        return payload

    def _fetch_matches_window(self, start_date: str, end_date: str, limit: int = 100) -> list[dict[str, Any]]:
        payload = self._request_json(
            "/v1/cricket/matches",
            params={"date": f"{start_date}:{end_date}", "limit": limit},
        )
        rows = payload.get("data")
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def _fetch_games_strip(self) -> list[dict[str, Any]]:
        payload = self._request_json("/v1/games", params={"sport": "cricket"})
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("games"), list):
            return [g for g in data["games"] if isinstance(g, dict)]
        if isinstance(data, list):
            return [g for g in data if isinstance(g, dict)]
        return []

    def _map_match_row(
        self,
        row: dict[str, Any],
        game_extra: Optional[dict[str, Any]] = None,
        state_data: Optional[dict[str, Any]] = None,
    ) -> Optional[RawProviderMatch]:
        match_id = str(row.get("id") or row.get("game_id") or "").strip()
        if not match_id:
            return None

        home_raw = row.get("home") or (game_extra or {}).get("home_team") or {}
        away_raw = row.get("away") or (game_extra or {}).get("away_team") or {}
        t1_name = str(home_raw.get("name") or "").strip() or "Home Side"
        t2_name = str(away_raw.get("name") or "").strip() or "Away Side"

        team1 = RawProviderTeam(
            external_team_id=str(home_raw["id"]) if home_raw.get("id") else None,
            name=t1_name,
            short_name=home_raw.get("short_name") or home_raw.get("abbreviation"),
        )
        team2 = RawProviderTeam(
            external_team_id=str(away_raw["id"]) if away_raw.get("id") else None,
            name=t2_name,
            short_name=away_raw.get("short_name") or away_raw.get("abbreviation"),
        )

        league = str(row.get("league") or "Cricket").strip() or "Cricket"
        raw_format, team_type, balls_per_over = _infer_format_and_type(league)
        raw_gender = _infer_gender(league, t1_name, t2_name)

        raw_status = (game_extra or {}).get("status") if game_extra and game_extra.get("status") == "live" else row.get("status")
        status, status_detail = _map_status(raw_status)

        kickoff = row.get("kickoff_utc") or (game_extra or {}).get("scheduled_at") or ""
        match_date = str(kickoff)[:10] if kickoff else self._now_fn().strftime("%Y-%m-%d")

        venue_name = row.get("venue") or (game_extra or {}).get("venue")
        if isinstance(venue_name, str):
            venue_name = venue_name.strip() or None
        else:
            venue_name = None

        innings_scores: list[RawProviderInningsScore] = []
        crease_state: Optional[RawProviderCreaseState] = None
        provider_updated = None

        if isinstance(state_data, dict):
            batting_team_obj = state_data.get("batting_team") or {}
            batting_name = str(batting_team_obj.get("name") or "").strip() or "Batting Side"
            inn_no = _safe_int(state_data.get("innings_number"), default=1) or 1
            runs_sc = _safe_int(state_data.get("runs_scored"), default=0)
            wkts = state_data.get("wickets_fallen")
            overs_val = state_data.get("overs_bowled")
            target = state_data.get("target")
            dls_target = state_data.get("dls_target")
            eff_target = dls_target if dls_target is not None else target

            # For limited-overs 2nd innings, preserve the completed 1st innings total of the non-batting team
            linescore = row.get("linescore")
            if (
                inn_no == 2
                and raw_format not in ("Test", "First-Class")
                and isinstance(linescore, dict)
            ):
                other_side = None
                for side_key, side_name in (("home", t1_name), ("away", t2_name)):
                    if side_name.lower() != batting_name.lower():
                        other_vals = linescore.get(side_key)
                        if isinstance(other_vals, list) and len(other_vals) == 1 and other_vals[0] is not None:
                            other_side = (side_name, _safe_int(other_vals[0]))
                if other_side is not None:
                    innings_scores.append(
                        RawProviderInningsScore(
                            innings_number=1,
                            batting_team_name=other_side[0],
                            runs=other_side[1],
                            wickets=None,
                            overs=None,
                        )
                    )

            innings_scores.append(
                RawProviderInningsScore(
                    innings_number=inn_no,
                    batting_team_name=batting_name,
                    runs=runs_sc,
                    wickets=int(wkts) if wkts is not None else None,
                    overs=str(overs_val) if overs_val is not None else None,
                    target_runs=int(eff_target) if eff_target is not None else None,
                )
            )
            crr = _safe_float(state_data.get("current_run_rate"))
            rrr = _safe_float(state_data.get("required_run_rate"))
            runs_needed = (
                max(0, int(eff_target) - runs_sc) if eff_target is not None else None
            )
            crease_state = RawProviderCreaseState(
                current_run_rate=crr,
                required_run_rate=rrr,
                runs_needed=runs_needed,
            )
            provider_updated = state_data.get("recorded_at")
            if state_data.get("result_method"):
                status_detail = f"{status_detail + ' · ' if status_detail else ''}{state_data['result_method']}"

        if not innings_scores:
            linescore = row.get("linescore")
            score_obj = row.get("score")
            if isinstance(linescore, dict) and (linescore.get("home") or linescore.get("away")):
                idx = 1
                for side_key, side_name in (("home", t1_name), ("away", t2_name)):
                    vals = linescore.get(side_key)
                    if isinstance(vals, list):
                        for val in vals:
                            if val is not None:
                                innings_scores.append(
                                    RawProviderInningsScore(
                                        innings_number=idx,
                                        batting_team_name=side_name,
                                        runs=_safe_int(val),
                                        wickets=None,
                                        overs=None,
                                    )
                                )
                                idx += 1
            elif isinstance(score_obj, dict) and status != "scheduled":
                idx = 1
                for side_key, side_name in (("home", t1_name), ("away", t2_name)):
                    val = score_obj.get(side_key)
                    if val is not None and (int(val) > 0 or status == "completed"):
                        innings_scores.append(
                            RawProviderInningsScore(
                                innings_number=idx,
                                batting_team_name=side_name,
                                runs=_safe_int(val),
                                wickets=None,
                                overs=None,
                            )
                        )
                        idx += 1

        return RawProviderMatch(
            external_match_id=match_id,
            provider=self.provider_name,
            is_mock=False,
            mock_notice=None,
            status=status,
            status_detail=status_detail,
            raw_format=raw_format,
            raw_gender=raw_gender,
            team_type=team_type,  # type: ignore[arg-type]
            competition=league,
            season=str(row["season"]) if row.get("season") is not None else None,
            match_date=match_date,
            scheduled_start_utc=str(kickoff) if kickoff else None,
            venue_name=venue_name,
            balls_per_over=balls_per_over,
            team1=team1,
            team2=team2,
            innings_scores=innings_scores,
            crease_state=crease_state,
            provider_updated_at_utc=provider_updated,
        )

    def fetch_live_matches(self) -> list[RawProviderMatch]:
        """Fetch active matches via batch `/v1/cricket/matches` + `/v1/games` and bounded `/state`."""
        now = self._now_fn()
        start_d = (now - timedelta(days=5)).strftime("%Y-%m-%d")
        end_d = (now + timedelta(days=1)).strftime("%Y-%m-%d")

        matches_rows = self._fetch_matches_window(start_d, end_d, limit=100)
        try:
            games_rows = self._fetch_games_strip()
        except LiveProviderError as exc:
            if exc.status_code in (401, 403, 429):
                raise
            games_rows = []

        games_by_id = {
            str(g.get("game_id") or g.get("id")): g
            for g in games_rows
            if g.get("game_id") or g.get("id")
        }
        matches_by_id = {str(r["id"]): r for r in matches_rows if r.get("id")}

        # Include live entries surfaced in `/v1/games` even if omitted from top 100 `/cricket/matches`
        for gid, g in games_by_id.items():
            if g.get("status") == "live" and gid not in matches_by_id:
                matches_by_id[gid] = {
                    "id": gid,
                    "league": "Cricket",
                    "kickoff_utc": g.get("scheduled_at"),
                    "status": "live",
                    "home": {
                        "id": (g.get("home_team") or {}).get("id"),
                        "name": (g.get("home_team") or {}).get("name"),
                        "short_name": (g.get("home_team") or {}).get("abbreviation"),
                    },
                    "away": {
                        "id": (g.get("away_team") or {}).get("id"),
                        "name": (g.get("away_team") or {}).get("name"),
                        "short_name": (g.get("away_team") or {}).get("abbreviation"),
                    },
                    "score": {
                        "home": (g.get("home_team") or {}).get("score"),
                        "away": (g.get("away_team") or {}).get("score"),
                    },
                    "venue": g.get("venue"),
                }

        live_candidates: list[tuple[int, str, dict[str, Any], Optional[dict[str, Any]]]] = []
        for mid, row in matches_by_id.items():
            g = games_by_id.get(mid)
            eff_status = (g or {}).get("status") or row.get("status")
            if str(eff_status).lower() not in ("live", "in_progress"):
                continue
            league_low = str(row.get("league") or "").lower()
            is_generic_t20i = league_low in ("t20i cricket", "cricket")
            prio = 1 if is_generic_t20i else 0
            live_candidates.append((prio, mid, row, g))

        live_candidates.sort(key=lambda item: (item[0], item[1]))

        results: list[RawProviderMatch] = []
        enriched_count = 0
        for _, mid, row, g in live_candidates:
            state_payload: Optional[dict[str, Any]] = None
            if enriched_count < self.max_live_state_enrich:
                enriched_count += 1
                try:
                    st_resp = self._request_json(f"/v1/cricket/matches/{mid}/state")
                    if isinstance(st_resp.get("data"), dict):
                        candidate = st_resp["data"].get("state")
                        if isinstance(candidate, dict):
                            state_payload = candidate
                except LiveProviderError as exc:
                    if exc.status_code in (401, 403, 429):
                        raise

            mapped = self._map_match_row(row, game_extra=g, state_data=state_payload)
            if mapped is not None:
                results.append(mapped)
        return results

    def fetch_upcoming_fixtures(self) -> list[RawProviderMatch]:
        """Fetch scheduled fixtures in the upcoming 30-day window via one batch request."""
        now = self._now_fn()
        start_d = now.strftime("%Y-%m-%d")
        end_d = (now + timedelta(days=30)).strftime("%Y-%m-%d")
        rows = self._fetch_matches_window(start_d, end_d, limit=100)

        out: list[RawProviderMatch] = []
        for row in rows:
            if str(row.get("status") or "").lower() not in ("scheduled", "postponed", "upcoming"):
                continue
            mapped = self._map_match_row(row)
            if mapped is not None:
                out.append(mapped)
        return out

    def fetch_recent_matches(self) -> list[RawProviderMatch]:
        """Fetch finished/abandoned matches from the trailing 14-day window via one batch request."""
        now = self._now_fn()
        start_d = (now - timedelta(days=14)).strftime("%Y-%m-%d")
        end_d = now.strftime("%Y-%m-%d")
        rows = self._fetch_matches_window(start_d, end_d, limit=100)

        out: list[RawProviderMatch] = []
        for row in rows:
            if str(row.get("status") or "").lower() not in (
                "finished",
                "final",
                "completed",
                "cancelled",
                "canceled",
                "suspended",
            ):
                continue
            mapped = self._map_match_row(row)
            if mapped is not None:
                out.append(mapped)
        return out

    def fetch_match_scorecard(self, external_match_id: str) -> Optional[RawProviderScorecard]:
        """Fetch scorecard (+ match detail & live state if in progress). Never calls `/deliveries`."""
        sc_resp = self._request_json(f"/v1/cricket/matches/{external_match_id}/scorecard")
        sc_data = sc_resp.get("data") or {}
        raw_innings = sc_data.get("innings")
        if not isinstance(raw_innings, list) or len(raw_innings) == 0:
            return None

        match_row: dict[str, Any] = {}
        try:
            m_resp = self._request_json(f"/v1/cricket/matches/{external_match_id}")
            if isinstance(m_resp.get("data"), dict):
                match_row = m_resp["data"]
        except LiveProviderError as exc:
            if exc.status_code in (401, 403, 429):
                raise

        league = str(match_row.get("league") or "")
        _, _, bpo = _infer_format_and_type(league)
        home_name = str((match_row.get("home") or {}).get("name") or "").strip()
        away_name = str((match_row.get("away") or {}).get("name") or "").strip()

        state_data: Optional[dict[str, Any]] = None
        if str(match_row.get("status") or "").lower() in ("live", "in_progress"):
            try:
                st_resp = self._request_json(f"/v1/cricket/matches/{external_match_id}/state")
                if isinstance(st_resp.get("data"), dict) and isinstance(st_resp["data"].get("state"), dict):
                    state_data = st_resp["data"]["state"]
            except LiveProviderError as exc:
                if exc.status_code in (401, 403, 429):
                    raise

        innings_cards: list[RawProviderInningsCard] = []
        latest_changed_at: Optional[str] = (
            state_data.get("recorded_at") if isinstance(state_data, dict) else None
        )

        for idx, inn in enumerate(raw_innings, start=1):
            if not isinstance(inn, dict):
                continue
            inn_num = _safe_int(inn.get("innings_number"), default=idx) or idx

            batting_rows: list[RawProviderBattingRow] = []
            wickets_from_bat = 0
            for b in inn.get("batting") or []:
                if not isinstance(b, dict):
                    continue
                d_type = b.get("dismissal_type")
                d_clean = str(d_type).strip() if d_type is not None else ""
                is_not_out = not d_clean or d_clean.lower() in ("not out", "retired hurt", "retired not out")
                if not is_not_out:
                    wickets_from_bat += 1
                batting_rows.append(
                    RawProviderBattingRow(
                        external_player_id=str(b["player_id"]) if b.get("player_id") else None,
                        name=str(b.get("player_name") or "Unknown Batter"),
                        runs=_safe_int(b.get("runs")),
                        balls_faced=_safe_int(b.get("balls")),
                        fours=_safe_int(b.get("fours")),
                        sixes=_safe_int(b.get("sixes")),
                        strike_rate=_safe_float(b.get("strike_rate")),
                        dismissal_status="not out" if is_not_out else "out",
                        dismissal_text=d_clean or "not out",
                    )
                )
                if b.get("data_changed_at") and (
                    latest_changed_at is None or str(b["data_changed_at"]) > latest_changed_at
                ):
                    latest_changed_at = str(b["data_changed_at"])

            bowling_rows: list[RawProviderBowlingRow] = []
            bowl_overs_list: list[str] = []
            bowl_runs_total = 0
            wickets_from_bowl = 0
            for bw in inn.get("bowling") or []:
                if not isinstance(bw, dict):
                    continue
                ov_str = str(bw.get("overs") or "0.0")
                bowl_overs_list.append(ov_str)
                rc = _safe_int(bw.get("runs"))
                wk = _safe_int(bw.get("wickets"))
                bowl_runs_total += rc
                wickets_from_bowl += wk
                bowling_rows.append(
                    RawProviderBowlingRow(
                        external_player_id=str(bw["player_id"]) if bw.get("player_id") else None,
                        name=str(bw.get("player_name") or "Unknown Bowler"),
                        overs=ov_str,
                        maidens=_safe_int(bw.get("maidens")),
                        runs_conceded=rc,
                        wickets=wk,
                        economy=_safe_float(bw.get("economy")),
                        wides=_safe_int(bw.get("wides")),
                        noballs=_safe_int(bw.get("no_balls")),
                    )
                )

            bat_team = str(inn.get("batting_team_name") or "").strip()
            bowl_team = str(inn.get("bowling_team_name") or "").strip()
            total_runs = bowl_runs_total if bowling_rows else sum(br.runs for br in batting_rows)
            total_wickets = max(wickets_from_bat, wickets_from_bowl)
            overs_text = _sum_overs_text(bowl_overs_list, bpo)
            target_runs: Optional[int] = None

            if isinstance(state_data, dict) and _safe_int(state_data.get("innings_number")) == inn_num:
                st_team = str((state_data.get("batting_team") or {}).get("name") or "").strip()
                if st_team and not bat_team:
                    bat_team = st_team
                if state_data.get("runs_scored") is not None:
                    total_runs = _safe_int(state_data["runs_scored"])
                if state_data.get("wickets_fallen") is not None:
                    total_wickets = _safe_int(state_data["wickets_fallen"])
                if state_data.get("overs_bowled") is not None:
                    overs_text = str(state_data["overs_bowled"])
                t_val = state_data.get("dls_target") if state_data.get("dls_target") is not None else state_data.get("target")
                if t_val is not None:
                    target_runs = _safe_int(t_val)

            if not bat_team:
                bat_team = f"Innings {inn_num}"
            if not bowl_team:
                if bat_team == home_name and away_name:
                    bowl_team = away_name
                elif bat_team == away_name and home_name:
                    bowl_team = home_name
                else:
                    bowl_team = "Opposition"

            innings_cards.append(
                RawProviderInningsCard(
                    innings_number=inn_num,
                    batting_team_name=bat_team,
                    bowling_team_name=bowl_team,
                    total_runs=total_runs,
                    total_wickets=total_wickets,
                    overs=overs_text,
                    target_runs=target_runs,
                    batting=batting_rows,
                    bowling=bowling_rows,
                )
            )

        return RawProviderScorecard(
            external_match_id=external_match_id,
            provider=self.provider_name,
            is_mock=False,
            mock_notice=None,
            innings=innings_cards,
            recent_deliveries=[],  # Paid Pro deliveries endpoint excluded on Free tier
            provider_updated_at_utc=latest_changed_at,
        )
