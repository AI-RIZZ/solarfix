"""Build the SARES village and longhouse pins for the Around me map.

Step 1 reads Sarawak Energy's public list of SARES villages (546 villages, May 2023) into
config/sares-villages.json. Needs PyMuPDF.

    python scripts/build_area_places.py parse Sarawak-Energy-List-of-electrified-villages-in-Sarawak.pdf

    Source: https://www.sarawakenergy.com/assets/pdf/Sarawak-Energy-List-of-electrified-villages-in-Sarawak.pdf

Step 2 gives each village a location and writes web/content/area-places.json, plus
docs/sares-unplaced.md listing the villages that could not be placed. Needs shapely.

    python scripts/build_area_places.py match admin.json MY.txt places.json named.json

The list has names only. Locations come from two gazetteers:
- OpenStreetMap (ODbL, (c) OpenStreetMap contributors), through these Overpass API queries:
    admin.json:  [out:json][timeout:240];area["ISO3166-2"="MY-13"]->.s;
                 rel(area.s)["boundary"="administrative"]["admin_level"~"^(5|6)$"];out geom;
    places.json: [out:json][timeout:120];area["ISO3166-2"="MY-13"]->.s;
                 (node["place"~"^(village|hamlet|isolated_dwelling|town)$"](area.s);
                  nwr["building"="longhouse"](area.s);nwr["historic"="longhouse"](area.s););out center tags;
    named.json:  [out:json][timeout:240];area["ISO3166-2"="MY-13"]->.s;
                 nwr["name"~"^(Rumah|Rh\\.?|Long|Ba.?|Uma|Nanga|Ng\\.?|Kampung|Kpg\\.?|Kg\\.?|Sungai|Sg\\.?) ",i](area.s);
                 out center tags;
- GeoNames (CC BY 4.0), https://download.geonames.org/export/dump/MY.zip, unzipped to MY.txt.

A village is placed in one of two ways:
1. By its own name ("Long Napir", "Rh Kupa"), if a populated place of that name lies inside its division
   and, when the address names a river, within 12 km of that river. Longhouses are named after the
   headman, so the same "Rh ..." name turns up in many places; without these checks a pin can land on
   the wrong longhouse.
2. Otherwise, approximately, at the river mouth its address names. "Ng Setapang" (Nanga Setapang) and
   "Long Moh" both mean the mouth of a river, so the pin goes to the Nanga/Long settlement of that name,
   or to the stream's mouth as GeoNames records it. When several streams share the name, the one that
   joins the other river in the address is used. These pins are marked approximate.
Villages that fit neither are left off the map and listed in docs/sares-unplaced.md.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "config" / "sares-villages.json"
OUT = ROOT / "web" / "content" / "area-places.json"
UNPLACED = ROOT / "docs" / "sares-unplaced.md"
DIVISIONS = ("Limbang", "Miri", "Bintulu", "Kapit", "Sibu", "Sarikei", "Mukah", "Sri Aman", "Samarahan")
DISTRICT_NAMES = {"Bkt Mabong": "Bukit Mabong"}  # the PDF's spelling -> OpenStreetMap's
SOURCE = ("SARES villages: Sarawak Energy, List of electrified villages in Sarawak (May 2023). "
          "Locations: (c) OpenStreetMap contributors (ODbL) and GeoNames (CC BY 4.0).")


def parse(pdf: str) -> None:
    import pymupdf

    doc = pymupdf.open(pdf)
    lines = [line.strip() for page in list(doc)[2:] for line in page.get_text().splitlines() if line.strip()]
    rows, i = [], 0
    while i < len(lines) - 4:
        # Each row reads: No, Division, District, Longhouse Name (one or more lines), Household, PV Power (kWp).
        if lines[i].isdigit() and lines[i + 1] in DIVISIONS and not lines[i + 2].isdigit():
            j, name = i + 3, []
            while not re.fullmatch(r"\d+", lines[j]):
                name.append(lines[j])
                j += 1
            households, j = int(lines[j]), j + 1
            kwp = None  # one row has no kWp figure
            if j < len(lines) and re.fullmatch(r"\d+\.\d+", lines[j]) and (j + 1 >= len(lines) or lines[j + 1] not in DIVISIONS):
                kwp, j = float(lines[j]), j + 1
            rows.append({"division": lines[i + 1], "district": lines[i + 2], "name": " ".join(name),
                         "households": households, "kwp": kwp})
            i = j
        else:
            i += 1
    if len(rows) != 546 or sum(row["households"] for row in rows) != 14947:
        raise SystemExit(f"Expected 546 villages and 14,947 households, read {len(rows)} rows")
    LIST.write_text(json.dumps({"source": "Sarawak Energy, List of electrified villages in Sarawak (SARES), May 2023",
                                "villages": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} villages -> {LIST.relative_to(ROOT)}")


ABBREVIATIONS = [(r"\brumah\b", "rh"), (r"\bnanga\b", "ng"), (r"\b(sungai|sungei|sg)\b", "sg"),
                 (r"\b(kampung|kampong|kpg)\b", "kg"), (r"\bbatang\b", "btg"), (r"\blubok\b", "lbk"),
                 (r"\bbukit\b", "bkt")]
NOT_A_HOME = re.compile(r"\b(sekolah|school|sk|smk|klinik|church|gereja|masjid|surau|bridge|jambatan|jalan|road|"
                        r"kedai|shop|hotel|homestay|cafe|resort|lodge|airport|telecentre)\b")


def norm(text: str) -> str:
    text = text.lower().replace("’", "'").replace("�", "'")
    text = re.sub(r"\bba'?\s*", "ba ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    for pattern, short in ABBREVIATIONS:
        text = re.sub(pattern, short, text)
    return re.sub(r"\s+", " ", text).strip()


def name_parts(name: str) -> tuple[list[str], list[str]]:
    """"Rh Masam (Rh Unting), Ng Sekeroh, Sg Oyan" -> (["rh masam", "ng sekeroh", "sg oyan"], ["rh unting"])."""
    other_names = re.findall(r"\(([^)]*)\)", name)
    base = re.sub(r"\([^)]*\)", ",", name.replace("@", ","))

    def split(text):
        return [norm(part) for part in re.split(r"[,/]", text) if norm(part)]

    return split(base), [part for other in other_names for part in split(other)]


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0]))) * 111.0


def boundaries(path: str) -> dict:
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union

    shapes = {}
    for relation in json.loads(Path(path).read_text(encoding="utf-8"))["elements"]:
        outer = [LineString([(p["lon"], p["lat"]) for p in member["geometry"]]) for member in relation.get("members", [])
                 if member["type"] == "way" and member.get("role") == "outer" and member.get("geometry")]
        polygons = list(polygonize(unary_union(outer)))
        if polygons:
            name = relation["tags"]["name"].replace("Bahagian ", "")
            shapes[(relation["tags"]["admin_level"], name)] = unary_union(polygons)
    return shapes


def gazetteer(geonames: str, osm: list[str]) -> tuple[dict, dict]:
    settlements, streams = [], []
    for path in osm:
        for element in json.loads(Path(path).read_text(encoding="utf-8"))["elements"]:
            tags = element.get("tags", {})
            if "name" not in tags or any(tags.get(key) for key in ("highway", "amenity", "shop", "tourism", "waterway")):
                continue
            where = (element["lat"], element["lon"]) if "lat" in element else (element["center"]["lat"], element["center"]["lon"])
            if not NOT_A_HOME.search(norm(tags["name"])):
                settlements.append({"name": tags["name"], "ll": where})
    for line in Path(geonames).read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if fields[10] != "11":  # 11 is Sarawak
            continue
        names = dict.fromkeys([fields[1]] + [n for n in fields[3].split(",") if n and n.isascii()])
        where = (float(fields[4]), float(fields[5]))
        for name in names:
            if fields[7].startswith("PPL"):
                settlements.append({"name": name, "ll": where})
            elif fields[7] in ("STM", "STMI", "STMB"):  # GeoNames records a stream at its mouth
                streams.append({"name": name, "ll": where})
    by_name, rivers = defaultdict(list), defaultdict(list)
    for place in settlements:
        for key in {norm(place["name"]), norm(re.split(r"[,(]", place["name"])[0])}:
            by_name[key].append(place)
    for stream in streams:
        rivers[re.sub(r"^(sg|btg|ulu)\s+", "", norm(stream["name"]))].append(stream)
    return by_name, rivers


def match(admin: str, geonames: str, *osm: str) -> None:
    from shapely.geometry import Point

    shapes = boundaries(admin)
    by_name, rivers = gazetteer(geonames, list(osm))
    villages = {}
    for row in json.loads(LIST.read_text(encoding="utf-8"))["villages"]:
        key = (row["division"], norm(row["name"]))
        if key in villages:  # a few villages were electrified in two phases and are listed twice
            villages[key]["households"] += row["households"]
        else:
            villages[key] = dict(row)

    placed, unplaced = [], []
    for row in villages.values():
        division = shapes.get(("5", row["division"]))
        district = shapes.get(("6", DISTRICT_NAMES.get(row["district"], row["district"])))

        def inside(place, shape, margin):
            return shape is not None and shape.buffer(margin).contains(Point(place["ll"][1], place["ll"][0]))

        parts, other_names = name_parts(row["name"])
        river_names = []
        for part in parts + other_names:
            words = part.split()
            if len(words) > 1 and words[0] in ("ng", "long", "sg", "btg", "lbk", "ba"):
                river = " ".join(words[1:])
                while river not in rivers and " " in river:  # "Ng Pelagus Asal" -> Pelagus
                    river = river.rsplit(" ", 1)[0]
                if words[0] != "btg":  # main rivers such as the Rajang are too long to place anything by
                    river_names.append((words[0], river))
        river_points = [s for _, river in river_names for s in rivers.get(river, []) if inside(s, division, 0.1)]

        def score(place):
            value = 2.0 if inside(place, district, 0.05) else 0.0
            value += sum(0.5 for part in parts[1:] if part in norm(place["name"]))
            if river_points:
                nearest = min(km(place["ll"], point["ll"]) for point in river_points)
                value += 2 if nearest < 10 else (1 if nearest < 25 else -1)
            return value

        def best(candidates):
            unique = list({(c["ll"], c["name"]): c for c in candidates if inside(c, division, 0.1)}.values())
            if not unique:
                return None, "no match"
            ranked = sorted(unique, key=score, reverse=True)
            rivals = [c for c in ranked[1:] if score(c) >= score(ranked[0]) and km(c["ll"], ranked[0]["ll"]) > 6]
            return (None, "several places share the name") if rivals else (ranked[0], "")

        named = [c for key in [parts[0]] + other_names for c in by_name.get(key, [])]
        if river_points:
            named = [c for c in named if min(km(c["ll"], p["ll"]) for p in river_points) < 12]
        else:
            named = [c for c in named if inside(c, district, 0.03)]
        found, reason = best(named)
        near = ""
        if found is None:
            candidates = []
            for kind, river in river_names:
                if kind not in ("ng", "long", "ba"):
                    continue
                own = [c for key in (f"ng {river}", f"long {river}") for c in by_name.get(key, [])] + rivers.get(river, [])
                own = [c for c in own if inside(c, division, 0.1)]
                others = [s for _, r in river_names if r != river for s in rivers.get(r, []) if inside(s, division, 0.1)]
                if others and len(own) > 1:
                    joining = min(own, key=lambda c: min(km(c["ll"], o["ll"]) for o in others))
                    if min(km(joining["ll"], o["ll"]) for o in others) < 30:
                        own = [joining]
                candidates += own
                if candidates:
                    break
            found, river_reason = best(candidates)
            if found is not None:
                near = found["name"]
            elif reason != "several places share the name":
                reason = river_reason
        if found is None:
            unplaced.append({**row, "reason": reason})
            continue
        kind = 1 if re.match(r"(rh|uma)\b", norm(row["name"])) else 0
        placed.append([row["name"], round(found["ll"][0], 4), round(found["ll"][1], 4), row["households"], kind, near])

    placed.sort(key=lambda pin: pin[0].lower())
    households = sum(v["households"] for v in villages.values())
    OUT.write_text(json.dumps({"source": SOURCE, "listed": len(villages), "households": households, "sares": placed},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    lines = ["# SARES villages not yet on the Around me map", "",
             f"{len(unplaced)} of the {len(villages)} SARES villages have no public location yet. Most are longhouses "
             "named after their headman that neither OpenStreetMap nor GeoNames lists, and whose address names no "
             "river mouth. To add one, give it a location in OpenStreetMap or ask a caretaker for its coordinates, "
             "then rerun `scripts/build_area_places.py match`.", "",
             "| Division | District | Village | Households | Why |", "|---|---|---|---|---|"]
    lines += [f"| {r['division']} | {r['district']} | {r['name'].replace('|', '/')} | {r['households']} | {r['reason']} |"
              for r in sorted(unplaced, key=lambda r: (r["division"], r["district"], r["name"]))]
    UNPLACED.write_text("\n".join(lines) + "\n", encoding="utf-8")
    approximate = sum(1 for pin in placed if pin[5])
    print(f"placed {len(placed)} of {len(villages)} ({len(placed) - approximate} by name, {approximate} at a river mouth); "
          f"households {sum(pin[3] for pin in placed)} of {households}")


if __name__ == "__main__":
    command, *paths = sys.argv[1:] or [""]
    if command == "parse" and len(paths) == 1:
        parse(*paths)
    elif command == "match" and len(paths) >= 3:
        match(*paths)
    else:
        raise SystemExit(__doc__)
