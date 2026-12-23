from configuration import Configuration


def test_old_and_unknown_parameters_are_accepted():
    cfg = Configuration(ares_url="http://dead.example/ares_vreo_all.tar.gz", something_new=1)
    assert cfg.ares_url and cfg.debug is False


def test_empty_parameters_are_accepted():
    assert Configuration().ares_url is None


def test_confirmation_is_off_by_default():
    assert Configuration().confirm_new_source is False
    assert Configuration(confirm_new_source=True).confirm_new_source is True
