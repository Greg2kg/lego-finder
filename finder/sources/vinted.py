"""Vinted.pl – wewnętrzne API JSON strony (bez logowania).

Najpierw odwiedzamy stronę główną, żeby dostać ciasteczko sesji, potem pytamy
/api/v2/catalog/items. Vinted może blokować serwery GitHuba – wtedy źródło
zwraca 0 ogłoszeń i ostrzeżenie w data/ostatni_przebieg.json.
"""
import logging

from ..models import Listing

log = logging.getLogger(__name__)
BASE = "https://www.vinted.pl"
API = f"{BASE}/api/v2/catalog/items"


def _price(it: dict) -> str:
    p = it.get("price")
    if isinstance(p, dict):
        return f"{p.get('amount', '')} {p.get('currency_code', '')}".strip()
    if p:
        return f"{p} {it.get('currency', '')}".strip()
    return ""


def _photos(it: dict) -> list:
    out = []
    for ph in [it.get("photo")] + list(it.get("photos") or []):
        if isinstance(ph, dict):
            url = ph.get("full_size_url") or ph.get("url")
            if url and url not in out:
                out.append(url)
    return out


def fetch(s, cfg: dict) -> list:
    try:
        home = s.get(BASE + "/", timeout=30, headers={"Accept": "text/html"})
        home.raise_for_status()
    except Exception as e:  # noqa: BLE001
        log.warning("Vinted: nie udało się otworzyć strony głównej: %s", e)
        return []
    out = {}
    for query in cfg.get("queries", []):
        params = {
            "search_text": query,
            "order": "newest_first",
            "per_page": int(cfg.get("limit", 48)),
            "page": 1,
        }
        if cfg.get("catalog_ids"):
            params["catalog_ids"] = cfg["catalog_ids"]
        try:
            r = s.get(API, params=params, timeout=30,
                      headers={"Accept": "application/json", "Referer": f"{BASE}/catalog"})
            r.raise_for_status()
            items = r.json().get("items", [])
        except Exception as e:  # noqa: BLE001
            log.warning("Vinted: błąd dla zapytania %r: %s", query, e)
            continue
        for it in items:
            iid = str(it.get("id", ""))
            if not iid or iid in out:
                continue
            out[iid] = Listing(
                source="vinted",
                id=iid,
                title=it.get("title", ""),
                url=it.get("url") or f"{BASE}/items/{iid}",
                description=it.get("description", "") or "",
                price=_price(it),
                images=_photos(it),
            )
    log.info("Vinted: %d ogłoszeń", len(out))
    return list(out.values())
