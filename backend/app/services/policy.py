"""Reference data and free-text screening (FR-3, FR-6, FR-9).

The term lists are examples for the pilot. Local experts must approve them before launch (NFR-05), and staff
still inspect every lot: keyword filtering alone cannot clear a species.
"""
import re
import unicodedata
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event
from app.services.places import resolve

SPECIES: dict[str, tuple[str, str]] = {
    "cattle": ("Cattle", "គោ"),
    "buffalo": ("Buffalo", "ក្របី"),
    "pig": ("Pigs", "ជ្រូក"),
    "goat": ("Goats", "ពពែ"),
    "chicken": ("Chickens", "មាន់"),
    "duck": ("Ducks", "ទា"),
    "quail": ("Quail", "ក្រួច"),
    "dog": ("Dogs", "ឆ្កែ"),
    "cat": ("Cats", "ឆ្មា"),
    "bird": ("Domestic birds", "បក្សីចិញ្ចឹម"),
    "fish": ("Fish", "ត្រី"),
}

PROVINCES: dict[str, tuple[str, str]] = {
    "banteay-meanchey": ("Banteay Meanchey", "បន្ទាយមានជ័យ"),
    "battambang": ("Battambang", "បាត់ដំបង"),
    "kampong-cham": ("Kampong Cham", "កំពង់ចាម"),
    "kampong-chhnang": ("Kampong Chhnang", "កំពង់ឆ្នាំង"),
    "kampong-speu": ("Kampong Speu", "កំពង់ស្ពឺ"),
    "kampong-thom": ("Kampong Thom", "កំពង់ធំ"),
    "kampot": ("Kampot", "កំពត"),
    "kandal": ("Kandal", "កណ្ដាល"),
    "kep": ("Kep", "កែប"),
    "koh-kong": ("Koh Kong", "កោះកុង"),
    "kratie": ("Kratie", "ក្រចេះ"),
    "mondulkiri": ("Mondulkiri", "មណ្ឌលគិរី"),
    "oddar-meanchey": ("Oddar Meanchey", "ឧត្ដរមានជ័យ"),
    "pailin": ("Pailin", "ប៉ៃលិន"),
    "phnom-penh": ("Phnom Penh", "ភ្នំពេញ"),
    "preah-sihanouk": ("Preah Sihanouk", "ព្រះសីហនុ"),
    "preah-vihear": ("Preah Vihear", "ព្រះវិហារ"),
    "prey-veng": ("Prey Veng", "ព្រៃវែង"),
    "pursat": ("Pursat", "ពោធិ៍សាត់"),
    "ratanakiri": ("Ratanakiri", "រតនគិរី"),
    "siem-reap": ("Siem Reap", "សៀមរាប"),
    "stung-treng": ("Stung Treng", "ស្ទឹងត្រែង"),
    "svay-rieng": ("Svay Rieng", "ស្វាយរៀង"),
    "takeo": ("Takeo", "តាកែវ"),
    "tboung-khmum": ("Tboung Khmum", "ត្បូងឃ្មុំ"),
}

# Suspected wildlife and promotion of fighting. A match can never be published.
RESTRICTED = (
    "cockfight", "cock fight", "cockfighting", "cock fighting", "dogfight", "dog fight", "dogfighting",
    "dog fighting", "for fighting", "trained to fight", "fight winner", "fight record", "wildlife", "wild caught",
    "tiger", "leopard", "pangolin", "ivory", "elephant", "gibbon", "loris", "langur", "macaque", "sun bear",
    "bear bile", "otter", "sea turtle", "rhino horn", "hornbill",
    "ជល់មាន់", "ជល់ឆ្កែ", "សត្វព្រៃ", "ខ្លាធំ", "ខ្លាឃ្មុំ", "ពង្រូល", "ភ្លុកដំរី", "ដំរី",
)  # fmt: skip
# Ornamental and fighting breeds. Lawful to list, but flagged for closer staff review.
REVIEW = (
    "fighting", "fighter", "gamecock", "game cock", "gamefowl", "game fowl", "pit bull", "pitbull", "asil", "shamo",
    "betta", "koi", "ornamental", "exotic", "parrot", "មាន់ជល់", "ត្រីក្រឹម", "លម្អ",
)  # fmt: skip

_INVISIBLE = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad]")
_BREAKS = re.compile(r"[\s\-_./,;:!?*'\"()\[\]|+&#]+")


def normalise(value: str) -> str:
    """Fold case, width, hidden characters and punctuation so that search and screening see the same text."""
    value = _INVISIBLE.sub("", unicodedata.normalize("NFKC", value)).lower()
    return _BREAKS.sub(" ", value).strip()


def _matches(haystack: str, term: str) -> bool:
    term = normalise(term)
    if not term:
        return False
    if term.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?:s|es)?(?![a-z0-9])", haystack) is not None
    return term in haystack  # Khmer is written without spaces between words


def screen(parts: Iterable[str], rules: Iterable[str] = ()) -> tuple[list[str], list[str]]:
    """Return (restricted matches, terms that need closer review)."""
    # Fields are screened one by one so that the end of one and the start of the next never form a match.
    texts = [normalise(p) for p in parts if p]
    restricted = [t for t in (*RESTRICTED, *rules) if any(_matches(x, t) for x in texts)]
    return restricted, [t for t in REVIEW if any(_matches(x, t) for x in texts)]


def free_text(data: dict, province: str, district: str, commune: str) -> list[str]:
    # Official place names are not screened: several communes are named after elephants. Older lots hold typed places.
    listed = resolve(province, district, commune)
    places = [name for name, row in zip((district, commune), listed) if not row]
    return [data.get(k) or "" for k in ("title", "breed", "vaccine", "lineage", "notes")] + places


async def active_rules(db: AsyncSession) -> list[Event]:
    rows = (
        await db.scalars(
            select(Event).where(Event.target == "policy", Event.kind.in_(("rule", "rule_removed"))).order_by(Event.created_at)
        )
    ).all()
    removed = {r.body["rule"] for r in rows if r.kind == "rule_removed"}
    return [r for r in rows if r.kind == "rule" and r.id not in removed]


async def rule_terms(db: AsyncSession) -> list[str]:
    return [r.body["text"] for r in await active_rules(db)]
