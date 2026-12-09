"""Export the local shelter-pet database back to the seed files.

The daily checker (check_shelters.py) writes its updates - new
arrivals, age and fee changes, adopted pets - into the local
database (verifiedpets.db). The live site, though, seeds from
shelter_seed_data.jsonl on a fresh start, so a redeploy would
lose every checker update unless the seed is refreshed first.
This script writes the seed back out from the database, in the
same shape build_shelter_seed.py produces, so the two stay in
step:

    python3 check_shelters.py
    python3 export_seed_from_db.py

Only pets that are really listed go in the seed: real shelter
pets (source 'shelter') with status 'available' and their own
real photo. Pets still waiting for a photo (status 'pending')
and adopted pets are left out, exactly as build_shelter_seed.py
leaves them out - the checker keeps tracking them and lists
them the moment a photo shows up. Nothing is deleted: the
script only rewrites the seed file from what the database
already holds, and it refuses to write if a listed pet's photo
file is missing from static/images/.

Run it from this folder. It prints how many pets it wrote and
which shelters they came from.
"""

import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_shelters  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "verifiedpets.db")
SEED_PATH = os.path.join(BASE_DIR, "shelter_seed_data.jsonl")

# The seed row fields, in the order build_shelter_seed.py writes
# them (shelter_pet_row order, then shelter_key last).
FIELDS = [
    "name", "species", "breed", "age_months", "age_label", "size",
    "gender", "price", "location", "photo", "description",
    "verified", "verification_status", "vet_name", "vet_clinic",
    "vet_date", "vaccines", "health_note", "spayed_neutered",
    "status", "source", "external_id", "shelter_name",
    "shelter_phone", "shelter_address", "shelter_url",
]


def main(db_path=None, seed_path=None):
    db_path = db_path or DB_PATH
    seed_path = seed_path or SEED_PATH
    key_by_name = {s["name"]: s["key"] for s in check_shelters.SHELTERS}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM pets WHERE source = 'shelter'"
        " AND status = 'available'").fetchall()
    conn.close()
    pets = []
    missing_photos = []
    seen_ids = set()
    for row in rows:
        row = dict(row)
        if row["external_id"] in seen_ids:
            print("skipping duplicate pet %s (%s)"
                  % (row["external_id"], row["name"]))
            continue
        seen_ids.add(row["external_id"])
        key = key_by_name.get(row["shelter_name"])
        if key is None:
            print("skipping pet from unknown shelter: %s (%s)"
                  % (row["shelter_name"], row["name"]))
            continue
        photo_path = os.path.join(check_shelters.IMAGES_DIR, row["photo"])
        if not os.path.exists(photo_path):
            missing_photos.append((row["name"], row["photo"]))
            continue
        out = {f: row[f] for f in FIELDS}
        out["shelter_key"] = key
        pets.append(out)
    if missing_photos:
        print("REFUSING to write: %d listed pets have no photo file:"
              % len(missing_photos))
        for name, photo in missing_photos[:20]:
            print("  %s | %s" % (name, photo))
        sys.exit(1)
    pets.sort(key=lambda r: (r["shelter_key"], r["name"]))
    with open(seed_path, "w", encoding="utf-8") as f:
        for row in pets:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    shelters = sorted({r["shelter_name"] for r in pets})
    print("Wrote %s with %d real shelter pets from %d shelters"
          % (seed_path, len(pets), len(shelters)))
    return len(pets)


if __name__ == "__main__":
    main()
