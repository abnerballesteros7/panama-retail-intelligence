from src.demo_auth import credentials_match


def test_shared_demo_credentials_match_case_insensitive_email():
    assert credentials_match(
        " DEMO@PRI.LOCAL ",
        "correct horse battery staple",
        "demo@pri.local",
        "correct horse battery staple",
    )


def test_shared_demo_credentials_reject_wrong_password():
    assert not credentials_match(
        "demo@pri.local", "wrong", "demo@pri.local", "right"
    )


def test_shared_demo_credentials_reject_wrong_email():
    assert not credentials_match(
        "other@pri.local", "right", "demo@pri.local", "right"
    )


def test_shared_demo_credentials_fail_closed_when_unconfigured():
    assert not credentials_match("demo@pri.local", "x", "demo@pri.local", "")
