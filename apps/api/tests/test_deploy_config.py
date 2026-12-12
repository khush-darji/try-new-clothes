"""Guards for the deploy pipeline files (TNC-41): they exist, skip when unconfigured, and hold no secrets."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ["deploy-api.yml", "deploy-web.yml", "deploy-mobile.yml"]


def test_workflows_skip_when_unconfigured_and_hold_no_secrets():
    for name in WORKFLOWS:
        text = (ROOT / ".github" / "workflows" / name).read_text()
        assert "skipping" in text, name
        assert "steps.cfg.outputs.enabled" in text, name
        # credentials only ever come from secrets./vars. contexts, never literals
        assert not re.search(r"(AKIA|-----BEGIN|ghp_|sk-ant-)", text), name
    assert "id-token: write" in (ROOT / ".github/workflows/deploy-api.yml").read_text()


def test_dockerfile_runs_non_root_on_cloud_run_port():
    text = (ROOT / "apps/api/Dockerfile").read_text()
    assert "USER tnc" in text
    assert "${PORT}" in text
    assert "alembic upgrade head" in text


def test_eas_profiles_cover_internal_and_store_tracks():
    eas = json.loads((ROOT / "apps/mobile/eas.json").read_text())
    assert {"development", "preview", "production"} <= set(eas["build"])
    assert eas["submit"]["production"]["android"]["track"] == "internal"
