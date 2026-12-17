# fleetcheck (sample app)

A small internal CLI that polls each service's `/version` endpoint, checks the
reported version against a deploy policy, and prints a status table. It exists
as a realistic target for Upgrade Scout: four pinned, outdated dependencies and
a real pytest suite.

    python -m fleetcheck services.json
