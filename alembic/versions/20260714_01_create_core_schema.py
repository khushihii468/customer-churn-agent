"""create core retailiq schema

Revision ID: 20260714_01
Revises: 
Create Date: 2026-07-14 18:10:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260714_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("category_id", sa.Integer(), primary_key=True),
        sa.Column("category_name", sa.String(length=100), nullable=False),
        sa.Column("parent_category_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["parent_category_id"], ["categories.category_id"], ondelete="SET NULL"),
        sa.UniqueConstraint("category_name"),
    )
    op.create_table(
        "customers",
        sa.Column("customer_id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("acquisition_channel", sa.String(length=50), nullable=True),
        sa.Column("device_preference", sa.String(length=20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_customers_email", "customers", ["email"], unique=False)

    op.create_table(
        "event_types",
        sa.Column("event_type_id", sa.Integer(), primary_key=True),
        sa.Column("event_name", sa.String(length=50), nullable=False),
        sa.UniqueConstraint("event_name"),
    )
    op.create_table(
        "products",
        sa.Column("product_id", sa.Integer(), primary_key=True),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("base_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("launch_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.ForeignKeyConstraint(["category_id"], ["categories.category_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("sku"),
    )
    op.create_index("ix_products_category_id", "products", ["category_id"], unique=False)
    op.create_index("ix_products_sku", "products", ["sku"], unique=False)

    op.create_table(
        "sessions",
        sa.Column("session_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("session_start", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("session_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_type", sa.String(length=20), nullable=True),
        sa.Column("traffic_source", sa.String(length=50), nullable=True),
        sa.Column("landing_page", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.customer_id"], ondelete="SET NULL"),
    )
    op.create_index("ix_sessions_session_start", "sessions", ["session_start"], unique=False)

    op.create_table(
        "orders",
        sa.Column("order_id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("order_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("order_status", sa.String(length=20), nullable=False),
        sa.Column("gross_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("net_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("shipping_amount", sa.Numeric(12, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("payment_method", sa.String(length=30), nullable=True),
        sa.Column("coupon_code", sa.String(length=50), nullable=True),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.customer_id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_orders_customer_id", "orders", ["customer_id"], unique=False)
    op.create_index("ix_orders_order_ts", "orders", ["order_ts"], unique=False)

    op.create_table(
        "competitor_prices",
        sa.Column("competitor_price_id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("competitor_name", sa.String(length=100), nullable=False),
        sa.Column("capture_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("competitor_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("shipping_cost", sa.Numeric(12, 2), nullable=True),
        sa.Column("promo_flag", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("availability_status", sa.String(length=30), nullable=True),
        sa.ForeignKeyConstraint(["product_id"], ["products.product_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_competitor_prices_capture_ts", "competitor_prices", ["capture_ts"], unique=False)
    op.create_index("ix_competitor_prices_product_id", "competitor_prices", ["product_id"], unique=False)

    op.create_table(
        "inventory_snapshots",
        sa.Column("snapshot_id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("snapshot_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("on_hand_qty", sa.Integer(), nullable=False),
        sa.Column("reserved_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("days_of_cover", sa.Numeric(8, 2), nullable=True),
        sa.ForeignKeyConstraint(["product_id"], ["products.product_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_inventory_snapshots_product_id", "inventory_snapshots", ["product_id"], unique=False)
    op.create_index("ix_inventory_snapshots_snapshot_ts", "inventory_snapshots", ["snapshot_ts"], unique=False)

    op.create_table(
        "order_items",
        sa.Column("order_item_id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("list_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("sold_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("item_discount_amount", sa.Numeric(12, 2), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["order_id"], ["orders.order_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.product_id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"], unique=False)
    op.create_index("ix_order_items_product_id", "order_items", ["product_id"], unique=False)

    op.create_table(
        "price_actions",
        sa.Column("price_action_id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("action_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("segment_id", sa.Integer(), nullable=True),
        sa.Column("price_offered", sa.Numeric(12, 2), nullable=False),
        sa.Column("discount_pct", sa.Numeric(5, 2), nullable=True),
        sa.Column("decision_context", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("model_version", sa.String(length=50), nullable=False),
        sa.Column("decision_type", sa.String(length=30), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.customer_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.product_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_price_actions_action_ts", "price_actions", ["action_ts"], unique=False)
    op.create_index("ix_price_actions_customer_id", "price_actions", ["customer_id"], unique=False)
    op.create_index("ix_price_actions_product_id", "price_actions", ["product_id"], unique=False)

    op.create_table(
        "returns",
        sa.Column("return_id", sa.Integer(), primary_key=True),
        sa.Column("order_item_id", sa.Integer(), nullable=False),
        sa.Column("return_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("return_qty", sa.Integer(), nullable=False),
        sa.Column("return_reason", sa.String(length=100), nullable=True),
        sa.Column("refund_amount", sa.Numeric(12, 2), nullable=False),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.order_item_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_returns_order_item_id", "returns", ["order_item_id"], unique=False)

    op.create_table(
        "session_events",
        sa.Column("event_id", sa.Integer(), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("event_type_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("event_ts", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("page_type", sa.String(length=50), nullable=True),
        sa.Column("referrer", sa.String(length=255), nullable=True),
        sa.Column("search_query", sa.Text(), nullable=True),
        sa.Column("price_seen", sa.Numeric(12, 2), nullable=True),
        sa.Column("discount_seen_pct", sa.Numeric(5, 2), nullable=True),
        sa.Column("position_in_list", sa.Integer(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.customer_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["event_type_id"], ["event_types.event_type_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.product_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.session_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_session_events_customer_id", "session_events", ["customer_id"], unique=False)
    op.create_index("ix_session_events_event_ts", "session_events", ["event_ts"], unique=False)
    op.create_index("ix_session_events_product_id", "session_events", ["product_id"], unique=False)
    op.create_index("ix_session_events_session_id", "session_events", ["session_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_session_events_session_id", table_name="session_events")
    op.drop_index("ix_session_events_product_id", table_name="session_events")
    op.drop_index("ix_session_events_event_ts", table_name="session_events")
    op.drop_index("ix_session_events_customer_id", table_name="session_events")
    op.drop_table("session_events")
    op.drop_index("ix_returns_order_item_id", table_name="returns")
    op.drop_table("returns")
    op.drop_index("ix_price_actions_product_id", table_name="price_actions")
    op.drop_index("ix_price_actions_customer_id", table_name="price_actions")
    op.drop_index("ix_price_actions_action_ts", table_name="price_actions")
    op.drop_table("price_actions")
    op.drop_index("ix_order_items_product_id", table_name="order_items")
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_inventory_snapshots_snapshot_ts", table_name="inventory_snapshots")
    op.drop_index("ix_inventory_snapshots_product_id", table_name="inventory_snapshots")
    op.drop_table("inventory_snapshots")
    op.drop_index("ix_competitor_prices_product_id", table_name="competitor_prices")
    op.drop_index("ix_competitor_prices_capture_ts", table_name="competitor_prices")
    op.drop_table("competitor_prices")
    op.drop_index("ix_orders_order_ts", table_name="orders")
    op.drop_index("ix_orders_customer_id", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_sessions_session_start", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_products_sku", table_name="products")
    op.drop_index("ix_products_category_id", table_name="products")
    op.drop_table("products")
    op.drop_table("event_types")
    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_table("customers")
    op.drop_table("categories")
