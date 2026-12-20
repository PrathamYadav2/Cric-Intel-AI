"""CPU-friendly pure-NumPy predictive models (Ridge, Calibrated Logistic, Softmax) & baselines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


def _sigmoid(z: np.ndarray) -> np.ndarray:
    zc = np.clip(z, -35.0, 35.0)
    return 1.0 / (1.0 + np.exp(-zc))


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exp_v = np.exp(np.clip(shifted, -35.0, 35.0))
    return exp_v / np.sum(exp_v, axis=1, keepdims=True)


def _fit_imputer_scaler(X_df: pd.DataFrame, feature_names: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Learn column medians, means, and stds strictly from training data."""
    arr = X_df[list(feature_names)].to_numpy(dtype="float64")
    medians = np.nanmedian(arr, axis=0)
    medians = np.where(np.isnan(medians), 0.0, medians)
    filled = np.where(np.isnan(arr), medians, arr)
    means = np.mean(filled, axis=0)
    stds = np.std(filled, axis=0)
    stds = np.where(stds < 1e-8, 1.0, stds)
    return medians, means, stds


def _transform_features(
    X_df: pd.DataFrame,
    feature_names: tuple[str, ...],
    medians: np.ndarray,
    means: np.ndarray,
    stds: np.ndarray,
) -> np.ndarray:
    arr = X_df[list(feature_names)].to_numpy(dtype="float64")
    filled = np.where(np.isnan(arr), medians, arr)
    return (filled - means) / stds


@dataclass
class StandardizedRidgeRegressor:
    """Closed-form Ridge Regression with train-learned standardization and empirical intervals."""

    feature_names: tuple[str, ...]
    alpha: float
    medians: np.ndarray
    means: np.ndarray
    stds: np.ndarray
    weights: np.ndarray
    intercept: float
    residual_q25: float = -15.0
    residual_q75: float = 15.0

    @classmethod
    def fit(
        cls,
        X_train: pd.DataFrame,
        y_train: np.ndarray,
        feature_names: tuple[str, ...],
        alpha: float = 100.0,
    ) -> "StandardizedRidgeRegressor":
        medians, means, stds = _fit_imputer_scaler(X_train, feature_names)
        Xs = _transform_features(X_train, feature_names, medians, means, stds)
        y = np.asarray(y_train, dtype="float64")
        y_mean = float(np.mean(y))
        yc = y - y_mean
        p = Xs.shape[1]
        gram = Xs.T @ Xs + alpha * np.eye(p, dtype="float64")
        rhs = Xs.T @ yc
        weights = np.linalg.solve(gram, rhs)
        return cls(
            feature_names=feature_names,
            alpha=float(alpha),
            medians=medians,
            means=means,
            stds=stds,
            weights=weights,
            intercept=y_mean,
        )

    def predict(self, X_df: pd.DataFrame) -> np.ndarray:
        Xs = _transform_features(X_df, self.feature_names, self.medians, self.means, self.stds)
        return Xs @ self.weights + self.intercept

    def calibrate_intervals(self, X_val: pd.DataFrame, y_val: np.ndarray) -> None:
        preds = self.predict(X_val)
        res = np.asarray(y_val, dtype="float64") - preds
        self.residual_q25 = float(np.percentile(res, 25))
        self.residual_q75 = float(np.percentile(res, 75))

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_class": "StandardizedRidgeRegressor",
            "feature_names": list(self.feature_names),
            "alpha": self.alpha,
            "medians": self.medians.tolist(),
            "means": self.means.tolist(),
            "stds": self.stds.tolist(),
            "weights": self.weights.tolist(),
            "intercept": self.intercept,
            "residual_q25": self.residual_q25,
            "residual_q75": self.residual_q75,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "StandardizedRidgeRegressor":
        return cls(
            feature_names=tuple(payload["feature_names"]),
            alpha=float(payload["alpha"]),
            medians=np.asarray(payload["medians"], dtype="float64"),
            means=np.asarray(payload["means"], dtype="float64"),
            stds=np.asarray(payload["stds"], dtype="float64"),
            weights=np.asarray(payload["weights"], dtype="float64"),
            intercept=float(payload["intercept"]),
            residual_q25=float(payload["residual_q25"]),
            residual_q75=float(payload["residual_q75"]),
        )


