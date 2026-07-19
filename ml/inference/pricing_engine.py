from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib


@dataclass(frozen=True)
class PricingEngineConfig:
    churn_model_path: Path
    demand_model_path: Path
    customer_features_path: Path
    product_features_path: Path
    products_path: Path
    competitor_prices_path: Path
    inventory_snapshots_path: Path
    output_dir: Path
    min_discount_pct: float = 0.0
    max_discount_pct: float = 15.0


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"No rows to write for {path.name}")

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(value, upper))


def _round_money(value: float) -> float:
    return round(value, 2)


def _latest_rows_by_key(rows: list[dict[str, str]], key_field: str, timestamp_field: str) -> dict[str, dict[str, str]]:
    latest: dict[str, dict[str, str]] = {}
    for row in rows:
        key = row[key_field]
        if key not in latest or row[timestamp_field] > latest[key][timestamp_field]:
            latest[key] = row
    return latest


def generate_pricing_recommendations(config: PricingEngineConfig) -> dict[str, object]:
    churn_artifact = joblib.load(config.churn_model_path)
    demand_artifact = joblib.load(config.demand_model_path)

    customer_rows = _read_csv(config.customer_features_path)
    product_rows = _read_csv(config.product_features_path)
    products = _read_csv(config.products_path)
    competitor_rows = _read_csv(config.competitor_prices_path)
    inventory_rows = _read_csv(config.inventory_snapshots_path)

    churn_feature_columns: list[str] = churn_artifact["feature_columns"]
    demand_feature_columns: list[str] = demand_artifact["feature_columns"]
    churn_pipeline = churn_artifact["pipeline"]
    demand_pipeline = demand_artifact["pipeline"]

    customer_features = [[float(row[column]) for column in churn_feature_columns] for row in customer_rows]
    customer_probabilities = churn_pipeline.predict_proba(customer_features)[:, 1]
    churn_by_customer = {
        row["customer_id"]: float(probability)
        for row, probability in zip(customer_rows, customer_probabilities, strict=False)
    }

    product_features = [[float(row[column]) for column in demand_feature_columns] for row in product_rows]
    product_demands = demand_pipeline.predict(product_features)
    demand_by_product = {
        row["product_id"]: float(prediction)
        for row, prediction in zip(product_rows, product_demands, strict=False)
    }

    latest_inventory = _latest_rows_by_key(inventory_rows, "product_id", "snapshot_ts")
    base_price_by_product = {row["product_id"]: float(row["base_price"]) for row in products}
    category_by_product = {row["product_id"]: row["category_id"] for row in product_rows}

    competitor_by_product: dict[str, list[dict[str, str]]] = {}
    for row in competitor_rows:
        competitor_by_product.setdefault(row["product_id"], []).append(row)

    recommendations: list[dict[str, object]] = []
    for customer in customer_rows:
        customer_id = customer["customer_id"]
        churn_probability = churn_by_customer[customer_id]
        for product in product_rows:
            product_id = product["product_id"]
            base_price = base_price_by_product[product_id]
            predicted_units = max(demand_by_product[product_id], 0.1)
            inventory_snapshot = latest_inventory[product_id]
            on_hand_qty = int(inventory_snapshot["on_hand_qty"])
            reserved_qty = int(inventory_snapshot["reserved_qty"])
            available_inventory = max(on_hand_qty - reserved_qty, 0)
            inventory_cover_days = available_inventory / max(predicted_units, 1.0) * 7

            competitors = competitor_by_product.get(product_id, [])
            competitor_prices = [float(row["competitor_price"]) for row in competitors]
            avg_competitor_price = sum(competitor_prices) / len(competitor_prices) if competitor_prices else base_price
            competitor_gap_pct = ((base_price - avg_competitor_price) / base_price) * 100 if base_price else 0.0

            recommended_discount = 0.0
            reasons: list[str] = []

            if churn_probability >= 0.65:
                recommended_discount += 6.0
                reasons.append("High churn probability")
            elif churn_probability >= 0.45:
                recommended_discount += 3.0
                reasons.append("Elevated churn probability")

            if competitor_gap_pct > 5:
                recommended_discount += 4.0
                reasons.append("Competitor price is materially lower")
            elif competitor_gap_pct > 0:
                recommended_discount += 2.0
                reasons.append("Competitor price is slightly lower")

            if inventory_cover_days > 35:
                recommended_discount += 4.0
                reasons.append("Inventory surplus relative to forecast demand")
            elif inventory_cover_days > 21:
                recommended_discount += 2.0
                reasons.append("Inventory is above target cover")

            if predicted_units >= 10 and inventory_cover_days < 14:
                recommended_discount -= 4.0
                reasons.append("Strong demand with limited inventory")
            elif predicted_units >= 7:
                recommended_discount -= 1.5
                reasons.append("Healthy expected demand")

            recommended_discount = _clamp(recommended_discount, config.min_discount_pct, config.max_discount_pct)
            recommended_price = _round_money(base_price * (1 - (recommended_discount / 100)))

            if not reasons:
                reasons.append("No discount pressure detected")

            recommendations.append(
                {
                    "customer_id": customer_id,
                    "product_id": product_id,
                    "category_id": category_by_product[product_id],
                    "churn_probability": round(churn_probability, 6),
                    "predicted_units_next_7d": round(predicted_units, 4),
                    "available_inventory_units": available_inventory,
                    "inventory_cover_days": round(inventory_cover_days, 4),
                    "base_price": _round_money(base_price),
                    "avg_competitor_price": _round_money(avg_competitor_price),
                    "competitor_gap_pct": round(competitor_gap_pct, 4),
                    "recommended_discount_pct": round(recommended_discount, 4),
                    "recommended_price": recommended_price,
                    "reason_1": reasons[0] if len(reasons) > 0 else "",
                    "reason_2": reasons[1] if len(reasons) > 1 else "",
                    "reason_3": reasons[2] if len(reasons) > 2 else "",
                }
            )

    recommendations.sort(
        key=lambda row: (
            -float(row["recommended_discount_pct"]),
            -float(row["churn_probability"]),
            -float(row["competitor_gap_pct"]),
        )
    )

    config.output_dir.mkdir(parents=True, exist_ok=True)
    output_path = config.output_dir / "pricing_recommendations.csv"
    _write_csv(output_path, recommendations)

    summary = {
        "output_path": str(output_path),
        "config": {
            **asdict(config),
            "churn_model_path": str(config.churn_model_path),
            "demand_model_path": str(config.demand_model_path),
            "customer_features_path": str(config.customer_features_path),
            "product_features_path": str(config.product_features_path),
            "products_path": str(config.products_path),
            "competitor_prices_path": str(config.competitor_prices_path),
            "inventory_snapshots_path": str(config.inventory_snapshots_path),
            "output_dir": str(config.output_dir),
        },
        "row_count": len(recommendations),
        "top_recommendations": recommendations[:5],
    }
    (config.output_dir / "pricing_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _parse_args() -> PricingEngineConfig:
    parser = argparse.ArgumentParser(
        description="Generate pricing recommendations from churn and demand model artifacts.",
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
        "--products-path",
        type=Path,
        default=Path("data/processed/synthetic/sample_check/products.csv"),
    )
    parser.add_argument(
        "--competitor-prices-path",
        type=Path,
        default=Path("data/processed/synthetic/sample_check/competitor_prices.csv"),
    )
    parser.add_argument(
        "--inventory-snapshots-path",
        type=Path,
        default=Path("data/processed/synthetic/sample_check/inventory_snapshots.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ml/inference/pricing_output"),
    )
    parser.add_argument("--min-discount-pct", type=float, default=0.0)
    parser.add_argument("--max-discount-pct", type=float, default=15.0)
    args = parser.parse_args()
    return PricingEngineConfig(
        churn_model_path=args.churn_model_path,
        demand_model_path=args.demand_model_path,
        customer_features_path=args.customer_features_path,
        product_features_path=args.product_features_path,
        products_path=args.products_path,
        competitor_prices_path=args.competitor_prices_path,
        inventory_snapshots_path=args.inventory_snapshots_path,
        output_dir=args.output_dir,
        min_discount_pct=args.min_discount_pct,
        max_discount_pct=args.max_discount_pct,
    )


def main() -> None:
    config = _parse_args()
    summary = generate_pricing_recommendations(config)
    print(
        json.dumps(
            {
                "output_path": summary["output_path"],
                "row_count": summary["row_count"],
                "top_recommendation": summary["top_recommendations"][0] if summary["top_recommendations"] else None,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
