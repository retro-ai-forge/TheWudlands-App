"""The API's routes, all under /api/auth, one module per area. ROUTERS is the
order backend.main includes them in; no two routes of different modules
answer the same method and path."""

from backend.routes import (
    actions,
    adventures,
    auth,
    catalog,
    characters,
    market,
    reviews,
    sky,
    stories,
    storage,
    test_runs,
    tutorials,
)

ROUTERS = [
    auth.router,
    characters.router,
    sky.router,
    catalog.router,
    actions.router,
    storage.router,
    market.router,
    stories.router,
    tutorials.router,
    reviews.router,
    adventures.router,
    test_runs.router,
]