@dataclass
class CalibratedLogisticClassifier:
    """L2-regularized Logistic Regression fit via Newton-IRLS + Platt calibration on validation."""

    feature_names: tuple[str, ...]
    l2_reg: float
    medians: np.ndarray
    means: np.ndarray
    stds: np.ndarray
    weights: np.ndarray
    bias: float
    platt_scale: float = 1.0
    platt_shift: float = 0.0

    @classmethod
    def fit(
        cls,
        X_train: pd.DataFrame,
        y_train: np.ndarray,
        feature_names: tuple[str, ...],
        l2_reg: float = 50.0,
        max_iter: int = 25,
        sample_weights: np.ndarray | None = None,
    ) -> "CalibratedLogisticClassifier":
        medians, means, stds = _fit_imputer_scaler(X_train, feature_names)
        Xs = _transform_features(X_train, feature_names, medians, means, stds)
        y = np.asarray(y_train, dtype="float64")
        n, p = Xs.shape
        sw = np.ones(n, dtype="float64") if sample_weights is None else np.asarray(sample_weights, dtype="float64")

        # Augment with intercept column (unpenalized)
        Xa = np.column_stack([Xs, np.ones(n, dtype="float64")])
        theta = np.zeros(p + 1, dtype="float64")
        reg_diag = np.diag([l2_reg] * p + [0.0])

        for _ in range(max_iter):
            logits = Xa @ theta
            probs = _sigmoid(logits)
            w_diag = sw * np.maximum(probs * (1.0 - probs), 1e-6)
            grad = Xa.T @ (sw * (probs - y)) + reg_diag @ theta
            hess = (Xa.T * w_diag) @ Xa + reg_diag + 1e-6 * np.eye(p + 1)
            step = np.linalg.solve(hess, grad)
            theta -= step
            if float(np.max(np.abs(step))) < 1e-5:
                break

        return cls(
            feature_names=feature_names,
            l2_reg=float(l2_reg),
            medians=medians,
            means=means,
            stds=stds,
            weights=theta[:-1],
            bias=float(theta[-1]),
        )

    def raw_logits(self, X_df: pd.DataFrame) -> np.ndarray:
        Xs = _transform_features(X_df, self.feature_names, self.medians, self.means, self.stds)
        return Xs @ self.weights + self.bias

    def fit_platt_calibration(self, X_val: pd.DataFrame, y_val: np.ndarray) -> None:
        """Fit 1D Platt scaling `sigmoid(a * logit + b)` strictly on validation predictions."""
        logits = self.raw_logits(X_val)
        y = np.asarray(y_val, dtype="float64")
        # 2-parameter Newton fit with tiny L2 guard
        a, b = 1.0, 0.0
        for _ in range(20):
            z = a * logits + b
            p = _sigmoid(z)
            w = np.maximum(p * (1.0 - p), 1e-6)
            g0 = float(np.sum((p - y) * logits)) + 1e-4 * (a - 1.0)
            g1 = float(np.sum(p - y)) + 1e-4 * b
            h00 = float(np.sum(w * logits * logits)) + 1e-4
            h01 = float(np.sum(w * logits))
            h11 = float(np.sum(w)) + 1e-4
            det = h00 * h11 - h01 * h01
            if abs(det) < 1e-12:
                break
            da = (h11 * g0 - h01 * g1) / det
            db = (-h01 * g0 + h00 * g1) / det
            a -= da
            b -= db
            if max(abs(da), abs(db)) < 1e-6:
                break
        if a > 0.1:  # Guard against degenerate negative slope on tiny cohorts
            self.platt_scale = float(a)
            self.platt_shift = float(b)

    def predict_proba(self, X_df: pd.DataFrame) -> np.ndarray:
        logits = self.raw_logits(X_df)
        return _sigmoid(self.platt_scale * logits + self.platt_shift)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_class": "CalibratedLogisticClassifier",
            "feature_names": list(self.feature_names),
            "l2_reg": self.l2_reg,
            "medians": self.medians.tolist(),
            "means": self.means.tolist(),
            "stds": self.stds.tolist(),
            "weights": self.weights.tolist(),
            "bias": self.bias,
            "platt_scale": self.platt_scale,
            "platt_shift": self.platt_shift,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "CalibratedLogisticClassifier":
        return cls(
            feature_names=tuple(payload["feature_names"]),
            l2_reg=float(payload["l2_reg"]),
            medians=np.asarray(payload["medians"], dtype="float64"),
            means=np.asarray(payload["means"], dtype="float64"),
            stds=np.asarray(payload["stds"], dtype="float64"),
            weights=np.asarray(payload["weights"], dtype="float64"),
            bias=float(payload["bias"]),
            platt_scale=float(payload["platt_scale"]),
            platt_shift=float(payload["platt_shift"]),
        )


