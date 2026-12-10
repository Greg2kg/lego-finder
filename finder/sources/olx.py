"""OLX.pl – publiczne API JSON, z którego korzysta sama strona OLX."""
import json
import logging
import re
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..models import Listing

log = logging.getLogger(__name__)
API = "https://www.olx.pl/api/v1/offers/"
BASE = "https://www.olx.pl"


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "")


def _photo(link: str) -> str:
    link = link.replace("{width}", "1000").replace("{height}", "1000")
    return re.sub(r";s=\d+x\d+", ";s=1000x1000", link)


def fetch(s, cfg: dict) -> list:
    out = {}
    for query in cfg.get("queries", []):
        params = {
            "offset": 0,
            "limit": int(cfg.get("limit", 40)),
            "query": query,
            "sort_by": "created_at:desc",
        }
        if cfg.get("category_id"):
            params["category_id"] = cfg["category_id"]
        try:
            r = s.get(API, params=params, timeout=30,
                      headers={"Accept": "application/json", "Referer": f"{BASE}/oferty/"})
            r.raise_for_status()
            data = r.json().get("data", [])
        except Exception as e:  # noqa: BLE001
            log.info("OLX API: %s – próbuję strony wyników", e)
            try:
                for l in _from_html(s, query):
                    out.setdefault(l.id, l)
            except Exception as e2:  # noqa: BLE001
                log.warning("OLX: błąd dla zapytania %r (API: %s; strona: %s)", query, e, e2)
            continue
        for o in data:
            oid = str(o.get("id"))
            if oid in out:
                continue
            price = ""
            for p in o.get("params", []):
                if p.get("key") == "price":
                    price = (p.get("value") or {}).get("label", "")
            out[oid] = Listing(
                source="olx",
                id=oid,
                title=o.get("title", ""),
                url=o.get("url", ""),
                description=_strip_html(o.get("description", "")),
                price=price,
                images=[_photo(ph.get("link", "")) for ph in o.get("photos", []) if ph.get("link")],
                created=o.get("created_time", ""),
            )
    log.info("OLX: %d ogłoszeń", len(out))
    return list(out.values())


def _state_ads(html: str) -> list:
    """Strona OLX zawiera dane ogłoszeń w window.__PRERENDERED_STATE__ (JSON zapisany jako tekst)."""
    m = re.search(r"window\.__PRERENDERED_STATE__\s*=\s*", html)
    if not m:
        return []
    raw, _ = json.JSONDecoder().raw_decode(html, m.end())
    state = json.loads(raw) if isinstance(raw, str) else raw
    return ((state.get("listing") or {}).get("listing") or {}).get("ads") or []


def _from_html(s, query: str) -> list:
    slug = quote(query.strip().replace(" ", "-"))
    url = f"{BASE}/oferty/q-{slug}/?search%5Border%5D=created_at%3Adesc"
    r = s.get(url, timeout=30, headers={"Accept": "text/html,application/xhtml+xml"})
    r.raise_for_status()
    result = []
    for ad in _state_ads(r.text):
        price = ad.get("price") or {}
        photos = ad.get("photos") or []
        result.append(Listing(
            source="olx",
            id=str(ad.get("id")),
            title=ad.get("title", ""),
            url=ad.get("url", ""),
            description=_strip_html(ad.get("description", "")),
            price=price.get("displayValue", "") if isinstance(price, dict) else "",
            images=[_photo(p if isinstance(p, str) else p.get("link", "")) for p in photos],
            created=ad.get("createdTime", ""),
        ))
    if result:
        return result
    soup = BeautifulSoup(r.text, "html.parser")
    for card in soup.select('[data-cy="l-card"]'):
        a = card.find("a", href=True)
        title_el = card.find(["h4", "h6"])
        img = card.find("img")
        if not a or not title_el:
            continue
        href = urljoin(BASE, a["href"].split("?")[0].split("#")[0])
        result.append(Listing(
            source="olx",
            id=card.get("id") or href.rstrip("/").rsplit("/", 1)[-1],
            title=title_el.get_text(" ", strip=True),
            url=href,
            images=[img["src"]] if img and img.get("src", "").startswith("http") else [],
        ))
    if not result:
        log.warning("OLX: strona wyników dla %r bez ogłoszeń (zmiana strony lub blokada?)", query)
    return result
