from __future__ import annotations

import unittest

import pandas as pd

from ml.features.retail_rfm import build_rfm_dataset, build_rfm_snapshot
from ml.pipelines.online_retail import WORKBOOK_COLUMNS, build_purchase_invoices


def transaction(invoice_id, customer_id=101, day="2011-01-01", quantity=1, price=10, stock="A"):
    return (invoice_id, stock, "Item", quantity, day, price, customer_id, "United Kingdom")


def invoice_table(rows):
    invoices = pd.DataFrame(rows, columns=["customer_id", "invoice_id", "invoice_date", "purchase_spend_gbp"])
    invoices["invoice_date"] = pd.to_datetime(invoices["invoice_date"])
    return invoices


class PurchaseInvoiceTest(unittest.TestCase):
    def test_aggregates_lines_and_audits_exclusions(self):
        first = transaction(10, quantity=2)
        lines = pd.DataFrame([
            first,
            first,
            transaction("10", customer_id="101.0", quantity=3, price=4, stock="B"),
            transaction("c11", customer_id=None),
            transaction(12, customer_id=None),
            transaction(13, quantity=-1),
            transaction(14, price=0),
            transaction(None),
            transaction(15, day="invalid"),
        ], columns=list(WORKBOOK_COLUMNS.values()))

        invoices, audit = build_purchase_invoices(lines)

        self.assertEqual(invoices[["customer_id", "invoice_id", "purchase_spend_gbp"]].values.tolist(), [["101", "10", 32.0]])
        self.assertEqual(audit["missing_by_column"]["customer_id"], 2)
        self.assertEqual(audit["cancellation_lines"], 1)
        self.assertEqual(audit["qualifying_purchase_lines"], 2)
        self.assertEqual(audit["removed_lines_by_first_reason"], {
            "exact_duplicates": 1,
            "cancellations": 1,
            "missing_or_invalid_customer": 1,
            "missing_invoice_or_invalid_date": 2,
            "nonpositive_or_invalid_quantity_or_price": 2,
            "invoice_lines_on_conflicting_later_dates": 0,
        })

    def test_multiple_lines_with_different_timestamps_on_one_day_form_one_invoice(self):
        lines = pd.DataFrame([
            transaction(10, day="2011-01-01 12:30", quantity=2),
            transaction(10, day="2011-01-01 12:45", price=3, stock="B"),
        ], columns=list(WORKBOOK_COLUMNS.values()))

        invoices, _ = build_purchase_invoices(lines)

        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices.iloc[0]["invoice_date"], pd.Timestamp("2011-01-01"))
        self.assertEqual(invoices.iloc[0]["purchase_spend_gbp"], 23.0)

    def test_conflicting_later_date_cannot_change_an_existing_invoice(self):
        lines = pd.DataFrame([
            transaction(10, day="2011-01-01"),
            transaction(10, day="2011-01-02"),
            transaction(11, day="2011-01-02"),
        ], columns=list(WORKBOOK_COLUMNS.values()))

        invoices, audit = build_purchase_invoices(lines)

        first = invoices.iloc[0]
        self.assertEqual(first["invoice_id"], "10")
        self.assertEqual(first["invoice_date"], pd.Timestamp("2011-01-01"))
        self.assertEqual(first["purchase_spend_gbp"], 10.0)
        self.assertEqual(audit["removed_lines_by_first_reason"]["invoice_lines_on_conflicting_later_dates"], 1)


class RetailRfmTest(unittest.TestCase):
    def setUp(self):
        self.as_of = pd.Timestamp("2011-07-01")
        self.coverage_start = self.as_of - pd.Timedelta(days=180)
        self.coverage_end = self.as_of + pd.Timedelta(days=90)
        self.history = invoice_table([
            ("repeat", "1", self.coverage_start, 100),
            ("repeat", "2", self.as_of - pd.Timedelta(days=90), 20),
            ("repeat", "3", self.as_of - pd.Timedelta(days=1), 30),
            ("inactive", "4", self.coverage_start, 10),
            ("inactive", "5", "2011-02-01", 20),
            ("one_order", "6", "2011-06-01", 100),
            ("one_order", "7", self.coverage_start - pd.Timedelta(days=1), 100),
        ])

    def test_historical_windows_and_repeat_customer_cohort(self):
        rows = build_rfm_snapshot(self.history, self.as_of).set_index("customer_id")
        self.assertEqual(set(rows.index), {"repeat", "inactive"})
        self.assertEqual(rows.loc["repeat", ["recency_days", "frequency_90d", "monetary_90d_gbp"]].tolist(), [1, 2, 50])
        self.assertEqual(rows.loc["inactive", ["frequency_90d", "monetary_90d_gbp"]].tolist(), [0, 0])

    def test_future_invoices_only_change_labels(self):
        future = invoice_table([
            ("repeat", "8", self.as_of, 10_000),
            ("inactive", "9", self.coverage_end, 10_000),
            ("one_order", "10", self.coverage_end - pd.Timedelta(days=1), 10_000),
        ])
        invoices = pd.concat([self.history, future], ignore_index=True)
        original = build_rfm_dataset(self.history, self.coverage_start, self.coverage_end)
        with_future = build_rfm_dataset(invoices, self.coverage_start, self.coverage_end)

        pd.testing.assert_frame_equal(original.drop(columns="churn_label"), with_future.drop(columns="churn_label"))
        self.assertEqual(with_future.set_index("customer_id")["churn_label"].to_dict(), {"inactive": 1, "repeat": 0})

    def test_skips_snapshots_with_incomplete_windows(self):
        with self.assertRaisesRegex(ValueError, "complete history"):
            build_rfm_dataset(self.history, self.coverage_start, self.coverage_end - pd.Timedelta(days=1))
        with self.assertRaisesRegex(ValueError, "complete history"):
            build_rfm_dataset(self.history, self.coverage_start + pd.Timedelta(days=1), self.coverage_end)


if __name__ == "__main__":
    unittest.main()
