"""Explain positive-class churn probabilities from the fitted RFM pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd
import shap
from scipy.special import expit
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


SHAP_TOLERANCE = 1e-6


def explain_predictions(
    pipeline: Pipeline, features: pd.DataFrame, training_reference: pd.DataFrame
) -> tuple[pd.DataFrame, dict]:
    classifier = pipeline.named_steps["classifier"]
    inputs = pipeline[:-1].transform(features)

    if isinstance(classifier, LogisticRegression):
        reference = pipeline[:-1].transform(training_reference)
        explainer = shap.LinearExplainer(classifier, shap.maskers.Independent(reference))
        explanation = explainer(inputs)
        contributions = explanation.values
        base = explanation.base_values
        reconstructed = expit(base + contributions.sum(axis=1))
        space = "log_odds"
    else:
        # Tree path counts in the fitted model give a reference from training data.
        explainer = shap.TreeExplainer(classifier, feature_perturbation="tree_path_dependent")
        explanation = explainer(inputs)
        if isinstance(classifier, RandomForestClassifier):
            positive = list(classifier.classes_).index(1)
            contributions = explanation.values[:, :, positive]
            base = explanation.base_values[:, positive]
            reconstructed = base + contributions.sum(axis=1)
            space = "probability"
        else:
            # XGBoost's binary logistic objective returns a log-odds margin to TreeSHAP.
            contributions = explanation.values
            base = explanation.base_values
            reconstructed = expit(base + contributions.sum(axis=1))
            space = "log_odds"

    probabilities = pipeline.predict_proba(features)[:, 1]
    errors = np.abs(reconstructed - probabilities)
    if not np.isfinite(errors).all() or errors.max() > SHAP_TOLERANCE:
        raise ValueError("SHAP values failed to reconstruct the positive-class predictions.")

    result = pd.DataFrame(contributions, columns=[f"shap_{column}" for column in features.columns])
    result.insert(0, "shap_base_value", base)
    result["shap_reconstructed_probability"] = reconstructed
    return result, {
        "output_space": space,
        "verified_rows": len(result),
        "max_absolute_probability_error": float(errors.max()),
        "absolute_tolerance": SHAP_TOLERANCE,
    }
