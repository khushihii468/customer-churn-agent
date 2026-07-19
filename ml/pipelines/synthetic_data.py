from __future__ import annotations

import argparse
import csv
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from random import Random

CATEGORY_NAMES = [
    "Electronics",
    "Fashion",
    "Home",
    "Beauty",
    "Sports",
]

EVENT_TYPE_NAMES = [
    "page_view",
    "search",
    "product_view",
    "add_to_cart",
    "remove_from_cart",
    "wishlist_add",
    "checkout_start",
    "coupon_apply",
]

BRANDS_BY_CATEGORY = {
    "Electronics": ["Auralink", "VoltEdge", "Nimbus"],
    "Fashion": ["Norththread", "Cinder", "Loomline"],
    "Home": ["Hearthloop", "Oakwell", "Roomtide"],
    "Beauty": ["Bloomwell", "Puredrop", "Velora"],
    "Sports": ["Peakform", "Sprintlab", "Trailnest"],
}

PRODUCT_NAME_PARTS = {
    "Electronics": ["Speaker", "Tablet", "Headset", "Camera", "Monitor"],
    "Fashion": ["Jacket", "Sneaker", "Denim", "Hoodie", "Dress"],
    "Home": ["Lamp", "Chair", "Blender", "Desk", "Storage Bin"],
    "Beauty": ["Serum", "Cleanser", "Palette", "Moisturizer", "Mask"],
    "Sports": ["Yoga Mat", "Bottle", "Trainer", "Kettlebell", "Racket"],
}

COUNTRY_CODES = ["US", "CA", "GB", "AU", "IN"]
ACQUISITION_CHANNELS = ["organic_search", "paid_social", "email", "affiliate", "direct"]
DEVICE_PREFERENCES = ["mobile", "desktop", "tablet"]
TRAFFIC_SOURCES = ["google", "instagram", "email", "direct", "partner_blog"]
DEVICE_TYPES = ["mobile", "desktop", "tablet"]
LANDING_PAGES = ["/", "/deals", "/new-arrivals", "/search", "/pricing-insights"]
ORDER_STATUSES = ["completed", "completed", "completed", "processing", "shipped"]
PAYMENT_METHODS = ["card", "paypal", "wallet", "cod"]
RETURN_REASONS = ["damaged", "too_small", "not_as_described", "late_delivery"]
COMPETITOR_NAMES = ["ShopSphere", "ValueCart", "PrimeLane"]
DECISION_TYPES = ["markdown", "personalized_offer", "match_competitor"]
PAGE_TYPES = ["home", "listing", "product", "cart", "checkout"]


@dataclass(frozen=True)
class SyntheticDataConfig:
    output_dir: Path
    seed: int = 42
    customer_count: int = 500
    products_per_category: int = 8
    lookback_days: int = 90
    anchor_date: date = date(2026, 7, 1)
    max_sessions_per_customer: int = 8
    max_events_per_session: int = 12
    order_probability: float = 0.22
    max_items_per_order: int = 4
    return_probability: float = 0.08
    inventory_snapshot_interval_days: int = 7


def _money(value: float) -> str:
    return f"{value:.2f}"


def _timestamp(base: datetime, days_back: int, minute_offset: int) -> datetime:
    return base - timedelta(days=days_back, minutes=minute_offset)


def _write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        if rows:
            writer.writerows(rows)


