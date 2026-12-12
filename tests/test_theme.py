from app.ui.theme import build_stylesheet, effective_theme_name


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
