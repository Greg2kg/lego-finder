from pathlib import Path

from finder.catalog import load_catalog, looks_like_mix, normalize, text_matches
from finder.db import DB
from finder.models import Listing
from finder.notify import format_match

ROOT = Path(__file__).resolve().parent.parent


def test_normalize():
    assert normalize("Złoty Ludzik!") == " zloty ludzik "


def test_catalog_and_text_match(tmp_path):
    csv = tmp_path / "e.csv"
    csv.write_text(
        "id,nazwa,typ,kolor,slowa_kluczowe,uwagi,aktywny\n"
        "sw0002,Boba,minifig,,boba fett,,tak\n"
        "3001,Kostka,part,,,,tak\n"
        "x1,Wyłączony,part,,cos,,nie\n",
        encoding="utf-8",
    )
    els = load_catalog(csv)
    assert len(els) == 2
    assert [m.element_id for m in text_matches("Mix Lego, w środku Boba-Fett!", els)] == ["sw0002"]
    assert [m.element_id for m in text_matches("figurka SW0002 stan bdb", els)] == ["sw0002"]
    assert text_matches("cena 3001 zł", els) == []  # same cyfry nie dają trafień tekstowych


def test_repo_catalog_loads():
    assert load_catalog(ROOT / "rzadkie_elementy.csv")


def test_mix_filter():
    assert looks_like_mix("Klocki LEGO 5 KG luzem", ["kg"])
    assert not looks_like_mix("Lego Technic 42100", ["kg", "mix"])


def test_db(tmp_path):
    db = DB(tmp_path / "s.sqlite")
    l = Listing("olx", "1", "t", "http://x")
    assert not db.is_seen(l.key)
    db.mark_seen(l, False, 0)
    db.add_usage("gemini")
    db.add_usage("gemini")
    assert db.is_seen(l.key) and db.usage_today("gemini") == 2
    db.close()


def test_format():
    from finder.models import Match

    txt = format_match(Listing("olx", "1", "Mix <lego>", "https://olx.pl/x", price="50 zł"),
                       [Match("sw0002", "Boba", "gemini", 0.9, "widać hełm")])
    assert "&lt;lego&gt;" in txt and "90%" in txt and "https://olx.pl/x" in txt


def test_pipeline(monkeypatch, tmp_path):
    import finder.main as fm

    calls = {"send": [], "gem": 0}
    listings = [
        Listing("olx", "1", "Lego mix 3 kg, jest Mr. Gold", "u1", images=["i1"]),
        Listing("olx", "2", "Klocki lego 5 kg luzem", "u2", images=["i2"]),
        Listing("olx", "3", "Lego Technic 42100", "u3", images=["i3"]),
    ]
    monkeypatch.setattr(fm, "SOURCES", {"olx": lambda s, c: listings})
    monkeypatch.setattr(fm, "send", lambda s, t: calls["send"].append(t) or True)
    monkeypatch.setattr(fm, "download_image", lambda s, u: (b"x", "image/jpeg"))
    monkeypatch.setattr(fm, "brickognize", lambda *a: [])

    def fake_gemini(s, imgs, els, model, conf, refs=()):
        from finder.models import Match
        calls["gem"] += 1
        return [Match("", "Mr. Gold (złota figurka)", "gemini", 0.9, "złota figurka")]

    monkeypatch.setattr(fm, "gemini", fake_gemini)
    monkeypatch.setattr(fm.time, "sleep", lambda x: None)
    cfg = fm.load_config()
    cfg["plik_bazy"] = str(tmp_path / "s.sqlite")
    csv = tmp_path / "e.csv"
    csv.write_text("id,nazwa,slowa_kluczowe,zdjecie\n,Mr. Gold (złota figurka),mr gold,http://wzorzec\n", encoding="utf-8")
    cfg["plik_elementow"] = str(csv)
    cfg["zrodla"] = {"olx": {"wlaczone": True}}
    # 1. przebieg: start bazy - tylko dopasowania tekstowe
    fm.run(cfg)
    assert len(calls["send"]) == 1 and calls["gem"] == 0
    # 2. przebieg: nowe ogłoszenie typu mix -> analiza zdjęć
    listings.append(Listing("olx", "4", "Mix figurek lego", "u4", images=["i4"]))
    fm.run(cfg)
    assert len(calls["send"]) == 2 and calls["gem"] == 1
    # 3. przebieg: nic nowego
    fm.run(cfg)
    assert len(calls["send"]) == 2
    import json
    summary = json.loads((tmp_path / "ostatni_przebieg.json").read_text(encoding="utf-8"))
    assert summary["zrodla"]["olx"]["pobrane"] == 4 and summary["gemini_wywolan"] == 0


def test_vinted_parse():
    from finder.sources import vinted

    class R:
        status_code = 200
        headers = {"X-Anon-Id": "anon1"}
        text = '{"CSRF_TOKEN":"tok"}'

        def __init__(self, data=None): self.data = data
        def raise_for_status(self): pass
        def json(self): return self.data

    class S:
        cookies = {}

        def get(self, url, **kw):
            if "api" not in url:
                return R()
            return R({"items": [{"id": 5, "title": "Lego mix", "url": "https://www.vinted.pl/items/5-lego",
                                 "price": {"amount": "20.0", "currency_code": "PLN"},
                                 "photo": {"url": "a.jpg", "full_size_url": "b.jpg"}}]})

    out = vinted.fetch(S(), {"queries": ["lego mix", "lego"]})
    assert vinted._bootstrap(S())["X-Anon-Id"] == "anon1"
    assert len(out) == 1 and out[0].price == "20.0 PLN" and out[0].images == ["b.jpg"]
