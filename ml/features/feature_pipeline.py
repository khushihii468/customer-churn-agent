from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import mean


@dataclass(frozen=True)
class FeaturePipelineConfig:
    input_dir: Path
    output_dir: Path
    observation_window_days: int = 30
    churn_prediction_window_days: int = 14
    demand_prediction_window_days: int = 7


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


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def _safe_divide(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _money(value: float) -> str:
    return f"{value:.4f}"


def _int_sum(rows: list[dict[str, str]], field: str) -> int:
    return sum(int(row[field]) for row in rows)


def _float_sum(rows: list[dict[str, str]], field: str) -> float:
    return round(sum(float(row[field]) for row in rows), 4)


def build_feature_tables(config: FeaturePipelineConfig) -> dict[str, int]:
    input_dir = config.input_dir
    output_dir = config.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    customers = _read_csv(input_dir / "customers.csv")
    products = _read_csv(input_dir / "products.csv")
    orders = _read_csv(input_dir / "orders.csv")
    order_items = _read_csv(input_dir / "order_items.csv")
    returns = _read_csv(input_dir / "returns.csv")
    sessions = _read_csv(input_dir / "sessions.csv")
    session_events = _read_csv(input_dir / "session_events.csv")
    competitor_prices = _read_csv(input_dir / "competitor_prices.csv")
    inventory_snapshots = _read_csv(input_dir / "inventory_snapshots.csv")
    manifest = json.loads((input_dir / "manifest.json").read_text(encoding="utf-8"))

    anchor_ts = _parse_ts(manifest["generated_at"])
    observation_start = anchor_ts - timedelta(days=config.observation_window_days)
    churn_cutoff = anchor_ts - timedelta(days=config.churn_prediction_window_days)
    future_demand_start = anchor_ts - timedelta(days=config.demand_prediction_window_days)
    last_7d_start = churn_cutoff - timedelta(days=7)
    last_14d_start = future_demand_start - timedelta(days=14)
    demand_last_7d_start = future_demand_start - timedelta(days=7)

    orders_by_id = {row["order_id"]: row for row in orders}
    order_items_by_order: dict[str, list[dict[str, str]]] = defaultdict(list)
    returns_by_order_item: dict[str, list[dict[str, str]]] = defaultdict(list)
    sessions_by_customer: dict[str, list[dict[str, str]]] = defaultdict(list)
    events_by_customer: dict[str, list[dict[str, str]]] = defaultdict(list)
    competitor_by_product: dict[str, list[dict[str, str]]] = defaultdict(list)
    inventory_by_product: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in order_items:
        order_items_by_order[row["order_id"]].append(row)

    for row in returns:
        returns_by_order_item[row["order_item_id"]].append(row)

    for row in sessions:
        sessions_by_customer[row["customer_id"]].append(row)

    for row in session_events:
        events_by_customer[row["customer_id"]].append(row)

    for row in competitor_prices:
        competitor_by_product[row["product_id"]].append(row)

    for row in inventory_snapshots:
        inventory_by_product[row["product_id"]].append(row)

    customer_feature_rows: list[dict[str, object]] = []
    for customer in customers:
        customer_id = customer["customer_id"]
        customer_orders = [row for row in orders if row["customer_id"] == customer_id]
        customer_sessions = sessions_by_customer[customer_id]
        customer_events = events_by_customer[customer_id]

        observation_orders = [
            row for row in customer_orders if observation_start <= _parse_ts(row["order_ts"]) < churn_cutoff
        ]
        last_7d_orders = [
            row for row in customer_orders if last_7d_start <= _parse_ts(row["order_ts"]) < churn_cutoff
        ]
        future_orders = [row for row in customer_orders if _parse_ts(row["order_ts"]) >= churn_cutoff]
        observation_sessions = [
            row
            for row in customer_sessions
            if observation_start <= _parse_ts(row["session_start"]) < churn_cutoff
        ]
        last_7d_sessions = [
            row
            for row in customer_sessions
            if last_7d_start <= _parse_ts(row["session_start"]) < churn_cutoff
        ]
        observation_events = [
            row for row in customer_events if observation_start <= _parse_ts(row["event_ts"]) < churn_cutoff
        ]
        last_7d_events = [
            row for row in customer_events if last_7d_start <= _parse_ts(row["event_ts"]) < churn_cutoff
        ]

        order_item_rows = [
            item
            for order in observation_orders
            for item in order_items_by_order.get(order["order_id"], [])
        ]
        return_rows = [
            return_row
            for item in order_item_rows
            for return_row in returns_by_order_item.get(item["order_item_id"], [])
        ]

        add_to_cart_events = sum(1 for row in observation_events if row["event_type_id"] == "4")
        checkout_events = sum(1 for row in observation_events if row["event_type_id"] == "7")
        coupon_events = sum(1 for row in observation_events if row["event_type_id"] == "8")
        last_order_ts = max((_parse_ts(row["order_ts"]) for row in customer_orders), default=None)
        last_session_ts = max((_parse_ts(row["session_start"]) for row in customer_sessions), default=None)
        last_activity_ts = max(
            [timestamp for timestamp in [last_order_ts, last_session_ts] if timestamp is not None],
            default=_parse_ts(customer["created_at"]),
        )

        average_order_value = _safe_divide(
            _float_sum(observation_orders, "net_amount"),
            len(observation_orders),
        )
        average_items_per_order = _safe_divide(
            _int_sum(order_item_rows, "quantity"),
            len(observation_orders),
        )
        return_rate = _safe_divide(
            _int_sum(return_rows, "return_qty"),
            _int_sum(order_item_rows, "quantity"),
        )
        discount_ratio = _safe_divide(
            _float_sum(observation_orders, "discount_amount"),
            _float_sum(observation_orders, "gross_amount"),
        )
        cart_abandonment_rate = _safe_divide(
            max(add_to_cart_events - checkout_events, 0),
            add_to_cart_events,
        )
        active_days_last_30d = len(
            {
                _parse_ts(row["event_ts"]).date().isoformat()
                for row in observation_events
            }
        )
        orders_per_session = _safe_divide(len(observation_orders), len(observation_sessions))
        revenue_per_session = _safe_divide(
            _float_sum(observation_orders, "net_amount"),
            len(observation_sessions),
        )
        events_per_session = _safe_divide(len(observation_events), len(observation_sessions))

        customer_feature_rows.append(
            {
                "customer_id": customer_id,
                "snapshot_ts": churn_cutoff.isoformat(),
                "tenure_days": (anchor_ts - _parse_ts(customer["created_at"])).days,
                "inactivity_days": (anchor_ts - last_activity_ts).days,
                "orders_last_30d": len(observation_orders),
                "orders_last_7d": len(last_7d_orders),
                "sessions_last_30d": len(observation_sessions),
                "sessions_last_7d": len(last_7d_sessions),
                "events_last_30d": len(observation_events),
                "events_last_7d": len(last_7d_events),
                "net_revenue_last_30d": _money(_float_sum(observation_orders, "net_amount")),
                "net_revenue_last_7d": _money(_float_sum(last_7d_orders, "net_amount")),
                "discount_amount_last_30d": _money(_float_sum(observation_orders, "discount_amount")),
                "average_order_value_last_30d": _money(average_order_value),
                "average_items_per_order_last_30d": _money(average_items_per_order),
                "return_rate_last_30d": _money(return_rate),
                "cart_abandonment_rate_last_30d": _money(cart_abandonment_rate),
                "coupon_engagement_rate_last_30d": _money(_safe_divide(coupon_events, len(observation_events))),
                "discount_dependency_ratio_last_30d": _money(discount_ratio),
                "orders_per_session_last_30d": _money(orders_per_session),
                "revenue_per_session_last_30d": _money(revenue_per_session),
                "events_per_session_last_30d": _money(events_per_session),
                "active_days_last_30d": active_days_last_30d,
                "future_orders_next_14d": len(future_orders),
                "churn_label": 1 if len(future_orders) == 0 else 0,
            }
        )

    order_ts_by_id = {row["order_id"]: _parse_ts(row["order_ts"]) for row in orders}
    demand_rows_by_product: dict[str, list[dict[str, str]]] = defaultdict(list)
    future_rows_by_product: dict[str, list[dict[str, str]]] = defaultdict(list)
    for item in order_items:
        order_ts = order_ts_by_id[item["order_id"]]
        if observation_start <= order_ts < future_demand_start:
            demand_rows_by_product[item["product_id"]].append(item)
        elif order_ts >= future_demand_start:
            future_rows_by_product[item["product_id"]].append(item)

    product_feature_rows: list[dict[str, object]] = []
    for product in products:
        product_id = product["product_id"]
        observation_items = demand_rows_by_product[product_id]
        last_14d_items = [
            row
            for row in observation_items
            if _parse_ts(orders_by_id[row["order_id"]]["order_ts"]) >= last_14d_start
        ]
        last_7d_items = [
            row
            for row in observation_items
            if _parse_ts(orders_by_id[row["order_id"]]["order_ts"]) >= demand_last_7d_start
        ]
        future_items = future_rows_by_product[product_id]
        recent_competitor_rows = [
            row
            for row in competitor_by_product[product_id]
            if _parse_ts(row["capture_ts"]) >= future_demand_start
        ]
        recent_inventory_rows = [
            row
            for row in inventory_by_product[product_id]
            if _parse_ts(row["snapshot_ts"]) >= future_demand_start
        ]

        sold_prices = [float(row["sold_price"]) for row in observation_items]
        list_prices = [float(row["list_price"]) for row in observation_items]
        unit_costs = [float(row["unit_cost"]) for row in observation_items]
        future_units = _int_sum(future_items, "quantity")
        recent_inventory_qty = [int(row["on_hand_qty"]) for row in recent_inventory_rows]
        recent_reserved_qty = [int(row["reserved_qty"]) for row in recent_inventory_rows]
        competitor_deltas = [
            float(row["competitor_price"]) - float(product["base_price"]) for row in recent_competitor_rows
        ]
        latest_competitor_row = max(
            recent_competitor_rows,
            key=lambda row: row["capture_ts"],
            default=None,
        )
        latest_inventory_row = max(
            recent_inventory_rows,
            key=lambda row: row["snapshot_ts"],
            default=None,
        )
        inventory_on_hand_latest = int(latest_inventory_row["on_hand_qty"]) if latest_inventory_row else 0
        inventory_reserved_latest = int(latest_inventory_row["reserved_qty"]) if latest_inventory_row else 0

        product_feature_rows.append(
            {
                "product_id": product_id,
                "category_id": product["category_id"],
                "snapshot_ts": future_demand_start.isoformat(),
                "launch_age_days": (anchor_ts.date() - _parse_date(product["launch_date"])).days,
                "units_sold_last_30d": _int_sum(observation_items, "quantity"),
                "units_sold_last_14d": _int_sum(last_14d_items, "quantity"),
                "units_sold_last_7d": _int_sum(last_7d_items, "quantity"),
                "orders_with_product_last_30d": len(observation_items),
                "orders_with_product_last_7d": len(last_7d_items),
                "revenue_last_30d": _money(sum(float(row["sold_price"]) * int(row["quantity"]) for row in observation_items)),
                "revenue_last_7d": _money(sum(float(row["sold_price"]) * int(row["quantity"]) for row in last_7d_items)),
                "average_sold_price_last_30d": _money(mean(sold_prices) if sold_prices else 0.0),
                "average_discount_pct_last_30d": _money(
                    mean(
                        (1 - (sold / list_price)) * 100
                        for sold, list_price in zip(sold_prices, list_prices, strict=False)
                        if list_price > 0
                    )
                    if sold_prices and list_prices
                    else 0.0
                ),
                "average_margin_last_30d": _money(
                    mean(sold - unit_cost for sold, unit_cost in zip(sold_prices, unit_costs, strict=False))
                    if sold_prices and unit_costs
                    else 0.0
                ),
                "inventory_on_hand_mean_last_7d": _money(mean(recent_inventory_qty) if recent_inventory_qty else 0.0),
                "inventory_reserved_mean_last_7d": _money(mean(recent_reserved_qty) if recent_reserved_qty else 0.0),
                "inventory_on_hand_latest": inventory_on_hand_latest,
                "inventory_reserved_latest": inventory_reserved_latest,
                "inventory_reserved_share_last_7d": _money(
                    _safe_divide(
                        mean(recent_reserved_qty) if recent_reserved_qty else 0.0,
                        mean(recent_inventory_qty) if recent_inventory_qty else 0.0,
                    )
                ),
                "stock_to_sales_ratio_last_30d": _money(
                    _safe_divide(
                        mean(recent_inventory_qty) if recent_inventory_qty else 0.0,
                        _int_sum(observation_items, "quantity"),
                    )
                ),
                "competitor_price_gap_mean_last_7d": _money(mean(competitor_deltas) if competitor_deltas else 0.0),
                "competitor_price_gap_latest": _money(
                    float(latest_competitor_row["competitor_price"]) - float(product["base_price"])
                    if latest_competitor_row
                    else 0.0
                ),
                "base_price": _money(float(product["base_price"])),
                "average_daily_units_last_30d": _money(_safe_divide(_int_sum(observation_items, "quantity"), 30)),
                "future_units_next_7d": future_units,
            }
        )

    _write_csv(output_dir / "customer_churn_features.csv", customer_feature_rows)
    _write_csv(output_dir / "product_demand_features.csv", product_feature_rows)

    feature_manifest = {
        "generated_from": str(input_dir),
        "generated_at": anchor_ts.isoformat(),
        "config": {
            **asdict(config),
            "input_dir": str(config.input_dir),
            "output_dir": str(config.output_dir),
        },
        "row_counts": {
            "customer_churn_features": len(customer_feature_rows),
            "product_demand_features": len(product_feature_rows),
        },
    }
    (output_dir / "manifest.json").write_text(json.dumps(feature_manifest, indent=2), encoding="utf-8")
    return feature_manifest["row_counts"]


def _parse_args() -> FeaturePipelineConfig:
    parser = argparse.ArgumentParser(
        description="Build model-ready customer churn and product demand feature tables.",
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("data/processed/synthetic"),
        help="Directory containing synthetic source CSVs and manifest.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/features"),
        help="Directory where engineered feature tables will be written.",
    )
    parser.add_argument(
        "--observation-window-days",
        type=int,
        default=30,
        help="Lookback window used to build aggregate features.",
    )
    parser.add_argument(
        "--churn-prediction-window-days",
        type=int,
        default=14,
        help="Future window used to derive churn labels.",
    )
    parser.add_argument(
        "--demand-prediction-window-days",
        type=int,
        default=7,
        help="Future window used to derive product demand labels.",
    )
    args = parser.parse_args()
    return FeaturePipelineConfig(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        observation_window_days=args.observation_window_days,
        churn_prediction_window_days=args.churn_prediction_window_days,
        demand_prediction_window_days=args.demand_prediction_window_days,
    )


def main() -> None:
    config = _parse_args()
    row_counts = build_feature_tables(config)
    print(json.dumps({"output_dir": str(config.output_dir), "row_counts": row_counts}, indent=2))


if __name__ == "__main__":
    main()
