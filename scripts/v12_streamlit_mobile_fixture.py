"""Run the actual Streamlit mobile shell with a test scoreboard and guest session."""

import os
import runpy
from unittest.mock import patch

from v12_mobile_qa import ROOT, fixture


if os.environ.get("HOOPZARO_V12_MOBILE_FIXTURE") != "1":
    raise RuntimeError("The mobile smoke entrypoint requires isolated fixture mode")

scoreboard = fixture()["home"]
import bestbets_custom_screen as screen

scoreboard = {**scoreboard, "free_schema": screen.SCHEMA, "source": "mobile-shell-qa-fixture"}
with patch.multiple(
    screen,
    _safe_centre_live=lambda: scoreboard,
    auth_context=lambda: {"role": "guest", "configured": False, "logged_in": False},
    current_role=lambda: "guest",
    current_principal=lambda: "guest",
    premium_entitled=lambda: False,
    premium_checkout_url=lambda: "",
):
    runpy.run_path(str(ROOT / "app.py"), run_name="__main__")
