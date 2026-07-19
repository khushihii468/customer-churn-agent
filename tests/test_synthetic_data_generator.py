from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from ml.pipelines.synthetic_data import CATEGORY_NAMES, EVENT_TYPE_NAMES, SyntheticDataConfig, generate_dataset


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _digest_directory(path: Path) -> str:
    digest = hashlib.sha256()
    for child in sorted(path.iterdir()):
        if child.name == "manifest.json":
            continue
        digest.update(child.name.encode("utf-8"))
        digest.update(child.read_bytes())
    return digest.hexdigest()


class SyntheticDataGeneratorTest(unittest.TestCase):
    def test_generate_dataset_creates_consistent_foreign_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir)
            row_counts = generate_dataset(
                SyntheticDataConfig(
                    output_dir=output_dir,
                    seed=7,
                    customer_count=30,
                    products_per_category=3,
                    lookback_days=21,
                    max_sessions_per_customer=3,
                    max_events_per_session=6,
                )
            )

            self.assertEqual(row_counts["categories"], len(CATEGORY_NAMES))
            self.assertEqual(row_counts["event_types"], len(EVENT_TYPE_NAMES))
            self.assertGreater(row_counts["orders"], 0)
            self.assertGreater(row_counts["session_events"], row_counts["sessions"])

            categories = _read_csv(output_dir / "categories.csv")
            products = _read_csv(output_dir / "products.csv")
            customers = _read_csv(output_dir / "customers.csv")
            sessions = _read_csv(output_dir / "sessions.csv")
            orders = _read_csv(output_dir / "orders.csv")
            order_items = _read_csv(output_dir / "order_items.csv")
            returns = _read_csv(output_dir / "returns.csv")
            competitor_prices = _read_csv(output_dir / "competitor_prices.csv")
            price_actions = _read_csv(output_dir / "price_actions.csv")
            session_events = _read_csv(output_dir / "session_events.csv")
            manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))

            category_ids = {row["category_id"] for row in categories}
            product_ids = {row["product_id"] for row in products}
            customer_ids = {row["customer_id"] for row in customers}
            session_ids = {row["session_id"] for row in sessions}
            order_ids = {row["order_id"] for row in orders}
            order_item_ids = {row["order_item_id"] for row in order_items}

            self.assertTrue(all(row["category_id"] in category_ids for row in products))
            self.assertTrue(all(row["customer_id"] in customer_ids for row in orders))
            self.assertTrue(all(row["product_id"] in product_ids for row in order_items))
            self.assertTrue(all(row["order_id"] in order_ids for row in order_items))
            self.assertTrue(all(row["order_item_id"] in order_item_ids for row in returns))
            self.assertTrue(all(row["product_id"] in product_ids for row in competitor_prices))
            self.assertTrue(all(row["product_id"] in product_ids for row in price_actions))
            self.assertTrue(all(row["customer_id"] in customer_ids for row in price_actions))
            self.assertTrue(all(row["session_id"] in session_ids for row in session_events))
            self.assertEqual(manifest["row_counts"]["products"], len(products))
            self.assertEqual(manifest["config"]["anchor_date"], "2026-07-01")

    def test_generate_dataset_is_reproducible_for_same_seed(self) -> None:
        with tempfile.TemporaryDirectory() as first_tmp_dir, tempfile.TemporaryDirectory() as second_tmp_dir:
            config_kwargs = {
                "seed": 99,
                "customer_count": 20,
                "products_per_category": 2,
                "lookback_days": 14,
                "max_sessions_per_customer": 2,
                "max_events_per_session": 5,
            }
            generate_dataset(SyntheticDataConfig(output_dir=Path(first_tmp_dir), **config_kwargs))
            generate_dataset(SyntheticDataConfig(output_dir=Path(second_tmp_dir), **config_kwargs))

            self.assertEqual(
                _digest_directory(Path(first_tmp_dir)),
                _digest_directory(Path(second_tmp_dir)),
            )


if __name__ == "__main__":
    unittest.main()
