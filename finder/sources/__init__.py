from . import allegro_lokalnie, ebay, olx, vinted

SOURCES = {
    "ebay": ebay.fetch,
    "olx": olx.fetch,
    "allegro_lokalnie": allegro_lokalnie.fetch,
    "vinted": vinted.fetch,
}
