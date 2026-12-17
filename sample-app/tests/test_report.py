from fleetcheck.report import render


def test_render_github_table():
    out = render([{"name": "billing", "host": "billing.example", "version": "2.5.1", "ok": True},
                  {"name": "edge", "host": "edge.example", "version": "0.9", "ok": False}])
    lines = out.splitlines()
    assert lines[0].startswith("| service")
    assert "OUT OF POLICY" in lines[3]
    assert len(lines) == 4
