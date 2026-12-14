"""eBay – oficjalne Browse API (darmowe konto deweloperskie, klucze w Secrets)."""
import base64
import logging
import re

from ..config import secret
from ..models import Listing

log = logging.getLogger(__name__)
TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"


def _token(s) -> str | None:
    cid, csec = secret("EBAY_CLIENT_ID"), secret("EBAY_CLIENT_SECRET")
    if not cid or not csec:
        log.warning("eBay: brak EBAY_CLIENT_ID / EBAY_CLIENT_SECRET – pomijam")
        return None
    auth = base64.b64encode(f"{cid}:{csec}".encode()).decode()
    r = s.post(
        TOKEN_URL,
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _big(url: str) -> str:
    # Miniatury eBay mają w adresie s-l225 itp.; prosimy o większą wersję.
    return re.sub(r"s-l\d+", "s-l1600", url or "")


def fetch(s, cfg: dict) -> list:
    try:
        token = _token(s)
    except Exception as e:  # noqa: BLE001
        log.warning("eBay: nie udało się pobrać tokenu: %s", e)
        return []
    if not token:
        return []
    out = {}
    for market in cfg.get("marketplaces", ["EBAY_DE"]):
        for query in cfg.get("queries", []):
            params = {"q": query, "sort": "newlyListed", "limit": int(cfg.get("limit", 50))}
            if cfg.get("category_ids"):
                params["category_ids"] = cfg["category_ids"]
            if cfg.get("filter"):
                params["filter"] = cfg["filter"]
            try:
                r = s.get(
                    SEARCH_URL,
                    params=params,
                    timeout=30,
                    headers={"Authorization": f"Bearer {token}", "X-EBAY-C-MARKETPLACE-ID": market},
                )
                r.raise_for_status()
                items = r.json().get("itemSummaries", [])
            except Exception as e:  # noqa: BLE001
                log.warning("eBay %s: błąd dla %r: %s", market, query, e)
                continue
            for it in items:
                iid = it.get("itemId", "")
                if not iid or iid in out:
                    continue
                imgs = []
                if it.get("image", {}).get("imageUrl"):
                    imgs.append(_big(it["image"]["imageUrl"]))
                imgs += [_big(a.get("imageUrl")) for a in it.get("additionalImages", []) if a.get("imageUrl")]
                price = it.get("price") or {}
                out[iid] = Listing(
                    source="ebay",
                    id=iid,
                    title=it.get("title", ""),
                    url=it.get("itemWebUrl", ""),
                    description=it.get("shortDescription", ""),
                    price=f"{price.get('value', '')} {price.get('currency', '')}".strip(),
                    images=imgs,
                    created=it.get("itemCreationDate", ""),
                )
    log.info("eBay: %d ogłoszeń", len(out))
    return list(out.values())
