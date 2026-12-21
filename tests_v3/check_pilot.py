"""Browser pilot, test identities and the actual local application. No external recipient."""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from check_work_orders import TestClient, app, checks, sync_playwright

from baylabor import accounts, institution, live_lookup

if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(accounts, "account", return_value="4" * 64),
        patch.object(accounts, "public_origin", return_value="https://test.invalid"),
        patch.object(live_lookup, "select", return_value=None),
        sync_playwright() as pw,
    ):
        os.environ["BAYLABOR_PILOT_DB"] = str(Path(tmp) / "pilot.db")
        os.environ["BAYLABOR_OPS_DB"] = str(Path(tmp) / "ops.db")
        institution.initialize()
        institution.permission("demo", institution.member("1" * 64), "intake")
        institution.permission("demo", institution.member("2" * 64), "review")
        browser = pw.chromium.launch(channel="msedge", headless=True)
        with TestClient(app) as api:
            for width in (390, 1440):
                checks(api, browser, width, portal=True)
        browser.close()
