"""Districts and communes (FR-6). A lot stores the English names; Khmer names are looked up for display."""
import json
from functools import lru_cache
from pathlib import Path

# {province: [[district, district in Khmer, [[commune, commune in Khmer], ...]], ...]}
_TREE: dict[str, list] = json.loads((Path(__file__).parent.parent / "data/places.json").read_text("utf8"))["provinces"]


def _find(rows: list, name: str) -> list | None:
    name = name.strip().casefold()
    return next((r for r in rows if name in (r[0].casefold(), r[1])), None)


def districts(province: str) -> list[dict] | None:
    rows = _TREE.get(province)
    if rows is None:
        return None
    return [{"en": en, "km": km, "communes": [{"en": e, "km": k} for e, k in inside]} for en, km, inside in rows]


@lru_cache(4096)  # called for every lot in a search result
def resolve(province: str, district: str, commune: str = "") -> tuple[list | None, list | None]:
    """The [English, Khmer, ...] rows for names in either language, or None where a name is not on the list."""
    d = _find(_TREE.get(province, []), district)
    return d, _find(d[2], commune) if d else None
