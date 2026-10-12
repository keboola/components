import dacite

from configuration import Settings


def test_load_preserves_non_ascii_characters():
    cfg = dacite.from_dict(Settings, {"file_path": "Moje testovací složka s nabodeníčky/*"})
    assert cfg.file_path == "Moje testovací složka s nabodeníčky/*"


def test_include_subfolders_defaults_to_true_for_existing_configs():
    """Backwards compatibility guard.

    Configurations saved before this option existed have no `include_subfolders`
    key, and they must keep recursing into subfolders exactly as before.
    """
    cfg = dacite.from_dict(Settings, {"file_path": "reports/rates/forecast.xlsx"})
    assert cfg.include_subfolders is True


def test_include_subfolders_can_be_disabled():
    cfg = dacite.from_dict(Settings, {"file_path": "reports/rates/forecast.xlsx", "include_subfolders": False})
    assert cfg.include_subfolders is False


def test_unknown_keys_do_not_break_loading():
    # dacite runs in non-strict mode, so a future/unknown key must not raise.
    cfg = dacite.from_dict(Settings, {"file_path": "*", "some_future_option": True})
    assert cfg.file_path == "*"
    assert cfg.include_subfolders is True
