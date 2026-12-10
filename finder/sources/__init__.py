from . import allegro_lokalnie, ebay, olx

SOURCES = {
    "ebay": ebay.fetch,
    "olx": olx.fetch,
    "allegro_lokalnie": allegro_lokalnie.fetch,
}
