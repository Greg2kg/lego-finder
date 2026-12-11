import logging

import requests

log = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
}


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update(BROWSER_HEADERS)
    return s


def download_image(s: requests.Session, url: str, max_bytes: int = 6_000_000):
    """Zwraca (bajty, mime) albo (None, None)."""
    try:
        r = s.get(url, timeout=20)
        if r.status_code == 404 and ";s=" in url:  # OLX: brak wersji w danym rozmiarze -> oryginał
            r = s.get(url.split(";s=")[0], timeout=20)
        r.raise_for_status()
        if len(r.content) > max_bytes or len(r.content) < 500:
            log.warning("Zdjęcie pominięte (rozmiar %d B): %s", len(r.content), url[:200])
            return None, None
        mime = r.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
        if not mime.startswith("image/"):
            mime = "image/jpeg"
        return r.content, mime
    except requests.RequestException as e:
        log.warning("Nie pobrano zdjęcia %s: %s", url[:200], e)
        return None, None
