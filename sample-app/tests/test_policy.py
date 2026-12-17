from fleetcheck.policy import meets_policy, newest


def test_in_policy():
    assert meets_policy("2.5.1", ">=2.4,<3")


def test_out_of_policy():
    assert not meets_policy("3.0.0", ">=2.4,<3")


def test_garbage_version_is_out_of_policy():
    assert not meets_policy("not-a-version", ">=1")


def test_newest_uses_pep440_ordering():
    assert newest(["1.9", "1.10", "1.10rc1"]) == "1.10"
