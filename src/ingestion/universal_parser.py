"""Multi-format single-match parser for Cricsheet v1.3.0 JSON records."""

from dataclasses import dataclass
import json
from typing import Any

from src.config.universal_mappings import (
    UniversalCanonicalTeam,
    classify_competition,
    normalize_format,
    resolve_universal_team,
)
from src.ingestion.registry_loader import RegistryBundle, resolve_match_venue
from src.validation.universal_schemas import (
    UniversalDeliveryRecord,
    UniversalInningsRecord,
    UniversalMatchRecord,
    UniversalMatchTeamRecord,
)


@dataclass
class ParsedUniversalMatch:
    """Validated canonical records extracted from one multi-format match JSON."""

    match: UniversalMatchRecord
    match_teams: list[UniversalMatchTeamRecord]
    innings: list[UniversalInningsRecord]
    deliveries: list[dict[str, Any]]
    player_registry: dict[str, str]
    venue_id: str
    teams_resolved: list[UniversalCanonicalTeam]
    raw_teams_by_id: dict[str, str]


def _extract_fielder_names(wicket_obj: dict[str, Any]) -> list[str]:
    """Extract fielder names safely, preserving unnamed substitute fielders."""
    names: list[str] = []
    for f in wicket_obj.get("fielders", []):
        if "name" in f and f["name"]:
            names.append(str(f["name"]))
        elif f.get("substitute"):
            names.append("substitute")
    return names


def _resolve_player_id(raw_name: str, registry: dict[str, str], match_id: str) -> str:
    """Look up canonical player_id from the match's info.registry.people map."""
    if raw_name not in registry:
        raise ValueError(f"Player {raw_name!r} missing from registry.people in match {match_id}")
    return registry[raw_name]


def _derive_universal_phase(
    over_number: int,
    is_super_over: bool,
    format_group: str,
    canonical_format: str,
    powerplay_to: float | None,
    target_overs: float | None,
) -> str:
    """Derive format-appropriate delivery phase from innings metadata and over index."""
    if is_super_over:
        return "super_over"

    if format_group == "Test_FC":
        if over_number < 20:
            return "new_ball"
        if over_number < 80:
            return "middle_overs"
        return "late_innings"

    if format_group == "ODI_LA":
        pp_end_over = int(powerplay_to) if powerplay_to is not None else 9
        if over_number <= pp_end_over:
            return "powerplay"
        is_shortened = (powerplay_to is not None and powerplay_to < 9.0) or (
            target_overs is not None and target_overs < 50.0
        )
        if is_shortened:
            return "shortened_post_powerplay"
        if over_number >= 40:
            return "death"
        return "middle"

    # T20 / T20I / Hundred
    default_pp_end = 4 if canonical_format == "Hundred" else 5
    pp_end_over = int(powerplay_to) if powerplay_to is not None else default_pp_end
    if over_number <= pp_end_over:
        return "powerplay"
    is_shortened = (powerplay_to is not None and powerplay_to < float(default_pp_end)) or (
        target_overs is not None and target_overs < 20.0
    )
    if is_shortened:
        return "shortened_post_powerplay"
    if over_number >= 15:
        return "death"
    return "middle"


