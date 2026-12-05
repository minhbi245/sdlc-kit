import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from orders import export_orders_csv, order_total


class OrdersTest(unittest.TestCase):
    def test_order_total_rounds_each_line(self):
        lines = [{"price": 10333, "quantity": 3, "discount_rate": 0.1}, {"price": 999, "quantity": 1}]
        self.assertEqual(order_total(lines), 27899 + 999)

    def test_export_stops_at_limit(self):
        orders = [{"order_id": i, "created": "2026-11-01", "amount": 1000, "payment_status": "paid"} for i in range(150)]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "orders.csv")
            self.assertEqual(export_orders_csv(orders, path), 100)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(len(list(csv.DictReader(fh))), 100)


if __name__ == "__main__":
    unittest.main()
