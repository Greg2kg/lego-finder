"""Główny przebieg: pobierz ogłoszenia → odfiltruj stare → sprawdź tekst i zdjęcia → powiadom."""
import argparse
import json
import logging
import sys
import time

from .catalog import id_lookup, load_catalog, looks_like_mix, text_matches
from .config import ROOT, load_config
from .db import DB
from .http import download_image, session
from .notify import format_match, send
from .sources import SOURCES
from .vision import brickognize, gemini

log = logging.getLogger("finder")


class _Collector(logging.Handler):
    """Zbiera ostrzeżenia z przebiegu, żeby zapisać je w data/ostatni_przebieg.json."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.items = []

    def emit(self, record):
        if len(self.items) < 50:
            self.items.append(f"{record.name}: {record.getMessage()}"[:400])


_REFS = None


def load_refs(s, elements, limit: int) -> list:
    """Zdjęcia wzorcowe z kolumny `zdjecie` (plik w repo albo adres URL). Wczytywane raz na przebieg."""
    global _REFS
    if _REFS is not None:
        return _REFS
    _REFS = []
    for el in elements:
        for src in el.ref_images:
            if len(_REFS) >= limit:
                return _REFS
            if src.startswith("http"):
                data, mime = download_image(s, src)
            else:
                path = ROOT / src
                data = path.read_bytes() if path.is_file() else None
                mime = "image/png" if src.lower().endswith(".png") else "image/jpeg"
            if data:
                _REFS.append((el, data, mime))
            else:
                log.warning("Nie wczytano zdjęcia wzorcowego %s (%s)", src, el.name)
    return _REFS


def analyze_images(s, listing, cfg, elements, lookup, db, budget) -> tuple:
    vcfg = cfg.get("rozpoznawanie", {})
    max_imgs = int(vcfg.get("zdjec_na_ogloszenie", 4))
    images = []
    for url in listing.images[:max_imgs]:
        data, mime = download_image(s, url)
        if data:
            images.append((data, mime, url))
    matches = []

    if vcfg.get("brickognize", True):
        for data, mime, url in images:
            if budget["brickognize"] <= 0:
                break
            budget["brickognize"] -= 1
            db.add_usage("brickognize")
            matches += brickognize(s, data, mime, lookup, float(vcfg.get("brickognize_min_pewnosc", 0.8)), url)
            time.sleep(0.5)

    gem_day = int(vcfg.get("gemini_dziennie", 200))
    if (
        not matches
        and vcfg.get("gemini", True)
        and images
        and budget["gemini"] > 0
        and db.usage_today("gemini") < gem_day
    ):
        budget["gemini"] -= 1
        db.add_usage("gemini")
        matches += gemini(
            s, images, elements, vcfg.get("gemini_model", ["gemini-flash-latest"]),
            float(vcfg.get("gemini_min_pewnosc", 0.7)),
            load_refs(s, elements, int(vcfg.get("gemini_max_wzorcow", 10))),
        )
        time.sleep(float(vcfg.get("gemini_przerwa_s", 5)))
    return matches, len(images)


def should_analyze(title: str, full_text: str, cfg: dict) -> bool:
    """Marek szuka elementów Star Wars: pomijamy inne serie, analizujemy mixy, figurki i Star Wars."""
    star_wars = looks_like_mix(full_text, cfg.get("slowa_star_wars", []))
    if not star_wars and looks_like_mix(title, cfg.get("inne_serie", [])):
        return False
    return (
        looks_like_mix(title, cfg.get("slowa_star_wars", []))
        or looks_like_mix(title, cfg.get("slowa_mix", []))
        or looks_like_mix(title, cfg.get("slowa_figurki", []))
    )


def dedupe(matches: list) -> list:
    best = {}
    for m in matches:
        k = m.element_id or m.element_name
        if k not in best or m.confidence > best[k].confidence:
            best[k] = m
    return list(best.values())


def run(cfg: dict) -> int:
    global _REFS
    _REFS = None
    s = session()
    elements = load_catalog(ROOT / cfg.get("plik_elementow", "rzadkie_elementy.csv"))
    lookup = id_lookup(elements)
    log.info("Wczytano %d rzadkich elementów", len(elements))
    db = DB(ROOT / cfg.get("plik_bazy", "data/seen.sqlite"))

    vcfg = cfg.get("rozpoznawanie", {})
    budget = {
        "brickognize": int(vcfg.get("brickognize_na_przebieg", 60)),
        "gemini": int(vcfg.get("gemini_na_przebieg", 15)),
    }
    deadline = time.time() + float(cfg.get("max_czas_przebiegu_min", 8)) * 60
    exclude_words = cfg.get("slowa_wykluczajace", [])
    sent = 0
    collector = _Collector()
    logging.getLogger().addHandler(collector)
    stats = {}

    for name, fetch in SOURCES.items():
        scfg = cfg.get("zrodla", {}).get(name, {})
        if not scfg.get("wlaczone", False):
            continue
        try:
            listings = fetch(s, scfg)
        except Exception as e:  # noqa: BLE001
            log.warning("%s: nieoczekiwany błąd: %s", name, e)
            continue
        stats[name] = {"pobrane": len(listings), "ze_zdjeciami": sum(1 for l in listings if l.images),
                       "nowe": 0, "analiza_zdjec": 0, "trafienia": 0,
                       "przyklad_zdjecia": next((l.images[0] for l in listings if l.images), "")[:200]}
        bootstrap = db.source_count(name) == 0
        if bootstrap and listings:
            log.info("%s: pierwszy przebieg – zapisuję ogłoszenia bez analizy zdjęć", name)

        new = [l for l in listings if not db.is_seen(l.key)]
        log.info("%s: %d nowych", name, len(new))
        stats[name]["nowe"] = len(new)
        for listing in new:
            if time.time() > deadline:
                log.info("Koniec czasu przebiegu – reszta w następnym")
                break
            full_text = f"{listing.title}\n{listing.description}"
            if looks_like_mix(full_text, exclude_words):
                stats[name]["pominiete"] = stats[name].get("pominiete", 0) + 1
                db.mark_seen(listing, False, 0, "pominiete: wykluczenie")
                db.commit()
                continue
            matches = text_matches(full_text, elements)
            n_imgs = 0
            if not bootstrap and not matches and listing.images and should_analyze(listing.title, full_text, cfg):
                img_matches, n_imgs = analyze_images(s, listing, cfg, elements, lookup, db, budget)
                stats[name]["analiza_zdjec"] += 1
                matches += img_matches
            matches = dedupe(matches)
            if matches:
                stats[name]["trafienia"] += 1
                if send(s, format_match(listing, matches)):
                    sent += 1
            details = "; ".join(f"{m.method}:{m.element_id or m.element_name}:{m.confidence:.2f}:{m.detail}"
                                for m in matches)
            db.mark_seen(listing, bool(matches), n_imgs, details)
            db.commit()

    summary = {
        "czas_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
        "zrodla": stats,
        "brickognize_wywolan": int(vcfg.get("brickognize_na_przebieg", 60)) - budget["brickognize"],
        "gemini_wywolan": int(vcfg.get("gemini_na_przebieg", 15)) - budget["gemini"],
        "gemini_dzis": db.usage_today("gemini"),
        "powiadomien": sent,
        "ostrzezenia": collector.items,
    }
    out = (ROOT / cfg.get("plik_bazy", "data/seen.sqlite")).parent / "ostatni_przebieg.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logging.getLogger().removeHandler(collector)

    db.prune(int(cfg.get("trzymaj_historie_dni", 120)))
    db.close()
    log.info("Gotowe. Wysłano powiadomień: %d. Zużycie: %s", sent, budget)
    return 0


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--test-telegram", action="store_true", help="wyślij wiadomość testową i zakończ")
    args = p.parse_args(argv)
    cfg = load_config()
    if args.test_telegram:
        ok = send(session(), "✅ Lego Finder działa – to jest wiadomość testowa.")
        return 0 if ok else 1
    return run(cfg)


if __name__ == "__main__":
    sys.exit(main())
