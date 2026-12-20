"""Multi-format training, validation tuning, chronological backtesting, and registry runner."""

from __future__ import annotations

from datetime import datetime, timezone
import gc
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config.paths import (
    DATA_MODELS_DIR,
    MODEL_REGISTRY_JSON,
    UNIVERSAL_INGESTION_MANIFEST_JSON,
    UNIVERSAL_TABLES,
)
from src.ml.metrics import (
    binary_classification_metrics,
    multiclass_classification_metrics,
    regression_metrics,
)
from src.ml.models import (
    CalibratedLogisticClassifier,
    MultinomialSoftmaxClassifier,
    StandardizedRidgeRegressor,
    _sigmoid,
)
from src.ml.registry import register_model_run, save_model_artifact
from src.ml.universal_features import (
    LIMITED_CHASE_FEATURES,
    LIMITED_INN1_WIN_FEATURES,
    LIMITED_SCORE_FEATURES,
    TEST_OUTCOME_FEATURES,
    TEST_SCORE_FEATURES,
    build_cohort_feature_dataset,
)
from src.services.sqlite_store import DEFAULT_DB_PATH

COHORT_SPECS: list[tuple[str, str, list[str], str]] = [
    ("T20", "male", ["T20I", "T20", "Hundred"], "Men's T20I, IPL, BBL, PSL, CPL, BPL, SA20, ILT20, MLC, The Hundred Men's, Domestic T20"),
    ("T20", "female", ["T20I", "T20", "Hundred"], "Women's T20I, WPL, WBBL, The Hundred Women's, WCPL, WCSL, FairBreak, Domestic T20"),
    ("ODI_LA", "male", ["ODI", "List-A"], "Men's ODI, ICC World Cups, Champions Trophy, List-A"),
    ("ODI_LA", "female", ["ODI", "List-A"], "Women's ODI, ICC Women's World Cup, Championship, List-A"),
    ("Test_FC", "male", ["Test", "First-Class"], "Men's Test, World Test Championship, First-Class"),
]


def _load_dataset_provenance() -> dict[str, Any]:
    if not UNIVERSAL_INGESTION_MANIFEST_JSON.is_file():
        return {"dataset_version": "unavailable", "pipeline_version": "unavailable"}
    manifest = json.loads(UNIVERSAL_INGESTION_MANIFEST_JSON.read_text(encoding="utf-8"))
    hashes = manifest.get("source_hashes_sha256") or {}
    mh = str(hashes.get("all_male_json_zip", ""))[:8]
    fh = str(hashes.get("all_female_json_zip", ""))[:8]
    return {
        "dataset_version": f"universal-sha256:{mh}+{fh}" if mh and fh else "unavailable",
        "pipeline_version": str(manifest.get("pipeline_version", "unavailable")),
        "generated_at_utc": manifest.get("generated_at_utc"),
    }


def _date_period(df: pd.DataFrame) -> str:
    if df.empty:
        return "none"
    return f"{df['match_date'].min()} to {df['match_date'].max()} ({df['match_id'].nunique()} matches)"


def _baseline_limited_score(df: pd.DataFrame, train_mean_inn1: float) -> np.ndarray:
    par = df["venue_hist_inn1_avg"].fillna(train_mean_inn1).to_numpy(dtype="float64")
    rem_frac = np.maximum(0.0, 1.0 - df["progress_frac"].to_numpy(dtype="float64"))
    wkt_factor = np.power(np.maximum(df["wickets_in_hand"].to_numpy(dtype="float64"), 0.0) / 10.0, 0.6)
    return df["current_runs"].to_numpy(dtype="float64") + par * rem_frac * wkt_factor


def _baseline_limited_chase(df: pd.DataFrame) -> np.ndarray:
    crr = df["current_run_rate"].fillna(0.0).to_numpy(dtype="float64")
    rrr = df["required_run_rate"].to_numpy(dtype="float64")
    wih = df["wickets_in_hand"].to_numpy(dtype="float64")
    return _sigmoid(0.45 * (crr - rrr) + 0.25 * (wih - 5.0))


