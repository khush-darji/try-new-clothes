"""The committed OpenAPI snapshot must match the API, so the TS contract check sees real models."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_openapi.py"


def test_openapi_snapshot_is_current() -> None:
    spec = importlib.util.spec_from_file_location("export_openapi", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.SNAPSHOT.read_text() == module.render(), (
        "packages/shared/openapi.json is stale: run `npm run contract:update` and commit it"
    )
