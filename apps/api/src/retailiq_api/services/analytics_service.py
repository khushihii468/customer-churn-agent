from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path

from retailiq_api.core.config import get_settings


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _read_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


class AnalyticsService:
    def __init__(self) -> None:
        data_root = get_settings().app_data_root_path
        self._customer_features_path = data_root / "data/processed/features/sample_check/customer_churn_features.csv"
        self._product_features_path = data_root / "data/processed/features/sample_check/product_demand_features.csv"
        self._pricing_recommendations_path = data_root / "ml/inference/pricing_output/pricing_recommendations.csv"
        self._pricing_summary_path = data_root / "ml/inference/pricing_output/pricing_summary.json"
        self._churn_evaluation_path = data_root / "ml/evaluation/churn_model/evaluation_summary.json"
        self._demand_training_summary_path = data_root / "ml/artifacts/demand_model/training_summary.json"
        self._customer_explanations_path = data_root / "ml/explainability/output/customer_churn_explanations.json"
        self._product_explanations_path = data_root / "ml/explainability/output/product_demand_explanations.json"

    def _ensure_exists(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"Required analytics artifact is missing: {path}")

    @lru_cache(maxsize=1)
    def get_customer_features(self) -> dict[int, dict[str, str]]:
        self._ensure_exists(self._customer_features_path)
        return {
            int(row["customer_id"]): row
            for row in _read_csv(self._customer_features_path)
        }

    @lru_cache(maxsize=1)
    def get_pricing_recommendations(self) -> list[dict[str, str]]:
        self._ensure_exists(self._pricing_recommendations_path)
        return _read_csv(self._pricing_recommendations_path)

    @lru_cache(maxsize=1)
    def get_pricing_summary(self) -> dict[str, object]:
        self._ensure_exists(self._pricing_summary_path)
        return _read_json(self._pricing_summary_path)

    @lru_cache(maxsize=1)
    def get_churn_evaluation_summary(self) -> dict[str, object]:
        self._ensure_exists(self._churn_evaluation_path)
        return _read_json(self._churn_evaluation_path)

    @lru_cache(maxsize=1)
    def get_demand_training_summary(self) -> dict[str, object]:
        self._ensure_exists(self._demand_training_summary_path)
        return _read_json(self._demand_training_summary_path)

    @lru_cache(maxsize=1)
    def get_customer_explanations(self) -> dict[str, object]:
        self._ensure_exists(self._customer_explanations_path)
        return _read_json(self._customer_explanations_path)

    @lru_cache(maxsize=1)
    def get_product_explanations(self) -> dict[str, object]:
        self._ensure_exists(self._product_explanations_path)
        return _read_json(self._product_explanations_path)

    def get_customer_risk(self, customer_id: int) -> dict[str, object] | None:
        features = self.get_customer_features().get(customer_id)
        if features is None:
            return None

        pricing_rows = [
            row for row in self.get_pricing_recommendations() if int(row["customer_id"]) == customer_id
        ]
        if not pricing_rows:
            return None

        churn_probability = max(float(row["churn_probability"]) for row in pricing_rows)
        inactivity_days = int(features["inactivity_days"])
        cart_abandonment_rate = float(features["cart_abandonment_rate_last_30d"])
        discount_dependency_ratio = float(features["discount_dependency_ratio_last_30d"])
        explanation = self.get_customer_explanations().get(str(customer_id))
        reasons = []
        if explanation is not None:
            for factor in explanation["top_factors"]:
                reasons.append(
                    {
                        "label": factor["label"],
                        "value": factor["feature_value"],
                        "feature": factor["feature"],
                        "direction": factor["direction"],
                        "impact_score": factor["impact_score"],
                    }
                )
        else:
            reasons.append({"label": "Inactivity days", "value": inactivity_days})

        if churn_probability >= 0.75:
            risk_level = "high"
        elif churn_probability >= 0.45:
            risk_level = "medium"
        else:
            risk_level = "low"

        recommended_actions = []
        if inactivity_days >= 14:
            recommended_actions.append("Send a win-back campaign")
        if discount_dependency_ratio >= 0.1:
            recommended_actions.append("Test a targeted retention offer")
        if cart_abandonment_rate >= 0.4:
            recommended_actions.append("Reduce checkout friction for this segment")
        if not recommended_actions:
            recommended_actions.append("Monitor without immediate discounting")

        return {
            "customer_id": customer_id,
            "churn_probability": round(churn_probability, 6),
            "risk_level": risk_level,
            "top_reasons": reasons[:4],
            "recommended_actions": recommended_actions,
        }

    def get_pricing_recommendation(
        self,
        customer_id: int,
        product_id: int,
    ) -> dict[str, object] | None:
        for row in self.get_pricing_recommendations():
            if int(row["customer_id"]) == customer_id and int(row["product_id"]) == product_id:
                return {
                    "customer_id": customer_id,
                    "product_id": product_id,
                    "category_id": int(row["category_id"]),
                    "churn_probability": float(row["churn_probability"]),
                    "predicted_units_next_7d": float(row["predicted_units_next_7d"]),
                    "available_inventory_units": int(row["available_inventory_units"]),
                    "inventory_cover_days": float(row["inventory_cover_days"]),
                    "base_price": float(row["base_price"]),
                    "avg_competitor_price": float(row["avg_competitor_price"]),
                    "competitor_gap_pct": float(row["competitor_gap_pct"]),
                    "recommended_discount_pct": float(row["recommended_discount_pct"]),
                    "recommended_price": float(row["recommended_price"]),
                    "reasons": [reason for reason in [row["reason_1"], row["reason_2"], row["reason_3"]] if reason],
                    "demand_explanations": self.get_product_explanations()
                    .get(str(product_id), {})
                    .get("top_factors", [])[:3],
                }
        return None

    def list_pricing_recommendations(
        self,
        customer_id: int | None = None,
        limit: int = 20,
    ) -> list[dict[str, object]]:
        rows = self.get_pricing_recommendations()
        if customer_id is not None:
            rows = [row for row in rows if int(row["customer_id"]) == customer_id]

        recommendations = [
            {
                "customer_id": int(row["customer_id"]),
                "product_id": int(row["product_id"]),
                "category_id": int(row["category_id"]),
                "churn_probability": float(row["churn_probability"]),
                "predicted_units_next_7d": float(row["predicted_units_next_7d"]),
                "available_inventory_units": int(row["available_inventory_units"]),
                "inventory_cover_days": float(row["inventory_cover_days"]),
                "base_price": float(row["base_price"]),
                "avg_competitor_price": float(row["avg_competitor_price"]),
                "competitor_gap_pct": float(row["competitor_gap_pct"]),
                "recommended_discount_pct": float(row["recommended_discount_pct"]),
                "recommended_price": float(row["recommended_price"]),
                "reasons": [reason for reason in [row["reason_1"], row["reason_2"], row["reason_3"]] if reason],
                "demand_explanations": self.get_product_explanations()
                .get(row["product_id"], {})
                .get("top_factors", [])[:3],
            }
            for row in rows[:limit]
        ]
        return recommendations

    def get_product_demand_explanation(self, product_id: int) -> dict[str, object] | None:
        explanation = self.get_product_explanations().get(str(product_id))
        if explanation is None:
            return None
        return explanation

    def get_dashboard_summary(self) -> dict[str, object]:
        churn_eval = self.get_churn_evaluation_summary()
        demand_training = self.get_demand_training_summary()
        pricing_rows = self.get_pricing_recommendations()

        customer_risks = [
            self.get_customer_risk(customer_id)
            for customer_id in sorted(self.get_customer_features().keys())
        ]
        customer_risks = [risk for risk in customer_risks if risk is not None]
        customer_risks.sort(key=lambda item: float(item["churn_probability"]), reverse=True)

        pricing_rows_sorted = sorted(
            pricing_rows,
            key=lambda row: (
                -float(row["recommended_discount_pct"]),
                -float(row["churn_probability"]),
            ),
        )

        return {
            "metrics": [
                {"label": "churn_accuracy", "value": churn_eval["metrics"]["accuracy"]},
                {"label": "churn_roc_auc", "value": churn_eval["metrics"]["roc_auc"]},
                {"label": "demand_test_rmse", "value": demand_training["training_metrics"]["test_rmse"]},
                {"label": "pricing_recommendations", "value": len(pricing_rows)},
            ],
            "top_at_risk_customers": [
                {
                    "customer_id": item["customer_id"],
                    "churn_probability": item["churn_probability"],
                    "risk_level": item["risk_level"],
                }
                for item in customer_risks[:5]
            ],
            "top_pricing_opportunities": [
                {
                    "customer_id": int(row["customer_id"]),
                    "product_id": int(row["product_id"]),
                    "recommended_discount_pct": float(row["recommended_discount_pct"]),
                    "recommended_price": float(row["recommended_price"]),
                    "churn_probability": float(row["churn_probability"]),
                }
                for row in pricing_rows_sorted[:5]
            ],
        }


@lru_cache(maxsize=1)
def get_analytics_service() -> AnalyticsService:
    return AnalyticsService()