def _stratified_limited_eval(
    df: pd.DataFrame,
    y_true: np.ndarray,
    preds: np.ndarray,
    is_regression: bool,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tier_col, tier_label in (("is_international", "international"), ("is_major_franchise", "major_franchise")):
        mask = df[tier_col].to_numpy(dtype="int8") == 1
        if int(np.sum(mask)) >= 50:
            out[tier_label] = (
                regression_metrics(y_true[mask], preds[mask])
                if is_regression
                else binary_classification_metrics(y_true[mask], preds[mask])
            )

    # Progress buckets (Early 0-33%, Middle 33-70%, Late 70-100%)
    prog = df["progress_frac"].to_numpy(dtype="float64")
    for name, lo, hi in (("early", 0.0, 0.34), ("middle", 0.34, 0.71), ("late", 0.71, 1.01)):
        mask = (prog >= lo) & (prog < hi)
        if int(np.sum(mask)) >= 50:
            out[f"stage_{name}"] = (
                regression_metrics(y_true[mask], preds[mask])
                if is_regression
                else binary_classification_metrics(y_true[mask], preds[mask])
            )
    return out


def _train_and_eval_ridge_score(
    df: pd.DataFrame,
    feature_names: tuple[str, ...],
    format_group: str,
    gender: str,
    supported_formats: list[str],
    supported_competitions: str,
    provenance: dict[str, Any],
    db_path: Path,
    models_dir: Path,
    registry_json_path: Path,
) -> dict[str, Any]:
    tr = df[df["split"] == "train"].copy()
    va = df[df["split"] == "val"].copy()
    te = df[df["split"] == "test"].copy()

    # Final score = current_runs + predicted remaining_runs
    y_tr_rem = tr["target_remaining_runs"].to_numpy(dtype="float64")
    y_va_rem = va["target_remaining_runs"].to_numpy(dtype="float64")
    y_va_tot = va["final_innings_runs"].to_numpy(dtype="float64")
    y_te_tot = te["final_innings_runs"].to_numpy(dtype="float64")

    train_mean_inn1 = float(tr.groupby("match_id")["final_innings_runs"].first().mean())

    # Baseline predictions
    if format_group == "Test_FC":
        par_va = va["venue_hist_inn1_avg"].fillna(train_mean_inn1).to_numpy(dtype="float64")
        par_te = te["venue_hist_inn1_avg"].fillna(train_mean_inn1).to_numpy(dtype="float64")
        base_va = np.maximum(va["current_runs"].to_numpy(dtype="float64"), par_va)
        base_te = np.maximum(te["current_runs"].to_numpy(dtype="float64"), par_te)
    else:
        base_va = _baseline_limited_score(va, train_mean_inn1)
        base_te = _baseline_limited_score(te, train_mean_inn1)

    base_val_m = regression_metrics(y_va_tot, base_va)
    base_test_m = regression_metrics(y_te_tot, base_te)

    # Tune Ridge alpha on Validation MAE
    best_model = None
    best_alpha = 100.0
    best_val_mae = float("inf")
    for alpha in (10.0, 50.0, 200.0, 1000.0):
        cand = StandardizedRidgeRegressor.fit(tr, y_tr_rem, feature_names, alpha=alpha)
        pred_va = np.maximum(
            va["current_runs"].to_numpy(dtype="float64"),
            va["current_runs"].to_numpy(dtype="float64") + cand.predict(va),
        )
        mae = float(np.mean(np.abs(y_va_tot - pred_va)))
        if mae < best_val_mae:
            best_val_mae = mae
            best_alpha = alpha
            best_model = cand

    assert best_model is not None
    best_model.calibrate_intervals(va, y_va_rem)

    pred_va_tot = np.maximum(
        va["current_runs"].to_numpy(dtype="float64"),
        va["current_runs"].to_numpy(dtype="float64") + best_model.predict(va),
    )
    pred_te_tot = np.maximum(
        te["current_runs"].to_numpy(dtype="float64"),
        te["current_runs"].to_numpy(dtype="float64") + best_model.predict(te),
    )
    va_lo = np.maximum(va["current_runs"].to_numpy(dtype="float64"), pred_va_tot + best_model.residual_q25)
    va_hi = np.maximum(va_lo, pred_va_tot + best_model.residual_q75)
    te_lo = np.maximum(te["current_runs"].to_numpy(dtype="float64"), pred_te_tot + best_model.residual_q25)
    te_hi = np.maximum(te_lo, pred_te_tot + best_model.residual_q75)

    val_m = regression_metrics(y_va_tot, pred_va_tot, va_lo, va_hi)
    test_m = regression_metrics(y_te_tot, pred_te_tot, te_lo, te_hi)
    test_m["stratified"] = _stratified_limited_eval(te, y_te_tot, pred_te_tot, is_regression=True)

    approved = (val_m["mae"] < base_val_m["mae"]) and (test_m["mae"] < base_test_m["mae"])
    model_id = f"{format_group.lower()}_{gender}_score_inn1_v1"
    limitations = (
        "Predicts remaining runs from scoreboard state and causal team/venue priors; "
        "excludes unobserved pitch, weather/dew, and pre-match lineups."
    )
    rel_artifact = f"data/models/{model_id}.json"

    record = {
        "model_id": model_id,
        "model_name": f"{format_group} ({gender}) 1st-Innings Score Ridge Predictor",
        "model_version": "1.0.0",
        "task_type": "score_inn1",
        "format_group": format_group,
        "gender": gender,
        "supported_formats": supported_formats,
        "supported_competitions": supported_competitions,
        "training_date_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_provenance": provenance,
        "feature_list": list(feature_names),
        "train_period": _date_period(tr),
        "val_period": _date_period(va),
        "test_period": _date_period(te),
        "evaluation_metrics": {"alpha": best_alpha, "val": val_m, "test": test_m},
        "baseline_metrics": {"val": base_val_m, "test": base_test_m},
        "status": "approved" if approved else "rejected_below_baseline",
        "is_active": approved,
        "limitations": limitations,
        "artifact_path": rel_artifact,
    }
    save_model_artifact(model_id, best_model, record, models_dir=models_dir)
    register_model_run(record, db_path=db_path, registry_json_path=registry_json_path)
    return record


def _train_and_eval_binary(
    df: pd.DataFrame,
    target_col: str,
    task_type: str,
    model_name: str,
    feature_names: tuple[str, ...],
    format_group: str,
    gender: str,
    supported_formats: list[str],
    supported_competitions: str,
    provenance: dict[str, Any],
    db_path: Path,
    models_dir: Path,
    registry_json_path: Path,
) -> dict[str, Any]:
    tr = df[df["split"] == "train"].copy()
    va = df[df["split"] == "val"].copy()
    te = df[df["split"] == "test"].copy()

    y_tr = tr[target_col].to_numpy(dtype="float64")
    y_va = va[target_col].to_numpy(dtype="float64")
    y_te = te[target_col].to_numpy(dtype="float64")

    if task_type == "chase_win":
        base_va_p = _baseline_limited_chase(va)
        base_te_p = _baseline_limited_chase(te)
    else:
        tr_rate = float(np.mean(y_tr))
        base_va_p = np.full(len(va), tr_rate, dtype="float64")
        base_te_p = np.full(len(te), tr_rate, dtype="float64")

    base_val_m = binary_classification_metrics(y_va, base_va_p)
    base_test_m = binary_classification_metrics(y_te, base_te_p)

    best_model = None
    best_l2 = 50.0
    best_brier = float("inf")
    for l2 in (10.0, 50.0, 200.0, 1000.0):
        cand = CalibratedLogisticClassifier.fit(tr, y_tr, feature_names, l2_reg=l2)
        p_va = cand.predict_proba(va)
        brier = float(np.mean((p_va - y_va) ** 2))
        if brier < best_brier:
            best_brier = brier
            best_l2 = l2
            best_model = cand

    assert best_model is not None
    best_model.fit_platt_calibration(va, y_va)

    p_va_cal = best_model.predict_proba(va)
    p_te_cal = best_model.predict_proba(te)
    val_m = binary_classification_metrics(y_va, p_va_cal)
    test_m = binary_classification_metrics(y_te, p_te_cal)
    test_m["stratified"] = _stratified_limited_eval(te, y_te, p_te_cal, is_regression=False)

    approved = (
        float(val_m["brier_score"]) < float(base_val_m["brier_score"])
        and float(test_m["brier_score"]) < float(base_test_m["brier_score"])
    )
    model_id = f"{format_group.lower()}_{gender}_{task_type}_v1"
    limitations = (
        "Calibrated binary win probability assumes non-D/L completed limited-overs structure; "
        "excludes unobserved dew, pitch wear, and remaining lineup depth."
    )
    rel_artifact = f"data/models/{model_id}.json"

    record = {
        "model_id": model_id,
        "model_name": model_name,
        "model_version": "1.0.0",
        "task_type": task_type,
        "format_group": format_group,
        "gender": gender,
        "supported_formats": supported_formats,
        "supported_competitions": supported_competitions,
        "training_date_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_provenance": provenance,
        "feature_list": list(feature_names),
        "train_period": _date_period(tr),
        "val_period": _date_period(va),
        "test_period": _date_period(te),
        "evaluation_metrics": {
            "l2_reg": best_l2,
            "platt_scale": round(best_model.platt_scale, 4),
            "platt_shift": round(best_model.platt_shift, 4),
            "val": val_m,
            "test": test_m,
        },
        "baseline_metrics": {"val": base_val_m, "test": base_test_m},
        "status": "approved" if approved else "rejected_below_baseline",
        "is_active": approved,
        "limitations": limitations,
        "artifact_path": rel_artifact,
    }
    save_model_artifact(model_id, best_model, record, models_dir=models_dir)
    register_model_run(record, db_path=db_path, registry_json_path=registry_json_path)
    return record


def _train_and_eval_test_3class(
    df: pd.DataFrame,
    provenance: dict[str, Any],
    db_path: Path,
    models_dir: Path,
    registry_json_path: Path,
) -> dict[str, Any]:
    tr = df[df["split"] == "train"].copy()
    va = df[df["split"] == "val"].copy()
    te = df[df["split"] == "test"].copy()

    y_tr = tr["target_test_outcome"].to_numpy(dtype="int32")
    y_va = va["target_test_outcome"].to_numpy(dtype="int32")
    y_te = te["target_test_outcome"].to_numpy(dtype="int32")

    # Baseline = empirical class frequencies from training set
    counts = np.bincount(y_tr, minlength=3).astype("float64")
    base_probs = counts / np.sum(counts)
    base_va_p = np.tile(base_probs, (len(va), 1))
    base_te_p = np.tile(base_probs, (len(te), 1))

    base_val_m = multiclass_classification_metrics(y_va, base_va_p)
    base_test_m = multiclass_classification_metrics(y_te, base_te_p)

    best_model = None
    best_l2 = 100.0
    best_brier = float("inf")
    for l2 in (25.0, 100.0, 500.0, 2000.0):
        cand = MultinomialSoftmaxClassifier.fit(tr, y_tr, TEST_OUTCOME_FEATURES, l2_reg=l2)
        p_va = cand.predict_proba(va)
        onehot = np.zeros_like(p_va)
        onehot[np.arange(len(y_va)), y_va] = 1.0
        brier = float(np.mean(np.sum((p_va - onehot) ** 2, axis=1)))
        if brier < best_brier:
            best_brier = brier
            best_l2 = l2
            best_model = cand

    assert best_model is not None
    best_model.fit_temperature_scaling(va, y_va)

    p_va_cal = best_model.predict_proba(va)
    p_te_cal = best_model.predict_proba(te)
    val_m = multiclass_classification_metrics(y_va, p_va_cal)
    test_m = multiclass_classification_metrics(y_te, p_te_cal)

    approved = (
        float(val_m["brier_score"]) < float(base_val_m["brier_score"])
        and float(test_m["brier_score"]) < float(base_test_m["brier_score"])
    )
    model_id = "test_fc_male_outcome_3class_v1"
    limitations = (
        "3-class Test/First-Class outcome model (team1_win, team2_win, draw) uses innings, "
        "lead/trail, wickets, and balls elapsed; weather/rain time lost and day-5 pitch wear are unobserved."
    )
    rel_artifact = f"data/models/{model_id}.json"

    record = {
        "model_id": model_id,
        "model_name": "Test_FC (male) 3-Class Match Outcome & Draw Predictor",
        "model_version": "1.0.0",
        "task_type": "test_outcome_3class",
        "format_group": "Test_FC",
        "gender": "male",
        "supported_formats": ["Test", "First-Class"],
        "supported_competitions": "Men's Test, World Test Championship, First-Class",
        "training_date_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_provenance": provenance,
        "feature_list": list(TEST_OUTCOME_FEATURES),
        "train_period": _date_period(tr),
        "val_period": _date_period(va),
        "test_period": _date_period(te),
        "evaluation_metrics": {
            "l2_reg": best_l2,
            "temperature": round(best_model.temperature, 4),
            "val": val_m,
            "test": test_m,
        },
        "baseline_metrics": {"val": base_val_m, "test": base_test_m},
        "status": "approved" if approved else "rejected_below_baseline",
        "is_active": approved,
        "limitations": limitations,
        "artifact_path": rel_artifact,
    }
    save_model_artifact(model_id, best_model, record, models_dir=models_dir)
    register_model_run(record, db_path=db_path, registry_json_path=registry_json_path)
    return record


def _build_priors_snapshot(models_dir: Path = DATA_MODELS_DIR) -> Path:
    """Persist lightweight global, venue, and team statistical priors per `(format_group, gender)` for fast inference."""
    matches = pd.read_parquet(
        UNIVERSAL_TABLES["matches"],
        columns=[
            "match_id",
            "match_date",
            "format_group",
            "gender",
            "venue_id",
            "winner_team_id",
            "outcome_result",
            "outcome_method",
            "innings_count",
        ],
    )
    innings = pd.read_parquet(
        UNIVERSAL_TABLES["innings"],
        columns=["match_id", "innings_number", "batting_team_id", "bowling_team_id", "is_super_over", "total_runs", "legal_deliveries"],
        filters=[("is_super_over", "==", False)],
    )
    mt = pd.read_parquet(
        UNIVERSAL_TABLES["match_teams"],
        columns=["match_id", "team_id", "is_match_winner"],
    )

    inn1 = innings[innings["innings_number"] == 1][["match_id", "batting_team_id", "total_runs"]].rename(
        columns={"batting_team_id": "inn1_bat", "total_runs": "inn1_runs"}
    )
    inn2 = innings[innings["innings_number"] == 2][["match_id", "batting_team_id"]].rename(
        columns={"batting_team_id": "inn2_bat"}
    )
    m = matches.merge(inn1, on="match_id", how="left").merge(inn2, on="match_id", how="left")

    snapshot: dict[str, Any] = {}
    for (fg, g), grp in m.groupby(["format_group", "gender"], sort=False):
        key = f"{fg}/{g}"
        clean = grp[(grp["outcome_result"] != "no result") & (~grp["outcome_method"].isin(["D/L", "VJD"]))]
        decided = clean[clean["winner_team_id"].notna()]
        g_inn1_avg = float(clean["inn1_runs"].mean()) if not clean["inn1_runs"].dropna().empty else 160.0
        g_chase_rate = float((decided["winner_team_id"] == decided["inn2_bat"]).mean()) if not decided.empty else 0.5
        g_draw_rate = float((clean["outcome_result"] == "draw").mean()) if fg == "Test_FC" and not clean.empty else 0.0

        # Venue priors shrunk toward global
        v_map: dict[str, dict[str, float]] = {}
        for vid, vgrp in clean.groupby("venue_id", sort=False):
            n_v = len(vgrp)
            v_dec = vgrp[vgrp["winner_team_id"].notna()]
            v_inn1 = vgrp["inn1_runs"].dropna()
            shrunk_inn1 = (float(v_inn1.sum()) + 5.0 * g_inn1_avg) / (len(v_inn1) + 5.0)
            shrunk_chase = (
                (float((v_dec["winner_team_id"] == v_dec["inn2_bat"]).sum()) + 5.0 * g_chase_rate)
                / (len(v_dec) + 5.0)
            )
            shrunk_draw = (float((vgrp["outcome_result"] == "draw").sum()) + 5.0 * g_draw_rate) / (n_v + 5.0)
            v_map[str(vid)] = {
                "matches": int(n_v),
                "inn1_avg": round(shrunk_inn1, 2),
                "chase_win_rate": round(shrunk_chase, 4),
                "draw_rate": round(shrunk_draw, 4),
            }

        # Team priors shrunk toward global
        m_ids = set(grp["match_id"])
        t_mt = mt[mt["match_id"].isin(m_ids)].merge(
            grp[["match_id", "outcome_result"]], on="match_id", how="inner"
        )
        t_inn = innings[innings["match_id"].isin(m_ids)]
        bat_t = t_inn.groupby("batting_team_id", sort=False).agg(runs=("total_runs", "sum"), balls=("legal_deliveries", "sum"))
        bowl_t = t_inn.groupby("bowling_team_id", sort=False).agg(runs=("total_runs", "sum"), balls=("legal_deliveries", "sum"))
        g_rr = float((bat_t["runs"].sum() * 6.0) / max(bat_t["balls"].sum(), 1))

        t_map: dict[str, dict[str, float]] = {}
        for tid, tgrp in t_mt.groupby("team_id", sort=False):
            n_t = len(tgrp)
            wins = float(tgrp["is_match_winner"].sum()) + (0.5 * float((tgrp["outcome_result"] == "draw").sum()) if fg == "Test_FC" else 0.0)
            wr = (wins + 10.0 * 0.5) / (n_t + 10.0)
            b_r = float(bat_t.loc[tid, "runs"]) if tid in bat_t.index else 0.0
            b_b = float(bat_t.loc[tid, "balls"]) if tid in bat_t.index else 0.0
            bw_r = float(bowl_t.loc[tid, "runs"]) if tid in bowl_t.index else 0.0
            bw_b = float(bowl_t.loc[tid, "balls"]) if tid in bowl_t.index else 0.0
            t_rr = (b_r * 6.0 + 1200.0 * g_rr) / (b_b + 1200.0)
            t_ec = (bw_r * 6.0 + 1200.0 * g_rr) / (bw_b + 1200.0)
            t_map[str(tid)] = {
                "matches": int(n_t),
                "win_rate": round(wr, 4),
                "hist_rr": round(t_rr, 3),
                "hist_econ": round(t_ec, 3),
            }

        snapshot[key] = {
            "global": {
                "matches": int(len(clean)),
                "inn1_avg": round(g_inn1_avg, 2),
                "chase_win_rate": round(g_chase_rate, 4),
                "draw_rate": round(g_draw_rate, 4),
                "hist_rr": round(g_rr, 3),
            },
            "venues": v_map,
            "teams": t_map,
        }

    out_path = models_dir / "priors_snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot), encoding="utf-8")
    return out_path


def run_all_cohorts_training_and_backtest(
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> list[dict[str, Any]]:
    """Train, calibrate, backtest, and register all supported multi-format predictive models."""
    provenance = _load_dataset_provenance()
    all_records: list[dict[str, Any]] = []

    for fg, gender, supp_fmts, supp_comps in COHORT_SPECS:
        datasets = build_cohort_feature_dataset(format_group=fg, gender=gender)
        if fg == "Test_FC":
            all_records.append(
                _train_and_eval_ridge_score(
                    datasets["score_inn1"],
                    TEST_SCORE_FEATURES,
                    fg,
                    gender,
                    supp_fmts,
                    supp_comps,
                    provenance,
                    db_path,
                    models_dir,
                    registry_json_path,
                )
            )
            all_records.append(
                _train_and_eval_test_3class(
                    datasets["test_outcome"],
                    provenance,
                    db_path,
                    models_dir,
                    registry_json_path,
                )
            )
        else:
            all_records.append(
                _train_and_eval_ridge_score(
                    datasets["score_inn1"],
                    LIMITED_SCORE_FEATURES,
                    fg,
                    gender,
                    supp_fmts,
                    supp_comps,
                    provenance,
                    db_path,
                    models_dir,
                    registry_json_path,
                )
            )
            all_records.append(
                _train_and_eval_binary(
                    datasets["chase_win"],
                    "target_chase_won",
                    "chase_win",
                    f"{fg} ({gender}) 2nd-Innings Chase Win Probability Predictor",
                    LIMITED_CHASE_FEATURES,
                    fg,
                    gender,
                    supp_fmts,
                    supp_comps,
                    provenance,
                    db_path,
                    models_dir,
                    registry_json_path,
                )
            )
            all_records.append(
                _train_and_eval_binary(
                    datasets["win_prob_inn1"],
                    "target_bat_first_won",
                    "win_prob_inn1",
                    f"{fg} ({gender}) 1st-Innings Live Win Probability Predictor",
                    LIMITED_INN1_WIN_FEATURES,
                    fg,
                    gender,
                    supp_fmts,
                    supp_comps,
                    provenance,
                    db_path,
                    models_dir,
                    registry_json_path,
                )
            )
        del datasets
        gc.collect()

    # Explicitly record Women's Test as insufficient_data (24 matches total across 2003-2026)
    insufficient_record = {
        "model_id": "test_fc_female_insufficient_v1",
        "model_name": "Test_FC (female) Predictive Model Placeholder",
        "model_version": "1.0.0",
        "task_type": "test_outcome_3class",
        "format_group": "Test_FC",
        "gender": "female",
        "supported_formats": ["Test"],
        "supported_competitions": "Women's Test (24 total matches in dataset; insufficient for ML)",
        "training_date_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_provenance": provenance,
        "feature_list": [],
        "train_period": "2003-02-22 to 2023-12-31 (18 matches)",
        "val_period": "2024 (3 matches)",
        "test_period": "2025-2026 (3 matches)",
        "evaluation_metrics": {"reason": "Only 24 total Women's Test matches exist across 2003-2026."},
        "baseline_metrics": {},
        "status": "insufficient_data",
        "is_active": False,
        "limitations": (
            "Training data volume (24 Women's Test matches; 3 val, 3 test) is statistically insufficient "
            "for reliable out-of-sample ML generalization. Historical descriptive analytics remain supported."
        ),
        "artifact_path": None,
    }
    register_model_run(insufficient_record, db_path=db_path, registry_json_path=registry_json_path)
    all_records.append(insufficient_record)

    _build_priors_snapshot(models_dir=models_dir)
    return all_records


if __name__ == "__main__":
    results = run_all_cohorts_training_and_backtest()
    for rec in results:
        print(
            f"{rec['model_id']}: status={rec['status']} | "
            f"val={rec['evaluation_metrics'].get('val', rec['evaluation_metrics'])} | "
            f"test={rec['evaluation_metrics'].get('test', {})}"
        )
