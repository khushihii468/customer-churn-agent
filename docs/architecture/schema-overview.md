# RetailIQ Core Schema Overview

Milestone 2 introduces the first production-oriented relational schema for churn, demand, and pricing workflows.

## Core entity groups

- `customers`: customer master records and acquisition context.
- `categories`, `products`: product catalog and category hierarchy.
- `sessions`, `session_events`, `event_types`: clickstream and micro-behavior capture.
- `orders`, `order_items`, `returns`: transaction and post-purchase outcomes.
- `inventory_snapshots`, `competitor_prices`, `price_actions`: pricing context and decision logging.

## Why this schema now

- It is sufficient for synthetic data generation in the next milestone.
- It supports both churn features and pricing features from the same operational history.
- It creates a clean Alembic baseline before feature tables and model outputs are introduced later.