def generate_dataset(config: SyntheticDataConfig) -> dict[str, int]:
    rng = Random(config.seed)
    output_dir = config.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    base_ts = datetime.combine(config.anchor_date, time(hour=12), tzinfo=UTC)
    today = base_ts.date()

    categories = [
        {
            "category_id": index,
            "category_name": name,
            "parent_category_id": "",
        }
        for index, name in enumerate(CATEGORY_NAMES, start=1)
    ]

    event_types = [
        {
            "event_type_id": index,
            "event_name": name,
        }
        for index, name in enumerate(EVENT_TYPE_NAMES, start=1)
    ]
    event_type_ids = {name: index for index, name in enumerate(EVENT_TYPE_NAMES, start=1)}

    products: list[dict[str, object]] = []
    product_prices: dict[int, tuple[float, float]] = {}
    product_category_ids: dict[int, int] = {}
    product_ids: list[int] = []
    product_id = 1
    for category in categories:
        category_name = str(category["category_name"])
        brands = BRANDS_BY_CATEGORY[category_name]
        name_parts = PRODUCT_NAME_PARTS[category_name]
        for product_offset in range(config.products_per_category):
            brand = brands[product_offset % len(brands)]
            noun = name_parts[product_offset % len(name_parts)]
            base_price = round(rng.uniform(18, 320), 2)
            cost = round(base_price * rng.uniform(0.45, 0.72), 2)
            launch_date = today - timedelta(days=rng.randint(30, 720))
            products.append(
                {
                    "product_id": product_id,
                    "sku": f"SKU-{category['category_id']:02d}-{product_offset + 1:03d}",
                    "category_id": category["category_id"],
                    "brand": brand,
                    "product_name": f"{brand} {noun}",
                    "base_price": _money(base_price),
                    "cost": _money(cost),
                    "launch_date": launch_date.isoformat(),
                    "is_active": "true",
                }
            )
            product_prices[product_id] = (base_price, cost)
            product_category_ids[product_id] = int(category["category_id"])
            product_ids.append(product_id)
            product_id += 1

    customers: list[dict[str, object]] = []
    customer_ids: list[int] = []
    for customer_id in range(1, config.customer_count + 1):
        created_at = _timestamp(
            base_ts,
            rng.randint(45, config.lookback_days + 180),
            rng.randint(0, 60 * 24),
        )
        customers.append(
            {
                "customer_id": customer_id,
                "created_at": created_at.isoformat(),
                "email": f"customer{customer_id:04d}@example.com",
                "country_code": rng.choice(COUNTRY_CODES),
                "acquisition_channel": rng.choice(ACQUISITION_CHANNELS),
                "device_preference": rng.choice(DEVICE_PREFERENCES),
                "is_active": "true" if rng.random() > 0.06 else "false",
            }
        )
        customer_ids.append(customer_id)

    sessions: list[dict[str, object]] = []
    session_events: list[dict[str, object]] = []
    session_customer_ids: dict[str, int] = {}
    session_id_by_customer: dict[int, list[str]] = {customer_id: [] for customer_id in customer_ids}
    next_event_id = 1
    session_index = 0
    for customer_id in customer_ids:
        session_count = rng.randint(1, config.max_sessions_per_customer)
        for _ in range(session_count):
            session_index += 1
            session_uuid = str(uuid.UUID(int=rng.getrandbits(128)))
            session_customer_ids[session_uuid] = customer_id
            session_id_by_customer[customer_id].append(session_uuid)
            session_start = _timestamp(
                base_ts,
                rng.randint(0, config.lookback_days),
                rng.randint(0, 60 * 24),
            )
            duration_minutes = rng.randint(3, 55)
            sessions.append(
                {
                    "session_id": session_uuid,
                    "customer_id": customer_id,
                    "session_start": session_start.isoformat(),
                    "session_end": (session_start + timedelta(minutes=duration_minutes)).isoformat(),
                    "device_type": rng.choice(DEVICE_TYPES),
                    "traffic_source": rng.choice(TRAFFIC_SOURCES),
                    "landing_page": rng.choice(LANDING_PAGES),
                }
            )

            event_count = rng.randint(2, config.max_events_per_session)
            chosen_product_id = rng.choice(product_ids)
            ordered_event_names = ["page_view"]
            if rng.random() < 0.55:
                ordered_event_names.append("search")
            ordered_event_names.append("product_view")
            if rng.random() < 0.42:
                ordered_event_names.append("add_to_cart")
            if rng.random() < 0.18:
                ordered_event_names.append("wishlist_add")
            if rng.random() < 0.16:
                ordered_event_names.append("coupon_apply")
            if rng.random() < 0.25:
                ordered_event_names.append("checkout_start")
            while len(ordered_event_names) < event_count:
                ordered_event_names.append(rng.choice(EVENT_TYPE_NAMES))

            for event_offset, event_name in enumerate(ordered_event_names):
                event_ts = session_start + timedelta(minutes=event_offset * rng.randint(1, 4))
                price_seen = product_prices[chosen_product_id][0] * rng.uniform(0.88, 1.0)
                discount_seen = 0.0 if rng.random() < 0.5 else round(rng.uniform(5, 18), 2)
                session_events.append(
                    {
                        "event_id": next_event_id,
                        "session_id": session_uuid,
                        "customer_id": customer_id,
                        "event_type_id": event_type_ids[event_name],
                        "product_id": chosen_product_id,
                        "event_ts": event_ts.isoformat(),
                        "page_type": rng.choice(PAGE_TYPES),
                        "referrer": f"https://{rng.choice(TRAFFIC_SOURCES)}.example.com",
                        "search_query": "wireless headphones" if event_name == "search" else "",
                        "price_seen": _money(price_seen),
                        "discount_seen_pct": _money(discount_seen) if discount_seen else "",
                        "position_in_list": rng.randint(1, 24),
                        "metadata": json.dumps(
                            {
                                "campaign": rng.choice(["summer_push", "retention", "clearance"]),
                                "ab_variant": rng.choice(["A", "B"]),
                            }
                        ),
                    }
                )
                next_event_id += 1

    orders: list[dict[str, object]] = []
    order_items: list[dict[str, object]] = []
    returns: list[dict[str, object]] = []
    price_actions: list[dict[str, object]] = []
    next_order_id = 1
    next_order_item_id = 1
    next_return_id = 1
    next_price_action_id = 1

    for customer_id in customer_ids:
        customer_sessions = session_id_by_customer[customer_id]
        for session_uuid in customer_sessions:
            if rng.random() > config.order_probability:
                continue

            order_ts = _timestamp(
                base_ts,
                rng.randint(0, config.lookback_days),
                rng.randint(0, 60 * 24),
            )
            item_count = rng.randint(1, config.max_items_per_order)
            selected_product_ids = rng.sample(product_ids, k=item_count)
            coupon_code = "SAVE10" if rng.random() < 0.22 else ""
            shipping_amount = round(rng.uniform(0, 12), 2)
            total_gross = 0.0
            total_discount = 0.0

            for product_id in selected_product_ids:
                quantity = rng.randint(1, 3)
                base_price, cost = product_prices[product_id]
                sold_price = round(base_price * rng.uniform(0.83, 1.0), 2)
                line_gross = round(base_price * quantity, 2)
                item_discount = round((base_price - sold_price) * quantity, 2)
                total_gross += line_gross
                total_discount += item_discount

                order_items.append(
                    {
                        "order_item_id": next_order_item_id,
                        "order_id": next_order_id,
                        "product_id": product_id,
                        "quantity": quantity,
                        "list_price": _money(base_price),
                        "sold_price": _money(sold_price),
                        "unit_cost": _money(cost),
                        "item_discount_amount": _money(item_discount),
                    }
                )

                price_actions.append(
                    {
                        "price_action_id": next_price_action_id,
                        "product_id": product_id,
                        "customer_id": customer_id,
                        "action_ts": (order_ts - timedelta(minutes=rng.randint(5, 180))).isoformat(),
                        "segment_id": rng.randint(1, 5),
                        "price_offered": _money(sold_price),
                        "discount_pct": _money(round((1 - (sold_price / base_price)) * 100, 2)),
                        "decision_context": json.dumps(
                            {
                                "category_id": product_category_ids[product_id],
                                "inventory_pressure": rng.choice(["low", "medium", "high"]),
                                "competitor_gap_pct": round(rng.uniform(-8, 12), 2),
                            }
                        ),
                        "model_version": "pricing_v0_1",
                        "decision_type": rng.choice(DECISION_TYPES),
                    }
                )
                next_price_action_id += 1

                if rng.random() < config.return_probability:
                    return_qty = rng.randint(1, quantity)
                    returns.append(
                        {
                            "return_id": next_return_id,
                            "order_item_id": next_order_item_id,
                            "return_ts": (order_ts + timedelta(days=rng.randint(3, 21))).isoformat(),
                            "return_qty": return_qty,
                            "return_reason": rng.choice(RETURN_REASONS),
                            "refund_amount": _money(return_qty * sold_price),
                        }
                    )
                    next_return_id += 1

                next_order_item_id += 1

            orders.append(
                {
                    "order_id": next_order_id,
                    "customer_id": customer_id,
                    "order_ts": order_ts.isoformat(),
                    "order_status": rng.choice(ORDER_STATUSES),
                    "gross_amount": _money(total_gross),
                    "discount_amount": _money(total_discount),
                    "net_amount": _money(total_gross - total_discount),
                    "shipping_amount": _money(shipping_amount),
                    "payment_method": rng.choice(PAYMENT_METHODS),
                    "coupon_code": coupon_code,
                }
            )
            next_order_id += 1

    inventory_snapshots: list[dict[str, object]] = []
    competitor_prices: list[dict[str, object]] = []
    next_snapshot_id = 1
    next_competitor_price_id = 1
    snapshot_steps = max(1, config.lookback_days // config.inventory_snapshot_interval_days)
    for product_id in product_ids:
        base_price, _ = product_prices[product_id]
        on_hand_qty = rng.randint(40, 220)
        for step in range(snapshot_steps + 1):
            capture_ts = base_ts - timedelta(days=step * config.inventory_snapshot_interval_days)
            reserved_qty = rng.randint(0, min(15, on_hand_qty))
            on_hand_qty = max(8, on_hand_qty + rng.randint(-12, 10))
            inventory_snapshots.append(
                {
                    "snapshot_id": next_snapshot_id,
                    "product_id": product_id,
                    "snapshot_ts": capture_ts.isoformat(),
                    "on_hand_qty": on_hand_qty,
                    "reserved_qty": reserved_qty,
                    "days_of_cover": _money(round(rng.uniform(5, 45), 2)),
                }
            )
            next_snapshot_id += 1

            for competitor_name in COMPETITOR_NAMES:
                competitor_prices.append(
                    {
                        "competitor_price_id": next_competitor_price_id,
                        "product_id": product_id,
                        "competitor_name": competitor_name,
                        "capture_ts": capture_ts.isoformat(),
                        "competitor_price": _money(base_price * rng.uniform(0.85, 1.08)),
                        "shipping_cost": _money(rng.uniform(0, 9)),
                        "promo_flag": "true" if rng.random() < 0.28 else "false",
                        "availability_status": rng.choice(["in_stock", "limited", "backorder"]),
                    }
                )
                next_competitor_price_id += 1

    tables = {
        "categories": (categories, ["category_id", "category_name", "parent_category_id"]),
        "event_types": (event_types, ["event_type_id", "event_name"]),
        "products": (
            products,
            ["product_id", "sku", "category_id", "brand", "product_name", "base_price", "cost", "launch_date", "is_active"],
        ),
        "customers": (
            customers,
            ["customer_id", "created_at", "email", "country_code", "acquisition_channel", "device_preference", "is_active"],
        ),
        "sessions": (
            sessions,
            ["session_id", "customer_id", "session_start", "session_end", "device_type", "traffic_source", "landing_page"],
        ),
        "session_events": (
            session_events,
            [
                "event_id",
                "session_id",
                "customer_id",
                "event_type_id",
                "product_id",
                "event_ts",
                "page_type",
                "referrer",
                "search_query",
                "price_seen",
                "discount_seen_pct",
                "position_in_list",
                "metadata",
            ],
        ),
        "orders": (
            orders,
            [
                "order_id",
                "customer_id",
                "order_ts",
                "order_status",
                "gross_amount",
                "discount_amount",
                "net_amount",
                "shipping_amount",
                "payment_method",
                "coupon_code",
            ],
        ),
        "order_items": (
            order_items,
            [
                "order_item_id",
                "order_id",
                "product_id",
                "quantity",
                "list_price",
                "sold_price",
                "unit_cost",
                "item_discount_amount",
            ],
        ),
        "returns": (
            returns,
            ["return_id", "order_item_id", "return_ts", "return_qty", "return_reason", "refund_amount"],
        ),
        "inventory_snapshots": (
            inventory_snapshots,
            ["snapshot_id", "product_id", "snapshot_ts", "on_hand_qty", "reserved_qty", "days_of_cover"],
        ),
        "competitor_prices": (
            competitor_prices,
            [
                "competitor_price_id",
                "product_id",
                "competitor_name",
                "capture_ts",
                "competitor_price",
                "shipping_cost",
                "promo_flag",
                "availability_status",
            ],
        ),
        "price_actions": (
            price_actions,
            [
                "price_action_id",
                "product_id",
                "customer_id",
                "action_ts",
                "segment_id",
                "price_offered",
                "discount_pct",
                "decision_context",
                "model_version",
                "decision_type",
            ],
        ),
    }

    for table_name, table_config in tables.items():
        rows, fieldnames = table_config
        _write_csv(output_dir / f"{table_name}.csv", rows, fieldnames)

    manifest = {
        "generated_at": base_ts.isoformat(),
        "config": {
            **asdict(config),
            "output_dir": str(config.output_dir),
            "anchor_date": config.anchor_date.isoformat(),
        },
        "row_counts": {table_name: len(table_rows) for table_name, (table_rows, _) in tables.items()},
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest["row_counts"]


def _parse_args() -> SyntheticDataConfig:
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic RetailIQ CSV datasets.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/synthetic"),
        help="Directory where CSV files and manifest.json will be written.",
    )
    parser.add_argument(
        "--anchor-date",
        type=date.fromisoformat,
        default=date(2026, 7, 1),
        help="Inclusive end date for generated histories in YYYY-MM-DD format.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument("--customer-count", type=int, default=500, help="Number of customers.")
    parser.add_argument(
        "--products-per-category",
        type=int,
        default=8,
        help="Number of products generated for each reference category.",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=90,
        help="Number of historical days represented in the dataset.",
    )
    args = parser.parse_args()
    return SyntheticDataConfig(
        output_dir=args.output_dir,
        seed=args.seed,
        customer_count=args.customer_count,
        products_per_category=args.products_per_category,
        lookback_days=args.lookback_days,
        anchor_date=args.anchor_date,
    )


def main() -> None:
    config = _parse_args()
    row_counts = generate_dataset(config)
    print(json.dumps({"output_dir": str(config.output_dir), "row_counts": row_counts}, indent=2))


if __name__ == "__main__":
    main()
