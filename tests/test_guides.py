import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_every_guide_has_a_page_and_sound_details():
    guides = json.loads((ROOT / "guides.json").read_text())["guides"]
    slugs = [g["slug"] for g in guides]
    assert len(slugs) == len(set(slugs))
    for g in guides:
        page = ROOT / "templates" / "guides" / f'{g["slug"]}.html'
        assert page.exists(), f"missing {page.name}"
        text = page.read_text()
        assert "$cta" in text and "<h1>" in text and "<script" not in text and "<iframe" not in text and "—" not in text
        assert 20 <= len(g["title"]) <= 90 and "?" not in g["title"]
        assert 60 <= len(g["description"]) <= 260
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", g["date"])
        assert 80 <= len(g["hook"]) <= 700


def test_guide_placeholders_name_real_tools():
    from string import Template
    cat = json.loads((ROOT / "catalogue.json").read_text())["categories"]
    known = {"cta"} | {"cost_" + t["slug"].replace("-", "_") for c in cat for t in c["tools"]}
    for g in json.loads((ROOT / "guides.json").read_text())["guides"]:
        text = (ROOT / "templates" / "guides" / f'{g["slug"]}.html').read_text()
        used = {m.group("named") or m.group("braced") for m in Template.pattern.finditer(text) if m.group("named") or m.group("braced")}
        assert used <= known, f'{g["slug"]} uses unknown placeholders {used - known}'