@dataclass
class MultinomialSoftmaxClassifier:
    """L2-regularized 3-class Softmax Logistic Regression for Test `[team1_win, team2_win, draw]`."""

    feature_names: tuple[str, ...]
    class_names: tuple[str, ...]
    l2_reg: float
    medians: np.ndarray
    means: np.ndarray
    stds: np.ndarray
    weights: np.ndarray  # shape (p, k)
    bias: np.ndarray     # shape (k,)
    temperature: float = 1.0

    @classmethod
    def fit(
        cls,
        X_train: pd.DataFrame,
        y_train: np.ndarray,
        feature_names: tuple[str, ...],
        class_names: tuple[str, ...] = ("team1_win", "team2_win", "draw"),
        l2_reg: float = 100.0,
        max_iter: int = 350,
    ) -> "MultinomialSoftmaxClassifier":
        medians, means, stds = _fit_imputer_scaler(X_train, feature_names)
        Xs = _transform_features(X_train, feature_names, medians, means, stds)
        y = np.asarray(y_train, dtype="int32")
        n, p = Xs.shape
        k = len(class_names)
        onehot = np.zeros((n, k), dtype="float64")
        onehot[np.arange(n), y] = 1.0

        W = np.zeros((p, k), dtype="float64")
        b = np.zeros(k, dtype="float64")

        # Scaled gradient descent with Nesterov momentum
        vW = np.zeros_like(W)
        vb = np.zeros_like(b)
        lr = 0.25
        mu = 0.85
        inv_n = 1.0 / max(n, 1)
        reg_scaled = l2_reg * inv_n

        for _ in range(max_iter):
            W_look = W + mu * vW
            b_look = b + mu * vb
            logits = Xs @ W_look + b_look
            probs = _softmax(logits)
            diff = probs - onehot
            grad_W = (Xs.T @ diff) * inv_n + reg_scaled * W_look
            grad_b = np.mean(diff, axis=0)

            vW = mu * vW - lr * grad_W
            vb = mu * vb - lr * grad_b
            W += vW
            b += vb

            if float(np.max(np.abs(grad_W))) < 1e-4 and float(np.max(np.abs(grad_b))) < 1e-4:
                break

        return cls(
            feature_names=feature_names,
            class_names=class_names,
            l2_reg=float(l2_reg),
            medians=medians,
            means=means,
            stds=stds,
            weights=W,
            bias=b,
        )

    def raw_logits(self, X_df: pd.DataFrame) -> np.ndarray:
        Xs = _transform_features(X_df, self.feature_names, self.medians, self.means, self.stds)
        return Xs @ self.weights + self.bias

    def fit_temperature_scaling(self, X_val: pd.DataFrame, y_val: np.ndarray) -> None:
        """Grid-search scalar temperature `T` minimizing validation log-loss."""
        logits = self.raw_logits(X_val)
        yt = np.asarray(y_val, dtype="int32")
        best_t = 1.0
        best_loss = float("inf")
        n = len(yt)
        for temp in np.linspace(0.6, 2.2, 33):
            probs = np.clip(_softmax(logits / float(temp)), 1e-6, 1.0)
            loss = float(-np.mean(np.log(probs[np.arange(n), yt])))
            if loss < best_loss:
                best_loss = loss
                best_t = float(temp)
        self.temperature = best_t

    def predict_proba(self, X_df: pd.DataFrame) -> np.ndarray:
        return _softmax(self.raw_logits(X_df) / max(self.temperature, 0.1))

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_class": "MultinomialSoftmaxClassifier",
            "feature_names": list(self.feature_names),
            "class_names": list(self.class_names),
            "l2_reg": self.l2_reg,
            "medians": self.medians.tolist(),
            "means": self.means.tolist(),
            "stds": self.stds.tolist(),
            "weights": self.weights.tolist(),
            "bias": self.bias.tolist(),
            "temperature": self.temperature,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "MultinomialSoftmaxClassifier":
        return cls(
            feature_names=tuple(payload["feature_names"]),
            class_names=tuple(payload["class_names"]),
            l2_reg=float(payload["l2_reg"]),
            medians=np.asarray(payload["medians"], dtype="float64"),
            means=np.asarray(payload["means"], dtype="float64"),
            stds=np.asarray(payload["stds"], dtype="float64"),
            weights=np.asarray(payload["weights"], dtype="float64"),
            bias=np.asarray(payload["bias"], dtype="float64"),
            temperature=float(payload["temperature"]),
        )
