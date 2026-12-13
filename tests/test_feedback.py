import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from app.main import MainWindow


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.window = Mock()
        self.window.feedback_kind.currentText.return_value = "Bug report"
        self.window.feedback_title.text.return_value = "Clip & export"
        self.window.feedback_details.toPlainText.return_value = "Example + details"

    @patch("app.main.QDesktopServices")
    def test_review_opens_prefilled_issue_only(self, desktop):
        MainWindow._share_feedback(self.window, True)
        url = urlsplit(bytes(desktop.openUrl.call_args.args[0].toEncoded()).decode())
        self.assertEqual((url.scheme, url.netloc, url.path),
                         ("https", "github.com", "/IGN1TE/VODRIFT/issues/new"))
        self.assertEqual(parse_qs(url.query), {"title": ["[Bug report] Clip & export"],
                                              "body": ["Example + details"]})

    @patch("app.main.QDesktopServices")
    def test_empty_or_oversized_draft_stays_local(self, desktop):
        for draft in (" ", "x" * 2100):
            self.window.feedback_details.toPlainText.return_value = draft
            MainWindow._share_feedback(self.window, True)
        desktop.openUrl.assert_not_called()

    @patch("app.main.QDesktopServices")
    @patch("app.main.QApplication")
    def test_copy_is_local(self, app, desktop):
        MainWindow._share_feedback(self.window, False)
        app.clipboard.return_value.setText.assert_called_once_with(
            "[Bug report] Clip & export\n\nExample + details")
        desktop.openUrl.assert_not_called()