def parse_universal_match_json(
    match_id: str,
    payload: dict[str, Any],
    registries: RegistryBundle,
    validate_deliveries: bool = True,
) -> ParsedUniversalMatch:
    """Parse a single Cricsheet JSON dictionary across Test, ODI, T20, and Hundred formats."""
    meta = payload["meta"]
    info = payload["info"]
    innings_raw: list[dict[str, Any]] = payload.get("innings", [])

    player_registry: dict[str, str] = info.get("registry", {}).get("people", {})
    if not player_registry:
        raise ValueError(f"Missing info.registry.people in match {match_id}")

    teams_raw: list[str] = info["teams"]
    if len(teams_raw) != 2:
        raise ValueError(f"Expected 2 teams in match {match_id}, found {len(teams_raw)}")

    gender = str(info["gender"])
    raw_match_type = str(info["match_type"])
    team_type = str(info.get("team_type", "club"))
    balls_per_over = int(info["balls_per_over"])
    overs_limit = int(info["overs"]) if info.get("overs") is not None else None

    event = info.get("event", {})
    competition = str(event.get("name", ""))
    canonical_format, format_group = normalize_format(raw_match_type, team_type, balls_per_over)
    competition_tier, is_international, is_major_franchise, is_domestic = classify_competition(
        competition, team_type
    )

    raw_venue_name: str = info["venue"]
    venue_id = resolve_match_venue(raw_venue_name, registries)

    # Build canonical team lookup for this match
    teams_resolved: list[UniversalCanonicalTeam] = []
    team_by_raw: dict[str, UniversalCanonicalTeam] = {}
    raw_teams_by_id: dict[str, str] = {}
    for raw_team in teams_raw:
        canonical_team = resolve_universal_team(raw_team, gender, team_type, competition)
        teams_resolved.append(canonical_team)
        team_by_raw[raw_team] = canonical_team
        raw_teams_by_id[canonical_team.team_id] = raw_team

    def _team_id_for(raw_name: str | None) -> str | None:
        if raw_name is None:
            return None
        if raw_name in team_by_raw:
            return team_by_raw[raw_name].team_id
        return resolve_universal_team(raw_name, gender, team_type, competition).team_id

    dates: list[str] = info["dates"]
    toss = info["toss"]
    toss_winner_raw = str(toss["winner"])
    toss_winner_id = _team_id_for(toss_winner_raw)
    assert toss_winner_id is not None

    outcome = info.get("outcome", {})
    raw_winner = outcome.get("winner")
    winner_team_id = _team_id_for(raw_winner)
    by_info = outcome.get("by", {})
    raw_eliminator = outcome.get("eliminator")
    eliminator_team_id = _team_id_for(raw_eliminator)
    raw_bowl_out = outcome.get("bowl_out")
    bowl_out_team_id = _team_id_for(raw_bowl_out)

    pom_list: list[str] = info.get("player_of_match", [])
    if pom_list:
        raw_pom = "; ".join(pom_list)
        pom_id = "; ".join(_resolve_player_id(name, player_registry, match_id) for name in pom_list)
    else:
        raw_pom = None
        pom_id = None

    match_record = UniversalMatchRecord(
        match_id=match_id,
        data_version=str(meta["data_version"]),
        created_date=str(meta["created"]),
        revision=int(meta["revision"]),
        season=str(info["season"]),
        competition=competition,
        competition_tier=competition_tier,
        is_international=is_international,
        is_major_franchise=is_major_franchise,
        is_domestic=is_domestic,
        team_type=team_type,
        match_number=event.get("match_number"),
        stage=event.get("stage"),
        match_date=dates[0],
        end_date=dates[-1],
        date_count=len(dates),
        venue_id=venue_id,
        raw_venue_name=raw_venue_name,
        city=info.get("city"),
        balls_per_over=balls_per_over,
        overs_limit=overs_limit,
        gender=gender,
        match_type=raw_match_type,
        canonical_format=canonical_format,
        format_group=format_group,
        toss_winner_team_id=toss_winner_id,
        raw_toss_winner=toss_winner_raw,
        toss_decision=str(toss["decision"]),
        winner_team_id=winner_team_id,
        raw_winner=raw_winner,
        win_by_runs=by_info.get("runs"),
        win_by_wickets=by_info.get("wickets"),
        win_by_innings=by_info.get("innings"),
        outcome_result=outcome.get("result"),
        outcome_method=outcome.get("method"),
        eliminator_team_id=eliminator_team_id,
        raw_eliminator=raw_eliminator,
        bowl_out_team_id=bowl_out_team_id,
        raw_bowl_out=raw_bowl_out,
        player_of_match_id=pom_id,
        raw_player_of_match=raw_pom,
        innings_count=len(innings_raw),
    )

    match_teams = [
        UniversalMatchTeamRecord(
            match_id=match_id,
            team_id=team_by_raw[raw_team].team_id,
            raw_team_name=raw_team,
            team_order=idx,
            is_toss_winner=(raw_team == toss_winner_raw),
            is_match_winner=(raw_team == raw_winner),
        )
        for idx, raw_team in enumerate(teams_raw, start=1)
    ]

    innings_records: list[UniversalInningsRecord] = []
    delivery_rows: list[dict[str, Any]] = []

    for inn_idx, inn in enumerate(innings_raw, start=1):
        innings_id = f"{match_id}_inn_{inn_idx}"
        raw_bat_team = str(inn["team"])
        bat_team_id = _team_id_for(raw_bat_team)
        assert bat_team_id is not None

        bowling_candidates = [t for t in teams_raw if t != raw_bat_team]
        if len(bowling_candidates) != 1:
            raise ValueError(
                f"Cannot resolve bowling team in {innings_id}: batting={raw_bat_team!r}, teams={teams_raw}"
            )
        raw_bowl_team = bowling_candidates[0]
        bowl_team_id = team_by_raw[raw_bowl_team].team_id

        is_super_over = bool(inn.get("super_over", False))
        is_declared = bool(inn.get("declared", False))
        is_forfeited = bool(inn.get("forfeited", False))

        target = inn.get("target") or {}
        target_overs_val = float(target["overs"]) if target.get("overs") is not None else None

        powerplays = inn.get("powerplays") or []
        pp_from = float(powerplays[0]["from"]) if powerplays else None
        pp_to = float(powerplays[0]["to"]) if powerplays else None

        penalty_meta = inn.get("penalty_runs") or {}
        penalty_pre = int(penalty_meta.get("pre", 0))
        penalty_post = int(penalty_meta.get("post", 0))

        inn_runs = 0
        inn_extras = 0
        inn_wickets = 0
        inn_deliveries = 0
        inn_legal = 0

        for ov in inn.get("overs", []):
            over_num = int(ov["over"])
            phase_val = _derive_universal_phase(
                over_num,
                is_super_over,
                format_group,
                canonical_format,
                pp_to,
                target_overs_val,
            )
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
                wicket_count = len(wickets)
                is_wicket = wicket_count > 0
                if is_wicket:
                    w0 = wickets[0]
                    wicket_kind = str(w0["kind"])
                    raw_player_out = str(w0["player_out"])
                    player_out_id = _resolve_player_id(raw_player_out, player_registry, match_id)
                    fielder_names = _extract_fielder_names(w0)
                    if wicket_count > 1:
                        extra_wkts = [
                            {
                                "kind": str(w["kind"]),
                                "player_out_id": _resolve_player_id(
                                    str(w["player_out"]), player_registry, match_id
                                ),
                                "raw_player_out_name": str(w["player_out"]),
                                "fielder_names": _extract_fielder_names(w),
                            }
                            for w in wickets[1:]
                        ]
                        additional_wickets_json = json.dumps(extra_wkts)
                    else:
                        additional_wickets_json = None
                else:
                    wicket_kind = None
                    raw_player_out = None
                    player_out_id = None
                    fielder_names = []
                    additional_wickets_json = None

                inn_runs += runs_total
                inn_extras += runs_extras
                inn_wickets += wicket_count
                if is_legal:
                    inn_legal += 1

                raw_batter = str(dlv["batter"])
                raw_bowler = str(dlv["bowler"])
                raw_non_striker = str(dlv["non_striker"])

                row_dict = {
                    "delivery_id": f"{innings_id}_seq_{inn_deliveries}",
                    "match_id": match_id,
                    "innings_id": innings_id,
                    "format_group": format_group,
                    "gender": gender,
                    "innings_number": inn_idx,
                    "over_number": over_num,
                    "ball_in_over": ball_idx,
                    "delivery_seq": inn_deliveries,
                    "actual_delivery": str(dlv["actual_delivery"]),
                    "phase": phase_val,
                    "is_super_over": is_super_over,
                    "batter_id": _resolve_player_id(raw_batter, player_registry, match_id),
                    "raw_batter_name": raw_batter,
                    "bowler_id": _resolve_player_id(raw_bowler, player_registry, match_id),
                    "raw_bowler_name": raw_bowler,
                    "non_striker_id": _resolve_player_id(raw_non_striker, player_registry, match_id),
                    "raw_non_striker_name": raw_non_striker,
                    "runs_batter": runs_batter,
                    "runs_extras": runs_extras,
                    "runs_total": runs_total,
                    "extras_wides": wides,
                    "extras_noballs": noballs,
                    "extras_byes": byes,
                    "extras_legbyes": legbyes,
                    "extras_penalty": penalty,
                    "is_legal_delivery": is_legal,
                    "is_wicket": is_wicket,
                    "wicket_count": wicket_count,
                    "wicket_kind": wicket_kind,
                    "player_out_id": player_out_id,
                    "raw_player_out_name": raw_player_out,
                    "fielder_names": fielder_names,
                    "additional_wickets_json": additional_wickets_json,
                    "has_review": ("review" in dlv),
                    "has_replacement": ("replacements" in dlv),
                }
                if validate_deliveries:
                    UniversalDeliveryRecord(**row_dict)
                delivery_rows.append(row_dict)

        innings_records.append(
            UniversalInningsRecord(
                innings_id=innings_id,
                match_id=match_id,
                innings_number=inn_idx,
                batting_team_id=bat_team_id,
                raw_batting_team_name=raw_bat_team,
                bowling_team_id=bowl_team_id,
                raw_bowling_team_name=raw_bowl_team,
                is_super_over=is_super_over,
                is_declared=is_declared,
                is_forfeited=is_forfeited,
                target_runs=target.get("runs"),
                target_overs=target_overs_val,
                has_powerplay_meta=bool(powerplays),
                powerplay_count=len(powerplays),
                powerplay_from=pp_from,
                powerplay_to=pp_to,
                has_miscounted_overs=("miscounted_overs" in inn),
                absent_hurt_count=len(inn.get("absent_hurt", [])),
                penalty_runs_pre=penalty_pre,
                penalty_runs_post=penalty_post,
                delivery_runs=inn_runs,
                total_runs=inn_runs + penalty_pre + penalty_post,
                total_extras=inn_extras,
                total_wickets=inn_wickets,
                total_deliveries=inn_deliveries,
                legal_deliveries=inn_legal,
            )
        )

    return ParsedUniversalMatch(
        match=match_record,
        match_teams=match_teams,
        innings=innings_records,
        deliveries=delivery_rows,
        player_registry=player_registry,
        venue_id=venue_id,
        teams_resolved=teams_resolved,
        raw_teams_by_id=raw_teams_by_id,
    )
