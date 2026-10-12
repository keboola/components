from configuration import Configuration


def test_configuration_requires_username():
    cfg = Configuration(authorization={"username": "admin@mycompany|US"})
    assert cfg.authorization.username == "admin@mycompany|US"


def test_configuration_username_defaults_empty():
    cfg = Configuration()
    assert cfg.authorization.username == ""
