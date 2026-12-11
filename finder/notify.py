"""Powiadomienia przez bota Telegram."""
import html
import logging

from .config import secret

log = logging.getLogger(__name__)

SOURCE_NAMES = {"ebay": "eBay", "olx": "OLX", "allegro_lokalnie": "Allegro Lokalnie", "vinted": "Vinted"}
METHOD_NAMES = {"tekst": "📝 opis", "brickognize": "📷 Brickognize", "gemini": "🤖 Gemini"}


def send(s, text: str) -> bool:
    token, chat = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log.warning("Telegram: brak TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID – wypisuję tylko w logu:\n%s", text)
        return False
    try:
        r = s.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": False},
            timeout=30,
        )
        r.raise_for_status()
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("Telegram: nie wysłano: %s", e)
        return False


def format_match(listing, matches: list) -> str:
    e = html.escape
    lines = [
        f"🧱 <b>Możliwe trafienie!</b> ({SOURCE_NAMES.get(listing.source, listing.source)})",
        f"<b>{e(listing.title)}</b>",
    ]
    if listing.price:
        lines.append(f"💰 {e(listing.price)}")
    for m in matches:
        conf = "" if m.method == "tekst" else f" – pewność {m.confidence:.0%}"
        line = f"• <b>{e(m.element_name)}</b> [{e(m.element_id)}] przez {METHOD_NAMES.get(m.method, m.method)}{conf}"
        if m.detail:
            line += f"\n   <i>{e(m.detail)}</i>"
        lines.append(line)
    lines.append(f'\n👉 <a href="{e(listing.url)}">Otwórz ogłoszenie</a>')
    return "\n".join(lines)
