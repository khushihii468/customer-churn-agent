from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _safe_divide(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _round(value: float) -> float:
    return round(float(value), 6)


@dataclass(frozen=True)
class WindowedDatasetConfig:
    raw_input_dir: Path
    observation_window_days: int = 30
    churn_prediction_window_days: int = 14
    demand_prediction_window_days: int = 7
    anchor_step_days: int = 1


def _anchor_range(config: WindowedDatasetConfig) -> list[datetime]:
    manifest = json.loads((config.raw_input_dir / "manifest.json").read_text(encoding="utf-8"))
    end_anchor = _parse_ts(manifest["generated_at"])
    start_anchor = end_anchor - timedelta(days=28)

    anchors: list[datetime] = []
    current = start_anchor
    while current <= end_anchor:
        anchors.append(current)
        current += timedelta(days=config.anchor_step_days)
    return anchors


def build_windowed_churn_rows(config: WindowedDatasetConfig) -> list[dict[str, object]]:
    customers = _read_csv(config.raw_input_dir / "customers.csv")
    orders = _read_csv(config.raw_input_dir / "orders.csv")
    sessions = _read_csv(config.raw_input_dir / "sessions.csv")
    session_events = _read_csv(config.raw_input_dir / "session_events.csv")
    order_items = _read_csv(config.raw_input_dir / "order_items.csv")
    returns = _read_csv(config.raw_input_dir / "returns.csv")

    sessions_by_customer: dict[str, list[dict[str, str]]] = {}
    events_by_customer: dict[str, list[dict[str, str]]] = {}
    orders_by_customer: dict[str, list[dict[str, str]]] = {}
    order_items_by_order: dict[str, list[dict[str, str]]] = {}
    returns_by_order_item: dict[str, list[dict[str, str]]] = {}

    for row in sessions:
        sessions_by_customer.setdefault(row["customer_id"], []).append(row)
    for row in session_events:
        events_by_customer.setdefault(row["customer_id"], []).append(row)
    for row in orders:
        orders_by_customer.setdefault(row["customer_id"], []).append(row)
    for row in order_items:
        order_items_by_order.setdefault(row["order_id"], []).append(row)
    for row in returns:
        returns_by_order_item.setdefault(row["order_item_id"], []).append(row)

    anchors = _anchor_range(config)
    rows: list[dict[str, object]] = []

    for anchor_ts in anchors:
        observation_start = anchor_ts - timedelta(days=config.observation_window_days)
        churn_cutoff = anchor_ts - timedelta(days=config.churn_prediction_window_days)
        last_7d_start = churn_cutoff - timedelta(days=7)

        for customer in customers:
            customer_id = customer["customer_id"]
            customer_orders = orders_by_customer.get(customer_id, [])
            customer_sessions = sessions_by_customer.get(customer_id, [])
            customer_events = events_by_customer.get(customer_id, [])

            observation_orders = [
                row for row in customer_orders if observation_start <= _parse_ts(row["order_ts"]) < churn_cutoff
            ]
            last_7d_orders = [
                row for row in customer_orders if last_7d_start <= _parse_ts(row["order_ts"]) < churn_cutoff
            ]
            future_orders = [
                row for row in customer_orders if churn_cutoff <= _parse_ts(row["order_ts"]) < anchor_ts
            ]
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
                row
                for row in customer_events
                if observation_start <= _parse_ts(row["event_ts"]) < churn_cutoff
            ]
            last_7d_events = [
                row
                for row in customer_events
                if last_7d_start <= _parse_ts(row["event_ts"]) < churn_cutoff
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
            last_order_ts = max((_parse_ts(row["order_ts"]) for row in customer_orders if _parse_ts(row["order_ts"]) < anchor_ts), default=None)
            last_session_ts = max((_parse_ts(row["session_start"]) for row in customer_sessions if _parse_ts(row["session_start"]) < anchor_ts), default=None)
            last_activity_ts = max(
                [timestamp for timestamp in [last_order_ts, last_session_ts] if timestamp is not None],
                default=_parse_ts(customer["created_at"]),
            )

            net_revenue_last_30d = sum(float(row["net_amount"]) for row in observation_orders)
            discount_amount_last_30d = sum(float(row["discount_amount"]) for row in observation_orders)
            gross_amount_last_30d = sum(float(row["gross_amount"]) for row in observation_orders)
            net_revenue_last_7d = sum(float(row["net_amount"]) for row in last_7d_orders)
            quantity_last_30d = sum(int(row["quantity"]) for row in order_item_rows)
            return_qty_last_30d = sum(int(row["return_qty"]) for row in return_rows)
            active_days_last_30d = len({_parse_ts(row["event_ts"]).date().isoformat() for row in observation_events})

            rows.append(
                {
                    "customer_id": customer_id,
                    "snapshot_ts": churn_cutoff.isoformat(),
                    "anchor_ts": anchor_ts.isoformat(),
                    "tenure_days": (anchor_ts - _parse_ts(customer["created_at"])).days,
                    "inactivity_days": (anchor_ts - last_activity_ts).days,
                    "orders_last_30d": len(observation_orders),
                    "orders_last_7d": len(last_7d_orders),
                    "sessions_last_30d": len(observation_sessions),
                    "sessions_last_7d": len(last_7d_sessions),
                    "events_last_30d": len(observation_events),
                    "events_last_7d": len(last_7d_events),
                    "net_revenue_last_30d": _round(net_revenue_last_30d),
                    "net_revenue_last_7d": _round(net_revenue_last_7d),
                    "discount_amount_last_30d": _round(discount_amount_last_30d),
                    "average_order_value_last_30d": _round(_safe_divide(net_revenue_last_30d, len(observation_orders))),
                    "average_items_per_order_last_30d": _round(_safe_divide(quantity_last_30d, len(observation_orders))),
                    "return_rate_last_30d": _round(_safe_divide(return_qty_last_30d, quantity_last_30d)),
                    "cart_abandonment_rate_last_30d": _round(_safe_divide(max(add_to_cart_events - checkout_events, 0), add_to_cart_events)),
                    "coupon_engagement_rate_last_30d": _round(_safe_divide(coupon_events, len(observation_events))),
                    "discount_dependency_ratio_last_30d": _round(_safe_divide(discount_amount_last_30d, gross_amount_last_30d)),
                    "orders_per_session_last_30d": _round(_safe_divide(len(observation_orders), len(observation_sessions))),
                    "revenue_per_session_last_30d": _round(_safe_divide(net_revenue_last_30d, len(observation_sessions))),
                    "events_per_session_last_30d": _round(_safe_divide(len(observation_events), len(observation_sessions))),
                    "active_days_last_30d": active_days_last_30d,
                    "future_orders_next_14d": len(future_orders),
                    "churn_label": 1 if len(future_orders) == 0 else 0,
                }
            )

    return rows


def build_windowed_demand_rows(config: WindowedDatasetConfig) -> list[dict[str, object]]:
    products = _read_csv(config.raw_input_dir / "products.csv")
    orders = _read_csv(config.raw_input_dir / "orders.csv")
    order_items = _read_csv(config.raw_input_dir / "order_items.csv")
    competitor_prices = _read_csv(config.raw_input_dir / "competitor_prices.csv")
    inventory_snapshots = _read_csv(config.raw_input_dir / "inventory_snapshots.csv")

    order_ts_by_id = {row["order_id"]: _parse_ts(row["order_ts"]) for row in orders}
    items_by_product: dict[str, list[dict[str, str]]] = {}
    competitor_by_product: dict[str, list[dict[str, str]]] = {}
    inventory_by_product: dict[str, list[dict[str, str]]] = {}

    for row in order_items:
        items_by_product.setdefault(row["product_id"], []).append(row)
    for row in competitor_prices:
        competitor_by_product.setdefault(row["product_id"], []).append(row)
    for row in inventory_snapshots:
        inventory_by_product.setdefault(row["product_id"], []).append(row)

    anchors = _anchor_range(config)
    rows: list[dict[str, object]] = []

    for anchor_ts in anchors:
        observation_start = anchor_ts - timedelta(days=config.observation_window_days)
        future_demand_start = anchor_ts - timedelta(days=config.demand_prediction_window_days)
        last_14d_start = future_demand_start - timedelta(days=14)
        last_7d_start = future_demand_start - timedelta(days=7)

        for product in products:
            product_id = product["product_id"]
            product_items = items_by_product.get(product_id, [])
            observation_items = [
                row
                for row in product_items
                if observation_start <= order_ts_by_id[row["order_id"]] < future_demand_start
            ]
            last_14d_items = [
                row
                for row in observation_items
                if order_ts_by_id[row["order_id"]] >= last_14d_start
            ]
            last_7d_items = [
                row
                for row in observation_items
                if order_ts_by_id[row["order_id"]] >= last_7d_start
            ]
            future_items = [
                row
                for row in product_items
                if future_demand_start <= order_ts_by_id[row["order_id"]] < anchor_ts
            ]
            recent_competitor_rows = [
                row
                for row in competitor_by_product.get(product_id, [])
                if future_demand_start <= _parse_ts(row["capture_ts"]) < anchor_ts
            ]
            recent_inventory_rows = [
                row
                for row in inventory_by_product.get(product_id, [])
                if future_demand_start <= _parse_ts(row["snapshot_ts"]) < anchor_ts
            ]

            sold_prices = [float(row["sold_price"]) for row in observation_items]
            list_prices = [float(row["list_price"]) for row in observation_items]
            unit_costs = [float(row["unit_cost"]) for row in observation_items]
            recent_inventory_qty = [int(row["on_hand_qty"]) for row in recent_inventory_rows]
            recent_reserved_qty = [int(row["reserved_qty"]) for row in recent_inventory_rows]
            competitor_deltas = [
                float(row["competitor_price"]) - float(product["base_price"])
                for row in recent_competitor_rows
            ]
            latest_competitor_row = max(recent_competitor_rows, key=lambda row: row["capture_ts"], default=None)
            latest_inventory_row = max(recent_inventory_rows, key=lambda row: row["snapshot_ts"], default=None)
            quantity_last_30d = sum(int(row["quantity"]) for row in observation_items)
            quantity_last_14d = sum(int(row["quantity"]) for row in last_14d_items)
            quantity_last_7d = sum(int(row["quantity"]) for row in last_7d_items)

            rows.append(
                {
                    "product_id": product_id,
                    "category_id": product["category_id"],
                    "snapshot_ts": future_demand_start.isoformat(),
                    "anchor_ts": anchor_ts.isoformat(),
                    "launch_age_days": (_parse_ts(anchor_ts.isoformat()).date() - datetime.fromisoformat(f"{product['launch_date']}T00:00:00+00:00").date()).days,
                    "units_sold_last_30d": quantity_last_30d,
                    "units_sold_last_14d": quantity_last_14d,
                    "units_sold_last_7d": quantity_last_7d,
                    "orders_with_product_last_30d": len(observation_items),
                    "orders_with_product_last_7d": len(last_7d_items),
                    "revenue_last_30d": _round(sum(float(row["sold_price"]) * int(row["quantity"]) for row in observation_items)),
                    "revenue_last_7d": _round(sum(float(row["sold_price"]) * int(row["quantity"]) for row in last_7d_items)),
                    "average_sold_price_last_30d": _round(mean(sold_prices) if sold_prices else 0.0),
                    "average_discount_pct_last_30d": _round(
                        mean(
                            (1 - (sold / list_price)) * 100
                            for sold, list_price in zip(sold_prices, list_prices, strict=False)
                            if list_price > 0
                        )
                        if sold_prices and list_prices
                        else 0.0
                    ),
                    "average_margin_last_30d": _round(
                        mean(sold - unit_cost for sold, unit_cost in zip(sold_prices, unit_costs, strict=False))
                        if sold_prices and unit_costs
                        else 0.0
                    ),
                    "inventory_on_hand_mean_last_7d": _round(mean(recent_inventory_qty) if recent_inventory_qty else 0.0),
                    "inventory_reserved_mean_last_7d": _round(mean(recent_reserved_qty) if recent_reserved_qty else 0.0),
                    "inventory_on_hand_latest": int(latest_inventory_row["on_hand_qty"]) if latest_inventory_row else 0,
                    "inventory_reserved_latest": int(latest_inventory_row["reserved_qty"]) if latest_inventory_row else 0,
                    "inventory_reserved_share_last_7d": _round(
                        _safe_divide(
                            mean(recent_reserved_qty) if recent_reserved_qty else 0.0,
                            mean(recent_inventory_qty) if recent_inventory_qty else 0.0,
                        )
                    ),
                    "stock_to_sales_ratio_last_30d": _round(
                        _safe_divide(
                            mean(recent_inventory_qty) if recent_inventory_qty else 0.0,
                            quantity_last_30d,
                        )
                    ),
                    "competitor_price_gap_mean_last_7d": _round(mean(competitor_deltas) if competitor_deltas else 0.0),
                    "competitor_price_gap_latest": _round(
                        float(latest_competitor_row["competitor_price"]) - float(product["base_price"])
                        if latest_competitor_row
                        else 0.0
                    ),
                    "base_price": _round(float(product["base_price"])),
                    "average_daily_units_last_30d": _round(quantity_last_30d / 30),
                    "future_units_next_7d": sum(int(row["quantity"]) for row in future_items),
                }
            )

    return rows
