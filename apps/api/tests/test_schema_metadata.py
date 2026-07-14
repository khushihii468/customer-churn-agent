from retailiq_api.db.base import Base


def test_core_tables_are_registered() -> None:
    expected_tables = {
        "categories",
        "competitor_prices",
        "customers",
        "event_types",
        "inventory_snapshots",
        "order_items",
        "orders",
        "price_actions",
        "products",
        "returns",
        "session_events",
        "sessions",
    }

    assert expected_tables.issubset(Base.metadata.tables.keys())
