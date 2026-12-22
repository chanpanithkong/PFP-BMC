"""Turn Pumi's districts.yml and communes.yml (github.com/dwilkie/pumi, MIT) into backend/app/data/places.json.

python ops/import_places.py <folder with the two files> <source commit>      needs PyYAML
"""
import json
import sys
from pathlib import Path

import yaml

# National province codes to the codes in app/services/policy.py.
PROVINCES = dict(zip((f"{i:02d}" for i in range(1, 26)), (
    "banteay-meanchey battambang kampong-cham kampong-chhnang kampong-speu kampong-thom kampot kandal koh-kong kratie "
    "mondulkiri phnom-penh preah-vihear prey-veng pursat ratanakiri siem-reap preah-sihanouk stung-treng svay-rieng takeo "
    "oddar-meanchey kep pailin tboung-khmum"
).split()))

folder, commit = Path(sys.argv[1]), sys.argv[2]
districts = yaml.safe_load((folder / "districts.yml").read_text("utf8"))["districts"]
communes = yaml.safe_load((folder / "communes.yml").read_text("utf8"))["communes"]
names = lambda item: [item["name"]["latin"], item["name"]["km"]]  # noqa: E731

out: dict[str, list] = {code: [] for code in PROVINCES.values()}
for key, item in sorted(districts.items()):
    inside = [names(c) for k, c in sorted(communes.items()) if k[:4] == key]
    out[PROVINCES[key[:2]]].append([*names(item), inside])
target = Path(__file__).parent.parent / "backend/app/data/places.json"
target.parent.mkdir(exist_ok=True)
body = {"source": f"https://github.com/dwilkie/pumi/tree/{commit}/data", "provinces": out}
target.write_text(json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "\n", "utf8", newline="\n")
print(len(districts), "districts,", len(communes), "communes")
