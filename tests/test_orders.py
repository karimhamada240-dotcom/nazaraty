import tempfile
import unittest
from pathlib import Path

from db import DB, READY


class OrderLifecycle(unittest.TestCase):
    def test_cancellation_restores_one_frame_and_closes_order(self):
        with tempfile.TemporaryDirectory() as folder:
            store = DB(Path(folder) / "example.sqlite")
            try:
                customer = store.save_customer(None, "Demo", "0", "", "")
                frame = store.save_frame(None, "F01", "Demo", "blue", "M", 20, 50, 1, 0, "")
                order = store.save_order(
                    None, customer_id=customer, frame_id=frame, order_date="2026-01-01",
                    frame_price=50, lens_price=20, lens_cost=10, discount=5
                )
                store.confirm_order(order)
                self.assertEqual(store.frame(frame)["qty"], 0)
                self.assertEqual(store.order(order)["total"], 65)
                store.set_status(order, READY)
                store.cancel_order(order)
                with self.assertRaises(ValueError):
                    store.cancel_order(order)
                with self.assertRaises(ValueError):
                    store.add_payment(order, 5)
                with self.assertRaises(ValueError):
                    store.set_status(order, READY)
                self.assertEqual(store.frame(frame)["qty"], 1)
            finally:
                store.conn.close()
