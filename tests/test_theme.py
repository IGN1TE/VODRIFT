from app.ui.theme import build_stylesheet, effective_theme_name


class FakeStyleHints:
    def __init__(self, scheme):
        self._scheme = scheme

    def colorScheme(self):
        return self._scheme


class FakeApplication:
    def __init__(self, scheme):
        self._hints = FakeStyleHints(scheme)

    def styleHints(self):
        return self._hints


def test_all_named_themes_have_distinct_stylesheets():
    styles = {
        name: build_stylesheet(name)
        for name in ("Midnight", "Snow", "Matrix", "Neon")
    }
    assert len(set(styles.values())) == 4
    assert all("QMainWindow" in stylesheet for stylesheet in styles.values())


def test_unknown_theme_falls_back_to_midnight():
    assert build_stylesheet("not-a-theme") == build_stylesheet("Midnight")
    assert effective_theme_name("not-a-theme") == "Midnight"


def test_system_theme_without_application_falls_back_safely():
    assert effective_theme_name("System") == "Midnight"


def test_system_theme_tracks_light_and_dark_platform_schemes():
    assert effective_theme_name("System", FakeApplication(Qt.ColorScheme.Light)) == "Snow"
    assert effective_theme_name("System", FakeApplication(Qt.ColorScheme.Dark)) == "Midnight"


def test_system_theme_unknown_platform_scheme_falls_back_to_midnight():
    assert effective_theme_name("System", FakeApplication(Qt.ColorScheme.Unknown)) == "Midnight"


def test_system_theme_handles_unavailable_platform_style_hints():
    class BrokenApplication:
        def styleHints(self):
            raise RuntimeError("platform style hints unavailable")

    assert effective_theme_name("System", BrokenApplication()) == "Midnight"


# Import Qt only in tests so the fake platform adapter stays explicit.
from PySide6.QtCore import Qt
