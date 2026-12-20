"""Single-match parser for Cricsheet v1.3.0 IPL JSON records."""

from dataclasses import dataclass
from typing import Any

from src.config.mappings import resolve_team
from src.ingestion.registry_loader import RegistryBundle, resolve_match_venue
from src.validation.schemas import (
    DeliveryRecord,
    InningsRecord,
    MatchRecord,
    MatchTeamRecord,
)


@dataclass
class ParsedMatch:
    """Validated canonical records extracted from one IPL match JSON."""

    match: MatchRecord
    match_teams: list[MatchTeamRecord]
    innings: list[InningsRecord]
    deliveries: list[DeliveryRecord]
    player_registry: dict[str, str]
    venue_id: str


def _resolve_player_id(raw_name: str, registry: dict[str, str], match_id: str) -> str:
    """Look up canonical player_id from the match's info.registry.people map."""
    if raw_name not in registry:
        raise ValueError(f"Player {raw_name!r} missing from registry.people in match {match_id}")
    return registry[raw_name]


def _derive_phase(
    over_number: int,
    is_super_over: bool,
    powerplay_to: float | None,
    target_overs: float | None,
) -> str:
    """Derive delivery phase transparently from innings metadata and over index."""
    if is_super_over:
        return "super_over"
    pp_end_over = int(powerplay_to) if powerplay_to is not None else 5
    if over_number <= pp_end_over:
        return "powerplay"
    is_shortened = (powerplay_to is not None and powerplay_to < 5.0) or (
        target_overs is not None and target_overs < 20.0
    )
    if is_shortened:
        return "shortened_post_powerplay"
    if over_number >= 15:
        return "death"
    return "middle"


def _parse_outcome_fields(
    outcome: dict[str, Any],
) -> tuple[str | None, str | None, int | None, int | None, str | None, str | None, str | None, str | None]:
    """Extract winner, margin, result, method, and super-over eliminator cleanly."""
    raw_winner = outcome.get("winner")
    winner_team_id = resolve_team(raw_winner).team_id if raw_winner else None

    by_info = outcome.get("by", {})
    win_by_runs = by_info.get("runs")
    win_by_wickets = by_info.get("wickets")

    raw_eliminator = outcome.get("eliminator")
    eliminator_team_id = resolve_team(raw_eliminator).team_id if raw_eliminator else None

    return (
        winner_team_id,
        raw_winner,
        win_by_runs,
        win_by_wickets,
        outcome.get("result"),
        outcome.get("method"),
        eliminator_team_id,
        raw_eliminator,
    )


