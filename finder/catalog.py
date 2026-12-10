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

    @property
    def nid(self) -> str:
        return normalize_id(self.id)

    def text_patterns(self) -> list:
        pats = [normalize(k) for k in self.keywords if k.strip()]
        # Numer elementu w tekście liczymy tylko, gdy zawiera litery (np. sw0001, col123, 973pb123).
        # Same cyfry (np. 3001) dają za dużo fałszywych trafień (ceny, kody pocztowe).
        if self.id and re.search(r"[a-z]", self.id.lower()) and re.search(r"\d", self.id):
            pats.append(normalize(self.id))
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
            elements.append(
                Element(
                    id=row.get("id", ""),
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
    return {el.nid: el for el in elements if el.nid}


def looks_like_mix(text: str, keywords: list) -> bool:
    hay = normalize(text)
    return any(normalize(k) in hay for k in keywords)
