"""Allegro Lokalnie – odczyt strony wyników wyszukiwania (brak publicznego API).

Strona może zmienić wygląd albo blokować ruch z serwerów GitHuba. Wtedy źródło
po prostu zwraca 0 ogłoszeń, a w logu pojawia się ostrzeżenie – reszta działa dalej.
"""
import json
import logging
import re
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..models import Listing

log = logging.getLogger(__name__)
BASE = "https://allegrolokalnie.pl"


def _from_jsonld(soup) -> list:
    found = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if node.get("@type") in ("Product", "Offer") and node.get("url") and node.get("name"):
                    img = node.get("image")
                    raw = img if isinstance(img, list) else ([img] if img else [])
                    imgs = []
                    for i in raw:  # obraz bywa tekstem albo obiektem ImageObject
                        if isinstance(i, dict):
                            i = i.get("contentUrl") or i.get("url") or ""
                        if isinstance(i, str) and i and "allegroimg" in i:
                            imgs.append(re.sub(r"^https:/(?!/)", "https://", i))
                    offers = node.get("offers") or {}
                    price = offers.get("price", "") if isinstance(offers, dict) else ""
                    found.append((node["url"], node["name"], imgs, str(price)))
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
            elif isinstance(node, list):
                stack.extend(node)
    return found


def _from_links(soup) -> list:
    found = []
    for a in soup.select('a[href*="/oferta/"]'):
        href = a.get("href", "")
        img = a.find("img")
        title = a.get("title") or (img.get("alt") if img else "") or a.get_text(" ", strip=True)
        src = ""
        if img:
            src = img.get("src") or img.get("data-src") or ""
        if title:
            found.append((href, title, [src] if src else [], ""))
    return found


def _big(url: str) -> str:
    # Miniatury Allegro: https://a.allegroimg.com/s180/... -> pełna wersja
    return re.sub(r"(allegroimg\.com/)s\d+/", r"\1original/", url)


def fetch(s, cfg: dict) -> list:
    out = {}
    for query in cfg.get("queries", []):
        url = f"{BASE}/oferty/q/{quote(query)}?sort=startingTime-desc"
        try:
            r = s.get(url, timeout=30)
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            log.warning("Allegro Lokalnie: błąd dla %r: %s", query, e)
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        rows = _from_jsonld(soup) or _from_links(soup)
        if not rows:
            log.warning("Allegro Lokalnie: nie znaleziono ogłoszeń dla %r (zmiana strony lub blokada?)", query)
        for href, title, imgs, price in rows:
            full = urljoin(BASE, href.split("?")[0])
            oid = full.rstrip("/").rsplit("/", 1)[-1]
            if not oid or oid in out:
                continue
            out[oid] = Listing(
                source="allegro_lokalnie",
                id=oid,
                title=title.strip(),
                url=full,
                price=price,
                images=[_big(urljoin(BASE, i)) for i in imgs if i and not i.startswith("data:")],
            )
    log.info("Allegro Lokalnie: %d ogłoszeń", len(out))
    return list(out.values())
