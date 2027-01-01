from datetime import timedelta
from unittest import TestCase
from unittest.mock import Mock

from src.sync import START, fetch


class TestLimits(TestCase):
    def test_limit_error_splits_window(self):
        client = Mock()
        client.get.side_effect = [Mock(status_code=400, text="limit exceeded"),
                                  Mock(status_code=204), Mock(status_code=204)]
        self.assertEqual(fetch(client, START, START+timedelta(hours=1), START), [])
        first, left, right = [c.kwargs["params"] for c in client.get.call_args_list]
        self.assertEqual(left["endtime"], right["starttime"])
        self.assertEqual(first["updatedafter"], right["updatedafter"])

    def test_refuse_truncation(self):
        client = Mock()
        client.get.return_value = Mock(status_code=400, text="limit exceeded")
        with self.assertRaisesRegex(ValueError, "safely split"):
            fetch(client, START, START+timedelta(minutes=1), START)

    def test_unrelated_error_propagates(self):
        client = Mock()
        client.get.return_value = Mock(status_code=400, text="invalid date")
        client.get.return_value.raise_for_status.side_effect = RuntimeError("invalid date")
        with self.assertRaisesRegex(RuntimeError, "invalid date"):
            fetch(client, START, START+timedelta(hours=1), START)
