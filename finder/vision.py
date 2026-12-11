"""Rozpoznawanie elementów na zdjęciach: Brickognize (darmowe) + Gemini (darmowy limit) jako zapas."""
import base64
import json
import logging
import re
import time

from .catalog import normalize_id
from .config import secret
from .models import Match

log = logging.getLogger(__name__)

BRICKOGNIZE_URL = "https://api.brickognize.com/predict/"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def brickognize(s, image: bytes, mime: str, lookup: dict, min_score: float, image_url: str) -> list:
    """Brickognize rozpoznaje głównie POJEDYNCZY element/figurkę na zdjęciu (najlepiej zbliżenie)."""
    ext = mime.split("/")[-1].replace("jpeg", "jpg")
    try:
        r = s.post(
            BRICKOGNIZE_URL,
            files={"query_image": (f"img.{ext}", image, mime)},
            timeout=40,
        )
        r.raise_for_status()
        items = r.json().get("items", [])
    except Exception as e:  # noqa: BLE001
        log.warning("Brickognize: błąd: %s", e)
        return []
    found = []
    for it in items:
        score = float(it.get("score") or 0)
        el = lookup.get(normalize_id(it.get("id", "")))
        if el and score >= min_score:
            found.append(
                Match(el.id, el.name, "brickognize", score, f"rozpoznano: {it.get('name', '')}", image_url)
            )
    return found


def _gemini_prompt(elements: list) -> str:
    lines = []
    for el in elements:
        desc = el.name
        if el.color:
            desc += f", kolor: {el.color}"
        if el.type:
            desc += f", typ: {el.type}"
        if el.notes:
            desc += f" ({el.notes})"
        lines.append(f"- id={el.id or el.name}: {desc}")
    return (
        "Jesteś ekspertem od klocków LEGO. Na zdjęciu jest ogłoszenie sprzedaży (często mieszanka klocków "
        "i minifigurek). Sprawdź, czy na zdjęciu WIDAĆ któryś z poniższych rzadkich elementów. "
        "Bądź BARDZO ostrożny: zgłaszaj element tylko wtedy, gdy wyraźnie widać jego charakterystyczny "
        "nadruk i kolor zgodny z opisem i zdjęciem wzorcowym. Podobny element (np. inny kask pilota, inna głowa "
        "z brodą) to NIE jest trafienie. Fałszywy alarm jest gorszy niż przeoczenie.\n\n"
        + "\n".join(lines)
        + '\n\nOdpowiedz wyłącznie JSON-em: {"found": [{"id": "...", "confidence": 0.0-1.0, "reason": "krótko po polsku"}]}. '
        'Jeśli nic nie pasuje: {"found": []}.'
    )


def _img(data: bytes, mime: str) -> dict:
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}


def gemini(s, images: list, elements: list, model, min_conf: float, refs: list = ()) -> list:
    """images: lista (bajty, mime, url) z ogłoszenia; refs: lista (element, bajty, mime) – zdjęcia wzorcowe.
    Jedno zapytanie na ogłoszenie (wszystkie zdjęcia naraz)."""
    key = secret("GEMINI_API_KEY")
    if not key or not images or not elements:
        return []
    parts = [{"text": _gemini_prompt(elements)}]
    if refs:
        parts.append({"text": "\nZDJĘCIA WZORCOWE (tak wyglądają szukane elementy):"})
        for el, data, mime in refs:
            parts.append({"text": f"Wzorzec id={el.id or el.name}:"})
            parts.append(_img(data, mime))
    parts.append({"text": "\nZDJĘCIA Z OGŁOSZENIA DO SPRAWDZENIA:"})
    for data, mime, _ in images:
        parts.append(_img(data, mime))
    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    models = model if isinstance(model, list) else [model]
    result = None
    for m_name in models:
        for attempt in range(2):
            try:
                r = s.post(GEMINI_URL.format(model=m_name), json=body, timeout=90, headers={"x-goog-api-key": key})
            except Exception as e:  # noqa: BLE001
                log.warning("Gemini %s: błąd połączenia: %s", m_name, e)
                break
            if r.status_code == 429:
                log.info("Gemini %s: limit wyczerpany (429) – próbuję następny model", m_name)
                break
            if r.status_code in (500, 503) and attempt == 0:
                time.sleep(8)  # przeciążenie po stronie Google – jedna ponowna próba
                continue
            if r.status_code != 200:
                log.warning("Gemini %s: błąd %s", m_name, r.status_code)
                break
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                mm = re.search(r"\{.*\}", text, re.S)
                result = json.loads(mm.group(0) if mm else text)
            except Exception as e:  # noqa: BLE001
                log.warning("Gemini %s: nieczytelna odpowiedź: %s", m_name, e)
            break
        if result is not None:
            break
    if result is None:
        return []
    by_id = {normalize_id(el.id or el.name): el for el in elements}
    found = []
    for f in result.get("found", []):
        el = by_id.get(normalize_id(str(f.get("id", ""))))
        conf = float(f.get("confidence") or 0)
        if el and conf >= min_conf:
            found.append(Match(el.id, el.name, "gemini", conf, f.get("reason", ""), images[0][2]))
    return found
