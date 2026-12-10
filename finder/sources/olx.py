"""OLX.pl – publiczne API JSON, z którego korzysta sama strona OLX."""
import logging
import re

from ..models import Listing

log = logging.getLogger(__name__)
API = "https://www.olx.pl/api/v1/offers/"


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "")


def _photo(link: str) -> str:
    return link.replace("{width}", "1000").replace("{height}", "1000")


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
            r = s.get(API, params=params, timeout=30, headers={"Accept": "application/json"})
            r.raise_for_status()
            data = r.json().get("data", [])
        except Exception as e:  # noqa: BLE001
            log.warning("OLX: błąd dla zapytania %r: %s", query, e)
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