def parse_match_json(
    match_id: str,
    payload: dict[str, Any],
    registries: RegistryBundle,
) -> ParsedMatch:
    """Parse and validate a single IPL match JSON dictionary into canonical models."""
    meta = payload["meta"]
    info = payload["info"]
    innings_raw: list[dict[str, Any]] = payload.get("innings", [])

    player_registry: dict[str, str] = info.get("registry", {}).get("people", {})
    if not player_registry:
        raise ValueError(f"Missing info.registry.people in match {match_id}")

    teams_raw: list[str] = info["teams"]
    if len(teams_raw) != 2:
        raise ValueError(f"Expected 2 teams in match {match_id}, found {len(teams_raw)}")

    raw_venue_name: str = info["venue"]
    venue_id = resolve_match_venue(raw_venue_name, registries)

    dates: list[str] = info["dates"]
    event = info.get("event", {})
    toss = info["toss"]
    toss_winner_raw: str = toss["winner"]
    toss_winner_id = resolve_team(toss_winner_raw).team_id

    (
        winner_team_id,
        raw_winner,
        win_by_runs,
        win_by_wickets,
        outcome_result,
        outcome_method,
        eliminator_team_id,
        raw_eliminator,
    ) = _parse_outcome_fields(info["outcome"])

    # Defensively preserve all entries if multiple Player of the Match awards ever occur.
    pom_list: list[str] = info.get("player_of_match", [])
    if pom_list:
        raw_pom = "; ".join(pom_list)
        pom_ids = [_resolve_player_id(name, player_registry, match_id) for name in pom_list]
        pom_id = "; ".join(pom_ids)
    else:
        raw_pom = None
        pom_id = None

    match_record = MatchRecord(
        match_id=match_id,
        data_version=str(meta["data_version"]),
        created_date=str(meta["created"]),
        revision=int(meta["revision"]),
        season=str(info["season"]),
        competition=str(event.get("name", "")),
        match_number=event.get("match_number"),
        stage=event.get("stage"),
        match_date=dates[0],
        end_date=dates[-1],
        date_count=len(dates),
        venue_id=venue_id,
        raw_venue_name=raw_venue_name,
        city=info.get("city"),
        balls_per_over=int(info["balls_per_over"]),
        overs_limit=int(info["overs"]),
        gender=str(info["gender"]),
        match_type=str(info["match_type"]),
        toss_winner_team_id=toss_winner_id,
        raw_toss_winner=toss_winner_raw,
        toss_decision=str(toss["decision"]),
        winner_team_id=winner_team_id,
        raw_winner=raw_winner,
        win_by_runs=win_by_runs,
        win_by_wickets=win_by_wickets,
        outcome_result=outcome_result,
        outcome_method=outcome_method,
        eliminator_team_id=eliminator_team_id,
        raw_eliminator=raw_eliminator,
        player_of_match_id=pom_id,
        raw_player_of_match=raw_pom,
        innings_count=len(innings_raw),
    )

    match_teams: list[MatchTeamRecord] = []
    team_pair_ids: list[tuple[str, str]] = []
    for idx, raw_team in enumerate(teams_raw, start=1):
        canonical_team = resolve_team(raw_team)
        team_pair_ids.append((canonical_team.team_id, raw_team))
        match_teams.append(
            MatchTeamRecord(
                match_id=match_id,
                team_id=canonical_team.team_id,
                raw_team_name=raw_team,
                team_order=idx,
                is_toss_winner=(raw_team == toss_winner_raw),
                is_match_winner=(raw_team == raw_winner),
            )
        )

    innings_records: list[InningsRecord] = []
    delivery_records: list[DeliveryRecord] = []

    for inn_idx, inn in enumerate(innings_raw, start=1):
        innings_id = f"{match_id}_inn_{inn_idx}"
        raw_bat_team: str = inn["team"]
        bat_team_id = resolve_team(raw_bat_team).team_id

        bowling_candidates = [(tid, rname) for tid, rname in team_pair_ids if rname != raw_bat_team]
        if len(bowling_candidates) != 1:
            raise ValueError(
                f"Cannot resolve bowling team in {innings_id}: batting={raw_bat_team!r}, teams={teams_raw}"
            )
        bowl_team_id, raw_bowl_team = bowling_candidates[0]

        is_super_over = bool(inn.get("super_over", False))
        target = inn.get("target") or {}
        target_overs_val = float(target["overs"]) if target.get("overs") is not None else None
        powerplays = inn.get("powerplays") or []
        if len(powerplays) > 1:
            raise ValueError(f"Unexpected multiple powerplays ({len(powerplays)}) in {innings_id}")
        pp_from = float(powerplays[0]["from"]) if powerplays else None
        pp_to = float(powerplays[0]["to"]) if powerplays else None

        inn_runs = 0
        inn_extras = 0
        inn_wickets = 0
        inn_deliveries = 0
        inn_legal = 0

        for ov in inn.get("overs", []):
            over_num = int(ov["over"])
            for ball_idx, dlv in enumerate(ov.get("deliveries", []), start=1):
                inn_deliveries += 1
                runs = dlv["runs"]
                runs_batter = int(runs["batter"])
                runs_extras = int(runs["extras"])
                runs_total = int(runs["total"])

                extras = dlv.get("extras") or {}
                wides = int(extras.get("wides", 0))
                noballs = int(extras.get("noballs", 0))
                byes = int(extras.get("byes", 0))
                legbyes = int(extras.get("legbyes", 0))
                penalty = int(extras.get("penalty", 0))
                is_legal = (wides == 0) and (noballs == 0)

                wickets = dlv.get("wickets") or []
                if len(wickets) > 1:
                    raise ValueError(
                        f"Multiple wickets ({len(wickets)}) on single ball in {innings_id} over {over_num}"
                    )
                is_wicket = len(wickets) == 1
                if is_wicket:
                    w0 = wickets[0]
                    wicket_kind = str(w0["kind"])
                    raw_player_out = str(w0["player_out"])
                    player_out_id = _resolve_player_id(raw_player_out, player_registry, match_id)
                    fielder_names = [str(f["name"]) for f in w0.get("fielders", [])]
                else:
                    wicket_kind = None
                    raw_player_out = None
                    player_out_id = None
                    fielder_names = []

                inn_runs += runs_total
                inn_extras += runs_extras
                if is_wicket:
                    inn_wickets += 1
                if is_legal:
                    inn_legal += 1

                raw_batter = str(dlv["batter"])
                raw_bowler = str(dlv["bowler"])
                raw_non_striker = str(dlv["non_striker"])

                delivery_records.append(
                    DeliveryRecord(
                        delivery_id=f"{innings_id}_seq_{inn_deliveries}",
                        match_id=match_id,
                        innings_id=innings_id,
                        innings_number=inn_idx,
                        over_number=over_num,
                        ball_in_over=ball_idx,
                        delivery_seq=inn_deliveries,
                        actual_delivery=str(dlv["actual_delivery"]),
                        phase=_derive_phase(over_num, is_super_over, pp_to, target_overs_val),
                        is_super_over=is_super_over,
                        batter_id=_resolve_player_id(raw_batter, player_registry, match_id),
                        raw_batter_name=raw_batter,
                        bowler_id=_resolve_player_id(raw_bowler, player_registry, match_id),
                        raw_bowler_name=raw_bowler,
                        non_striker_id=_resolve_player_id(raw_non_striker, player_registry, match_id),
                        raw_non_striker_name=raw_non_striker,
                        runs_batter=runs_batter,
                        runs_extras=runs_extras,
                        runs_total=runs_total,
                        extras_wides=wides,
                        extras_noballs=noballs,
                        extras_byes=byes,
                        extras_legbyes=legbyes,
                        extras_penalty=penalty,
                        is_legal_delivery=is_legal,
                        is_wicket=is_wicket,
                        wicket_kind=wicket_kind,
                        player_out_id=player_out_id,
                        raw_player_out_name=raw_player_out,
                        fielder_names=fielder_names,
                        has_review=("review" in dlv),
                        has_replacement=("replacements" in dlv),
                    )
                )

        innings_records.append(
            InningsRecord(
                innings_id=innings_id,
                match_id=match_id,
                innings_number=inn_idx,
                batting_team_id=bat_team_id,
                raw_batting_team_name=raw_bat_team,
                bowling_team_id=bowl_team_id,
                raw_bowling_team_name=raw_bowl_team,
                is_super_over=is_super_over,
                target_runs=target.get("runs"),
                target_overs=target_overs_val,
                has_powerplay_meta=bool(powerplays),
                powerplay_from=pp_from,
                powerplay_to=pp_to,
                has_miscounted_overs=("miscounted_overs" in inn),
                absent_hurt_count=len(inn.get("absent_hurt", [])),
                total_runs=inn_runs,
                total_extras=inn_extras,
                total_wickets=inn_wickets,
                total_deliveries=inn_deliveries,
                legal_deliveries=inn_legal,
            )
        )

    return ParsedMatch(
        match=match_record,
        match_teams=match_teams,
        innings=innings_records,
        deliveries=delivery_records,
        player_registry=player_registry,
        venue_id=venue_id,
    )
