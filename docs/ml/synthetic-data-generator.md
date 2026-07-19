# Synthetic Data Generator

Milestone 3 adds a deterministic synthetic data generator that emits CSV files aligned to the Milestone 2 relational schema.

## Output

Default output directory:

`data/processed/synthetic`

Generated files:

- `categories.csv`
- `event_types.csv`
- `products.csv`
- `customers.csv`
- `sessions.csv`
- `session_events.csv`
- `orders.csv`
- `order_items.csv`
- `returns.csv`
- `inventory_snapshots.csv`
- `competitor_prices.csv`
- `price_actions.csv`
- `manifest.json`

## Run

From the repository root:

```bash
python3 -m ml.pipelines.synthetic_data
```

Example with custom scale:

```bash
python3 -m ml.pipelines.synthetic_data \
  --output-dir data/processed/synthetic/sample \
  --seed 7 \
  --customer-count 150 \
  --products-per-category 5 \
  --lookback-days 45
```

## Characteristics

- Deterministic for a given seed.
- Reuses the same reference categories and event types as the Milestone 2 schema.
- Produces foreign-key-consistent histories across customers, browsing sessions, orders, returns, inventory, competitor prices, and price actions.
- Writes a `manifest.json` with row counts and generator configuration for quick verification.

## Verification

Run:

```bash
python3 -m unittest tests/test_synthetic_data_generator.py
```

Then inspect `manifest.json` and confirm the generated CSVs exist under the chosen output directory.
