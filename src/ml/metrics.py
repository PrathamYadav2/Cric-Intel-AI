"""Evaluation metrics and probability calibration diagnostics for regression, binary, and 3-class models."""

from __future__ import annotations

from typing import Optional

import numpy as np


def regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    lower_q25: Optional[np.ndarray] = None,
    upper_q75: Optional[np.ndarray] = None,
) -> dict[str, float]:
    """Compute MAE, RMSE, R2, within-10/15-runs hit rates, and optional 50% interval coverage."""
    yt = np.asarray(y_true, dtype="float64")
    yp = np.asarray(y_pred, dtype="float64")
    err = yt - yp
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err**2)))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    r2 = float(1.0 - (np.sum(err**2) / ss_tot)) if ss_tot > 0 else 0.0
    out: dict[str, float] = {
        "n_samples": int(len(yt)),
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "r2": round(r2, 4),
        "within_10_pct": round(float(np.mean(np.abs(err) <= 10.0) * 100.0), 2),
        "within_15_pct": round(float(np.mean(np.abs(err) <= 15.0) * 100.0), 2),
    }
    if lower_q25 is not None and upper_q75 is not None:
        lo = np.asarray(lower_q25, dtype="float64")
        hi = np.asarray(upper_q75, dtype="float64")
        out["interval_50_coverage"] = round(float(np.mean((yt >= lo) & (yt <= hi)) * 100.0), 2)
    return out


def compute_roc_auc(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """Compute exact ROC-AUC via Mann-Whitney rank statistic without external dependencies."""
    yt = np.asarray(y_true, dtype="int32")
    yp = np.asarray(y_prob, dtype="float64")
    pos = yt == 1
    n_pos = int(np.sum(pos))
    n_neg = int(len(yt) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return 0.5

    order = np.argsort(yp, kind="mergesort")
    sorted_p = yp[order]
    sorted_y = yt[order]

    # Assign average ranks to tied probabilities
    n = len(sorted_p)
    ranks = np.empty(n, dtype="float64")
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_p[j] == sorted_p[i]:
            j += 1
        avg_rank = 0.5 * ((i + 1) + j)
        ranks[i:j] = avg_rank
        i = j

    pos_rank_sum = float(np.sum(ranks[sorted_y == 1]))
    auc = (pos_rank_sum - (n_pos * (n_pos + 1) / 2.0)) / float(n_pos * n_neg)
    return float(auc)


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> tuple[float, list[dict[str, float]]]:
    """Compute 10-bin Expected Calibration Error and per-bin reliability statistics."""
    yt = np.asarray(y_true, dtype="float64")
    yp = np.clip(np.asarray(y_prob, dtype="float64"), 0.0, 1.0)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins_out: list[dict[str, float]] = []
    n = len(yt)
    for idx in range(n_bins):
        lo, hi = edges[idx], edges[idx + 1]
        if idx == n_bins - 1:
            mask = (yp >= lo) & (yp <= hi)
        else:
            mask = (yp >= lo) & (yp < hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        conf = float(np.mean(yp[mask]))
        acc = float(np.mean(yt[mask]))
        ece += (cnt / max(n, 1)) * abs(acc - conf)
        bins_out.append({
            "bin_low": round(float(lo), 2),
            "bin_high": round(float(hi), 2),
            "count": cnt,
            "mean_pred": round(conf, 4),
            "empirical_rate": round(acc, 4),
        })
    return float(ece), bins_out


def binary_classification_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10,
) -> dict[str, object]:
    """Compute Brier score, Log Loss, ROC-AUC, Accuracy, and ECE for binary probability predictions."""
    yt = np.asarray(y_true, dtype="float64")
    yp = np.clip(np.asarray(y_prob, dtype="float64"), 1e-6, 1.0 - 1e-6)
    brier = float(np.mean((yp - yt) ** 2))
    logloss = float(-np.mean(yt * np.log(yp) + (1.0 - yt) * np.log(1.0 - yp)))
    acc = float(np.mean((yp >= 0.5).astype("float64") == yt))
    auc = compute_roc_auc(yt, yp)
    ece, bins = compute_ece(yt, yp, n_bins=n_bins)
    return {
        "n_samples": int(len(yt)),
        "base_rate": round(float(np.mean(yt)), 4),
        "brier_score": round(brier, 5),
        "log_loss": round(logloss, 5),
        "roc_auc": round(auc, 4),
        "accuracy": round(acc, 4),
        "ece": round(ece, 5),
        "calibration_bins": bins,
    }


def multiclass_classification_metrics(
    y_true: np.ndarray,
    y_prob_matrix: np.ndarray,
    class_names: tuple[str, ...] = ("team1_win", "team2_win", "draw"),
) -> dict[str, object]:
    """Compute multi-class Brier score, Log Loss, Accuracy, and per-class ECE (for Test 3-class)."""
    yt = np.asarray(y_true, dtype="int32")
    yp = np.clip(np.asarray(y_prob_matrix, dtype="float64"), 1e-6, 1.0)
    yp = yp / np.sum(yp, axis=1, keepdims=True)
    n, k = yp.shape
    onehot = np.zeros((n, k), dtype="float64")
    onehot[np.arange(n), yt] = 1.0

    brier = float(np.mean(np.sum((yp - onehot) ** 2, axis=1)))
    logloss = float(-np.mean(np.log(yp[np.arange(n), yt])))
    acc = float(np.mean(np.argmax(yp, axis=1) == yt))

    per_class: dict[str, dict[str, float]] = {}
    for idx, cname in enumerate(class_names):
        y_bin = (yt == idx).astype("float64")
        c_ece, _ = compute_ece(y_bin, yp[:, idx], n_bins=10)
        per_class[cname] = {
            "base_rate": round(float(np.mean(y_bin)), 4),
            "brier": round(float(np.mean((yp[:, idx] - y_bin) ** 2)), 5),
            "auc": round(compute_roc_auc(y_bin, yp[:, idx]), 4),
            "ece": round(c_ece, 5),
        }

    return {
        "n_samples": int(n),
        "brier_score": round(brier, 5),
        "log_loss": round(logloss, 5),
        "accuracy": round(acc, 4),
        "per_class": per_class,
    }
