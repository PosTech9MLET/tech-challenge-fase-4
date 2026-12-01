"""Compara as predições antes e depois do Data Drift."""

import pandas as pd
from sklearn.pipeline import Pipeline

from src.features.build import ID_COLUMN, TARGET
from src.models.baseline import score


def _validate_threshold(threshold: float) -> None:
    if not 0 < threshold < 1:
        raise ValueError("O threshold deve estar entre 0 e 1.")


def _validate_dataset(name: str, data: pd.DataFrame) -> None:
    if data.empty:
        raise ValueError(f"{name} não pode estar vazio.")

    if ID_COLUMN not in data.columns:
        raise ValueError(f"{ID_COLUMN} ausente em {name}.")

    if data[ID_COLUMN].isna().any() or not data[ID_COLUMN].is_unique:
        raise ValueError(f"IDs inválidos ou duplicados em {name}.")


def _validate_matching_ids(
    production: pd.DataFrame,
    drifted: pd.DataFrame,
) -> None:
    if set(production[ID_COLUMN]) != set(drifted[ID_COLUMN]):
        raise ValueError("As duas bases devem conter os mesmos clientes.")


def _predict_scores(
    data: pd.DataFrame,
    model: Pipeline,
    column: str,
) -> pd.DataFrame:
    features = data.drop(columns=[TARGET], errors="ignore")
    probabilities = score(features, model=model)

    return pd.DataFrame(
        {
            ID_COLUMN: data[ID_COLUMN].to_numpy(),
            column: probabilities.to_numpy(),
        }
    )


def _build_summary(
    comparison: pd.DataFrame,
    threshold: float,
    before_positive: pd.Series,
    after_positive: pd.Series,
) -> dict[str, float | int]:
    crossed_threshold = comparison["crossed_threshold"]

    return {
        "records": len(comparison),
        "threshold": float(threshold),
        "mean_score_before": float(comparison["score_before"].mean()),
        "mean_score_after": float(comparison["score_after"].mean()),
        "mean_absolute_change": float(comparison["score_delta"].abs().mean()),
        "share_above_threshold_before": float(before_positive.mean()),
        "share_above_threshold_after": float(after_positive.mean()),
        "changed_decisions": int(crossed_threshold.sum()),
        "changed_decisions_pct": float(crossed_threshold.mean() * 100),
    }


def compare_prediction_scores(
    production: pd.DataFrame,
    drifted: pd.DataFrame,
    model: Pipeline,
    threshold: float,
) -> tuple[pd.DataFrame, dict[str, float | int]]:
    """Compara scores dos mesmos clientes, alinhados pelo ID."""
    _validate_threshold(threshold)

    for name, data in (
        ("production", production),
        ("drifted", drifted),
    ):
        _validate_dataset(name, data)

    _validate_matching_ids(production, drifted)

    before = _predict_scores(production, model, "score_before")
    after = _predict_scores(drifted, model, "score_after")

    comparison = before.merge(
        after,
        on=ID_COLUMN,
        how="inner",
        validate="one_to_one",
    )

    comparison["score_delta"] = comparison["score_after"] - comparison["score_before"]

    before_positive = comparison["score_before"] >= threshold
    after_positive = comparison["score_after"] >= threshold

    comparison["crossed_threshold"] = before_positive != after_positive

    summary = _build_summary(
        comparison,
        threshold,
        before_positive,
        after_positive,
    )

    return comparison, summary
