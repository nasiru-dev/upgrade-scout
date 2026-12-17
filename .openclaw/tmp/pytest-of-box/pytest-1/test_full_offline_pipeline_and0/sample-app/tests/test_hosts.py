from fleetcheck.hosts import ascii_host


def test_idn_host_is_punycoded():
    assert ascii_host("https://münchen-edge.example/version") == "xn--mnchen-edge-thb.example"


def test_ascii_host_unchanged():
    assert ascii_host("https://billing.internal.example/v") == "billing.internal.example"
