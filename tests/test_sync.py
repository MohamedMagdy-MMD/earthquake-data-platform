from unittest import TestCase
from unittest.mock import Mock
from datetime import timedelta
from src.sync import fetch, START


class TestFetch(TestCase):
    def read(self, *pages):
        session = Mock()
        session.get.side_effect = pages
        return fetch(session, START, START+timedelta(days=1), START)

    def page(self, rows):
        page = Mock(status_code=200)
        page.json.return_value = {"features": rows}
        return page

    def test_empty(self):
        self.assertEqual(self.read(Mock(status_code=204)), [])

    def test_split(self):
        self.assertEqual(self.read(self.page([0]*10000),self.page([1]),self.page([2])),[1,2])

    def test_shape(self):
        with self.assertRaises(ValueError):
            self.read(self.page({}))
