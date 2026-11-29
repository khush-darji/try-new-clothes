"""Write the API's OpenAPI spec to packages/shared/openapi.json (the TS <-> Python contract).

Run after changing API models: npm run contract:update
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app

SNAPSHOT = Path(__file__).resolve().parents[3] / "packages" / "shared" / "openapi.json"


def render() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    SNAPSHOT.write_text(render())
    print(f"wrote {SNAPSHOT}")
