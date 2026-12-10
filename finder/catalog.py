"""Wczytywanie listy rzadkich elementów (CSV) i dopasowanie tekstowe."""
import csv
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .models import Match


def normalize(text: str) -> str:
    """Małe litery, bez polskich znaków i interpunkcji: 'Złoty Ludzik!' -> 'zloty ludzik'."""
    text = (text or "").lower().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return f" {text.strip()} "


def normalize_id(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


@dataclass
class Element:
    id: str
    name: str
    type: str = ""
    color: str = ""
    keywords: list = field(default_factory=list)
    notes: str = ""
    alt_ids: list = field(default_factory=list)      # numery alternatywne (np. 3626cpb2345)
    ref_images: list = field(default_factory=list)   # zdjęcia wzorcowe dla Gemini (ścieżka w repo lub URL)

    @property
    def nid(self) -> str:
        return normalize_id(self.id)

    @property
    def all_ids(self) -> list:
        return [i for i in [self.id, *self.alt_ids] if i]

    def text_patterns(self) -> list:
        pats = [normalize(k) for k in self.keywords if k.strip()]
        # Numer elementu w tekście liczymy tylko, gdy zawiera litery (np. sw0001, col123, 973pb123).
        # Same cyfry (np. 3001) dają za dużo fałszywych trafień (ceny, kody pocztowe).
        for i in self.all_ids:
            if re.search(r"[a-z]", i.lower()) and re.search(r"\d", i):
                pats.append(normalize(i))
        return [p for p in pats if p.strip()]


def load_catalog(path: Path) -> list:
    elements = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(2048)
        f.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        for row in csv.DictReader(f, delimiter=delimiter):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            if not (row.get("id") or row.get("nazwa")):
                continue
            if row.get("aktywny", "tak").lower() in ("nie", "no", "0", "false"):
                continue
            ids = [i.strip() for i in row.get("id", "").split("|") if i.strip()]
            elements.append(
                Element(
                    id=ids[0] if ids else "",
                    alt_ids=ids[1:],
                    ref_images=[i.strip() for i in row.get("zdjecie", "").split("|") if i.strip()],
                    name=row.get("nazwa", "") or row.get("id", ""),
                    type=row.get("typ", ""),
                    color=row.get("kolor", ""),
                    keywords=[k for k in row.get("slowa_kluczowe", "").split("|") if k.strip()],
                    notes=row.get("uwagi", ""),
                )
            )
    return elements


def text_matches(text: str, elements: list) -> list:
    hay = normalize(text)
    found = []
    for el in elements:
        for pat in el.text_patterns():
            if pat in hay:
                found.append(Match(el.id, el.name, "tekst", 1.0, f"w treści: „{pat.strip()}”"))
                break
    return found


def id_lookup(elements: list) -> dict:
    """Słownik znormalizowany_id -> Element, do porównań z wynikami rozpoznawania zdjęć."""
    return {normalize_id(i): el for el in elements for i in el.all_ids}


def looks_like_mix(text: str, keywords: list) -> bool:
    hay = normalize(text)
    return any(normalize(k) in hay for k in keywords)
