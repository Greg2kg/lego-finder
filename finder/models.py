from dataclasses import dataclass, field


@dataclass
class Listing:
    source: str          # np. "olx", "ebay", "allegro_lokalnie"
    id: str              # identyfikator ogłoszenia w danym serwisie
    title: str
    url: str
    description: str = ""
    price: str = ""
    images: list = field(default_factory=list)
    created: str = ""

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"


@dataclass
class Match:
    element_id: str
    element_name: str
    method: str          # "tekst", "brickognize", "gemini"
    confidence: float = 1.0
    detail: str = ""
    image_url: str = ""
