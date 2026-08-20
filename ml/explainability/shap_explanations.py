from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import shap

from ml.training.churn_model import NUMERIC_FEATURE_COLUMNS as CHURN_FEATURE_COLUMNS
from ml.training.demand_model import NUMERIC_FEATURE_COLUMNS as DEMAND_FEATURE_COLUMNS

if not hasattr(np, "bool"):
    np.bool = np.bool_

CHURN_LABELS = {
    "tenure_days": "Customer tenure",
    "inactivity_days": "Inactivity days",
    "orders_last_30d": "Recent order count",
    "orders_last_7d": "Orders last 7d",
    "sessions_last_30d": "Recent session count",
    "sessions_last_7d": "Sessions last 7d",
    "events_last_30d": "Recent event volume",
    "events_last_7d": "Events last 7d",
    "net_revenue_last_30d": "Recent net revenue",
    "net_revenue_last_7d": "Net revenue last 7d",
    "discount_amount_last_30d": "Recent discount amount",
    "average_order_value_last_30d": "Average order value",
    "average_items_per_order_last_30d": "Average items per order",
    "return_rate_last_30d": "Return rate",
    "cart_abandonment_rate_last_30d": "Cart abandonment rate",
    "coupon_engagement_rate_last_30d": "Coupon engagement rate",
    "discount_dependency_ratio_last_30d": "Discount dependency ratio",
    "orders_per_session_last_30d": "Orders per session",
    "revenue_per_session_last_30d": "Revenue per session",
    "events_per_session_last_30d": "Events per session",
    "active_days_last_30d": "Active days last 30d",
}

DEMAND_LABELS = {
    "category_id": "Category",
    "launch_age_days": "Launch age days",
    "units_sold_last_30d": "Units sold last 30d",
    "units_sold_last_14d": "Units sold last 14d",
    "units_sold_last_7d": "Units sold last 7d",
    "orders_with_product_last_30d": "Orders with product last 30d",
    "orders_with_product_last_7d": "Orders with product last 7d",
    "revenue_last_30d": "Revenue last 30d",
    "revenue_last_7d": "Revenue last 7d",
    "average_sold_price_last_30d": "Average sold price",
    "average_discount_pct_last_30d": "Average discount percent",
    "average_margin_last_30d": "Average margin",
    "inventory_on_hand_mean_last_7d": "Inventory on hand",
    "inventory_reserved_mean_last_7d": "Reserved inventory",
    "inventory_on_hand_latest": "Inventory on hand latest",
    "inventory_reserved_latest": "Reserved inventory latest",
    "inventory_reserved_share_last_7d": "Reserved share",
    "stock_to_sales_ratio_last_30d": "Stock to sales ratio",
    "competitor_price_gap_mean_last_7d": "Competitor price gap",
    "competitor_price_gap_latest": "Competitor price gap latest",
    "base_price": "Base price",
    "average_daily_units_last_30d": "Average daily units",
}


@dataclass(frozen=True)
class ExplainabilityConfig:
    churn_model_path: Path
    demand_model_path: Path
    customer_features_path: Path
    product_features_path: Path
    output_dir: Path


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _to_matrix(rows: list[dict[str, str]], columns: list[str]) -> list[list[float]]:
    return [[float(row[column]) for column in columns] for row in rows]


def _normalize_shap_values(shap_values: Any) -> list[list[float]]:
    if hasattr(shap_values, "values"):
        values = shap_values.values
    else:
        values = shap_values

    if isinstance(values, list):
        values = values[-1]
    return values.tolist()


def _compute_explanation_values(explainer: Any, matrix: Any) -> list[list[float]]:
    if callable(explainer):
        return _normalize_shap_values(explainer(matrix))
    if hasattr(explainer, "shap_values"):
        return _normalize_shap_values(explainer.shap_values(matrix))
    raise TypeError("Unsupported SHAP explainer interface.")


def _top_factors(
    feature_names: list[str],
    feature_labels: dict[str, str],
    feature_values: list[float],
    shap_values: list[float],
    positive_direction: str,
    negative_direction: str,
) -> list[dict[str, object]]:
    ranked = sorted(
        zip(feature_names, feature_values, shap_values, strict=False),
        key=lambda item: abs(item[2]),
        reverse=True,
    )
    return [
        {
            "feature": feature_name,
            "label": feature_labels[feature_name],
            "feature_value": round(float(feature_value), 6),
            "shap_value": round(float(shap_value), 6),
            "direction": positive_direction if shap_value >= 0 else negative_direction,
            "impact_score": round(abs(float(shap_value)), 6),
        }
        for feature_name, feature_value, shap_value in ranked[:4]
    ]


