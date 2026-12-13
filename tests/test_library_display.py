import unittest

from app.main import MainWindow


class LibraryDisplayTests(unittest.TestCase):
    def test_duration_formatter_when_called_from_a_window(self):
        # Access through a lightweight instance to exercise method binding without Qt startup.
        window = MainWindow.__new__(MainWindow)
        self.assertEqual(window._duration(3762), "01:02:42")
        self.assertEqual(window._duration(None), "—")
