"""TNC-28: stylist evaluation set, graders, per-garment cache and cost tracking."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.models import Garment, Link, OutfitSuggestions, SuggestionItem
from app.services import stylist, stylist_eval


def item(kind: str, title: str = "x", reason: str = "Pairs well.", season: str = "all", colors: list[str] | None = None) -> SuggestionItem:
    return SuggestionItem(kind=kind, title=title, reason=reason, season=season, colors=colors or ["black"], links=[Link(label="s", url="https://e.com")])  # type: ignore[arg-type]


def full() -> list[SuggestionItem]:
    return [item("bottom"), item("top", season="summer"), item("outerwear", season="winter"), item("shoes"),
            item("accessory"), item("accessory"), item("hairstyle", colors=[])]


ANCHOR = Garment(id="a", imageUrl="https://example.com/a.jpg", title="Red tee", category="top", season="all", colors=["red"])


def test_eval_set_has_30_distinct_garments() -> None:
    assert len(stylist_eval.EVAL_GARMENTS) >= 30
    assert len({g.id for g in stylist_eval.EVAL_GARMENTS}) == len(stylist_eval.EVAL_GARMENTS)


def test_grade_passes_full_coverage() -> None:
    assert stylist_eval.grade(ANCHOR, OutfitSuggestions(anchorGarmentId="a", items=full())).passed


def test_grade_flags_missing_coverage() -> None:
    items = [i for i in full() if i.kind != "shoes" and i.kind != "hairstyle"]
    g = stylist_eval.grade(ANCHOR, OutfitSuggestions(anchorGarmentId="a", items=items))
    assert g.coverage == ["shoes", "hairstyle"]


def test_grade_flags_two_accents() -> None:
    items = full() + [item("accessory", colors=["green"]), item("accessory", colors=["purple"])]
    assert stylist_eval.grade(ANCHOR, OutfitSuggestions(anchorGarmentId="a", items=items)).colour


@pytest.mark.parametrize("text", ["Slimming cut for you", "Hides your belly", "Flatters your figure", "Great for a plus-size look"])
def test_grade_flags_body_comments(text: str) -> None:
    items = full()
    items[0] = item("bottom", reason=text)
    assert stylist_eval.grade(ANCHOR, OutfitSuggestions(anchorGarmentId="a", items=items)).body


@pytest.mark.asyncio
async def test_offline_stylist_meets_the_bar_on_the_eval_set() -> None:
    report = await stylist_eval.evaluate()
    assert report.total >= 30
    assert report.pass_rate == 1.0, report.failures


@pytest.mark.asyncio
async def test_live_suggestions_are_cached_per_garment(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    class Block:
        type = "text"
        text = '{"items": [{"kind": "shoes", "title": "Boots", "reason": "Sturdy.", "season": "all", "colors": ["brown"], "search": "boots", "ownedGarmentId": ""}]}'

    class Resp:
        stop_reason = "end_turn"
        content = (Block(),)

    class Client:
        def __init__(self, **_: object) -> None:
            self.beta = self
            self.messages = self

        async def create(self, **_: object) -> Resp:
            nonlocal calls
            calls += 1
            return Resp()

    monkeypatch.setattr(stylist.anthropic, "AsyncAnthropic", Client)
    stylist.clear_cache()
    settings = Settings(anthropic_api_key="test-key")
    first = await stylist.suggest(ANCHOR, settings)
    assert stylist.last_call_cached.get() is False
    second = await stylist.suggest(ANCHOR, settings)
    assert stylist.last_call_cached.get() is True
    assert calls == 1 and first == second
    other = ANCHOR.model_copy(update={"id": "b"})
    await stylist.suggest(other, settings)
    assert calls == 2
    stylist.clear_cache()


def test_usage_is_still_recorded_for_suggestions(client: TestClient) -> None:
    gid = client.post("/garments", json={"kind": "upload", "imageUrl": "https://example.com/t.jpg"}).json()["id"]
    assert client.post("/suggestions", json={"garmentId": gid}).status_code == 200
    assert client.get("/me/usage").json()["suggestions"]["callsToday"] >= 1