def generate_explanations(config: ExplainabilityConfig) -> dict[str, object]:
    churn_artifact = joblib.load(config.churn_model_path)
    demand_artifact = joblib.load(config.demand_model_path)

    customer_rows = _read_csv(config.customer_features_path)
    product_rows = _read_csv(config.product_features_path)

    churn_pipeline = churn_artifact["pipeline"]
    demand_pipeline = demand_artifact["pipeline"]

    customer_matrix = _to_matrix(customer_rows, CHURN_FEATURE_COLUMNS)
    product_matrix = _to_matrix(product_rows, DEMAND_FEATURE_COLUMNS)

    churn_imputer = churn_pipeline.named_steps["imputer"]
    churn_classifier = churn_pipeline.named_steps["classifier"]
    customer_imputed = churn_imputer.transform(customer_matrix)
    if "scaler" in churn_pipeline.named_steps and hasattr(churn_classifier, "coef_"):
        churn_scaler = churn_pipeline.named_steps["scaler"]
        customer_explainer_matrix = churn_scaler.transform(customer_imputed)
        churn_explainer = shap.LinearExplainer(churn_classifier, customer_explainer_matrix)
    else:
        customer_explainer_matrix = customer_imputed
        churn_explainer = shap.TreeExplainer(churn_classifier)
    churn_shap_values = _compute_explanation_values(churn_explainer, customer_explainer_matrix)
    churn_probabilities = churn_pipeline.predict_proba(customer_matrix)[:, 1]

    demand_imputer = demand_pipeline.named_steps["imputer"]
    demand_regressor = demand_pipeline.named_steps["regressor"]
    product_imputed = demand_imputer.transform(product_matrix)
    demand_explainer = shap.TreeExplainer(demand_regressor)
    demand_shap_values = _compute_explanation_values(demand_explainer, product_imputed)
    demand_predictions = demand_pipeline.predict(product_matrix)

    customer_explanations = {
        row["customer_id"]: {
            "customer_id": int(row["customer_id"]),
            "prediction": round(float(probability), 6),
            "top_factors": _top_factors(
                CHURN_FEATURE_COLUMNS,
                CHURN_LABELS,
                customer_values,
                shap_values,
                positive_direction="increases_risk",
                negative_direction="decreases_risk",
            ),
        }
        for row, customer_values, shap_values, probability in zip(
            customer_rows,
            customer_matrix,
            churn_shap_values,
            churn_probabilities,
            strict=False,
        )
    }

    product_explanations = {
        row["product_id"]: {
            "product_id": int(row["product_id"]),
            "prediction": round(float(prediction), 6),
            "top_factors": _top_factors(
                DEMAND_FEATURE_COLUMNS,
                DEMAND_LABELS,
                product_values,
                shap_values,
                positive_direction="increases_demand",
                negative_direction="decreases_demand",
            ),
        }
        for row, product_values, shap_values, prediction in zip(
            product_rows,
            product_matrix,
            demand_shap_values,
            demand_predictions,
            strict=False,
        )
    }

    config.output_dir.mkdir(parents=True, exist_ok=True)
    customer_output_path = config.output_dir / "customer_churn_explanations.json"
    product_output_path = config.output_dir / "product_demand_explanations.json"

    customer_output_path.write_text(json.dumps(customer_explanations, indent=2), encoding="utf-8")
    product_output_path.write_text(json.dumps(product_explanations, indent=2), encoding="utf-8")

    summary = {
        "config": {
            **asdict(config),
            "churn_model_path": str(config.churn_model_path),
            "demand_model_path": str(config.demand_model_path),
            "customer_features_path": str(config.customer_features_path),
            "product_features_path": str(config.product_features_path),
            "output_dir": str(config.output_dir),
        },
        "customer_explanation_count": len(customer_explanations),
        "product_explanation_count": len(product_explanations),
        "customer_output_path": str(customer_output_path),
        "product_output_path": str(product_output_path),
        "shap_version": shap.__version__,
    }
    (config.output_dir / "explainability_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )
    return summary


def _parse_args() -> ExplainabilityConfig:
    parser = argparse.ArgumentParser(
        description="Generate SHAP explanations for the RetailIQ churn and demand models.",
    )
    parser.add_argument(
        "--churn-model-path",
        type=Path,
        default=Path("ml/artifacts/churn_model/churn_model.joblib"),
    )
    parser.add_argument(
        "--demand-model-path",
        type=Path,
        default=Path("ml/artifacts/demand_model/demand_model.joblib"),
    )
    parser.add_argument(
        "--customer-features-path",
        type=Path,
        default=Path("data/processed/features/sample_check/customer_churn_features.csv"),
    )
    parser.add_argument(
        "--product-features-path",
        type=Path,
        default=Path("data/processed/features/sample_check/product_demand_features.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/explainability/output"),
    )
    args = parser.parse_args()
    return ExplainabilityConfig(
        churn_model_path=args.churn_model_path,
        demand_model_path=args.demand_model_path,
        customer_features_path=args.customer_features_path,
        product_features_path=args.product_features_path,
        output_dir=args.output_dir,
    )


def main() -> None:
    config = _parse_args()
    summary = generate_explanations(config)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
