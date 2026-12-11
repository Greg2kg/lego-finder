"""Vinted.pl – wewnętrzne API JSON strony (bez logowania).

Najpierw odwiedzamy stronę główną, żeby dostać ciasteczko sesji, potem pytamy
/api/v2/catalog/items. Vinted może blokować serwery GitHuba – wtedy źródło
zwraca 0 ogłoszeń i ostrzeżenie w data/ostatni_przebieg.json.
"""
import json
import logging
import re

from ..models import Listing

log = logging.getLogger(__name__)
BASE = "https://www.vinted.pl"
API = f"{BASE}/api/v2/catalog/items"              # stare API (do września 2026)
API_NEW = "https://api.vinted.pl/svc-catalogue/items"  # nowe API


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


def _bootstrap(s) -> dict:
    """Odwiedza stronę główną: ciasteczka sesji + nagłówki X-Anon-Id / X-Csrf-Token dla nowego API."""
    home = s.get(BASE + "/", timeout=30, headers={"Accept": "text/html"})
    home.raise_for_status()
    headers = {"Accept": "application/json", "Referer": f"{BASE}/catalog", "Origin": BASE}
    anon = home.headers.get("X-Anon-Id") or s.cookies.get("anon_id")
    if anon:
        headers["X-Anon-Id"] = anon
    m = re.search(r'(?:CSRF_TOKEN|csrf[_-]token)\\?"\s*[:=]\s*\\?"([^"\\]+)', home.text, re.I) or \
        re.search(r'name="csrf-token"\s+content="([^"]+)"', home.text)
    if m:
        headers["X-Csrf-Token"] = m.group(1)
    token = s.cookies.get("access_token_web")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _item_url(it: dict, iid: str) -> str:
    url = it.get("url") or it.get("path") or ""
    if url.startswith("/"):
        url = BASE + url
    return url or f"{BASE}/items/{iid}"


def _from_api(s, headers: dict, query: str, cfg: dict) -> list:
    params = {"search_text": query, "order": "newest_first", "per_page": int(cfg.get("limit", 48)), "page": 1}
    last = None
    for url in (API_NEW, API):
        try:
            r = s.get(url, params=params, timeout=30, headers=headers)
            if r.status_code == 404:
                last = f"404 {url}"
                continue
            r.raise_for_status()
            data = r.json()
            items = data.get("items") or data.get("catalog_items") or (data.get("data") or {}).get("items") or []
            return items
        except Exception as e:  # noqa: BLE001
            last = str(e)
    raise RuntimeError(last or "brak odpowiedzi")


def _from_catalog_page(s, query: str) -> list:
    """Zapas: strona wyników z danymi schema.org (ld+json)."""
    r = s.get(f"{BASE}/catalog", params={"search_text": query, "order": "newest_first"}, timeout=30,
              headers={"Accept": "text/html"})
    r.raise_for_status()
    items = []
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', r.text, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if node.get("@type") == "Product" and node.get("url"):
                    img = node.get("image")
                    if isinstance(img, list):
                        img = img[0] if img else ""
                    if isinstance(img, dict):
                        img = img.get("contentUrl") or img.get("url") or ""
                    offers = node.get("offers") or {}
                    m = re.search(r"/items/(\d+)", node["url"])
                    items.append({
                        "id": m.group(1) if m else node["url"],
                        "title": node.get("name", ""),
                        "url": node["url"],
                        "price": {"amount": offers.get("price", ""), "currency_code": offers.get("priceCurrency", "")}
                        if isinstance(offers, dict) else "",
                        "photo": {"url": img} if img else None,
                    })
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
    return items


def fetch(s, cfg: dict) -> list:
    try:
        headers = _bootstrap(s)
    except Exception as e:  # noqa: BLE001
        log.warning("Vinted: nie udało się otworzyć strony głównej: %s", e)
        return []
    out = {}
    for query in cfg.get("queries", []):
        try:
            items = _from_api(s, headers, query, cfg)
        except Exception as e:  # noqa: BLE001
            log.info("Vinted API: %s – próbuję strony katalogu", e)
            try:
                items = _from_catalog_page(s, query)
                if not items:
                    log.warning("Vinted: brak ogłoszeń dla %r (API: %s; strona katalogu pusta)", query, e)
            except Exception as e2:  # noqa: BLE001
                log.warning("Vinted: błąd dla zapytania %r (API: %s; strona: %s)", query, e, e2)
                continue
        for it in items:
            iid = str(it.get("id", ""))
            if not iid or iid in out:
                continue
            out[iid] = Listing(
                source="vinted",
                id=iid,
                title=it.get("title", ""),
                url=_item_url(it, iid),
                description=it.get("description", "") or "",
                price=_price(it),
                images=_photos(it),
            )
    log.info("Vinted: %d ogłoszeń", len(out))
    return list(out.values())
