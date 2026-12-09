"""Build the real shelter pet seed data for Verified Pets.

Reads the saved copies of the shelters' Adopt-a-Pet pages in
tests/fixtures/, pulls the pets they list, and writes
shelter_seed_data.jsonl (one JSON pet per line) and
shelter_seed_users.json (one JSON object per shelter). It also
downloads each pet's own listing photo into static/images/. Only
pets with a real photo are listed: a pet with no photo, or one whose
photo could not be downloaded, is left out of the seed and tracked
by the daily checker instead, so it appears automatically if a photo
shows up later. A pet listed at two shelters is seeded once, under
the first shelter that lists it.

Only facts from the shelter pages are used. Run it again any time
the seed data needs to be rebuilt from fresh page copies:

    python3 build_shelter_seed.py
"""

import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_shelters  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(BASE_DIR, "tests", "fixtures")

# Saved page copies per shelter, in the order they are listed on
# Adopt-a-Pet. Found by looking in tests/fixtures/ for
# <key>-page<N>.html, so a new shelter only needs its fixtures saved
# and an entry in check_shelters.py. Friends of Eden fits on one
# page, saved under its own name.
def _fixture_pages(key):
    if key == "eden":
        return ["foe-shelter-page.html"]
    import glob
    files = sorted(
        glob.glob(os.path.join(FIXTURES, "%s-page*.html" % key)),
        key=lambda p: int(p.rsplit("-page", 1)[1].split(".")[0]))
    return [os.path.basename(p) for p in files]

# One database user row per real shelter, so its pets have a seller.
SHELTER_USERS = [
    {
        "key": s["key"],
        "name": s["name"],
        "email": "shelter-%s@verifiedpets.com" % s["key"],
        "phone": s["phone"],
        "location": s["location"],
        "bio": ("Real animal shelter in %s. These are real pets"
                " waiting for a home. Call the shelter to meet a pet"
                " and ask about adopting." % s["location"]),
    }
    for s in check_shelters.SHELTERS
]


def load_fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def main():
    shelter_by_key = {s["key"]: s for s in check_shelters.SHELTERS}
    seen = set()
    pets = []
    for shelter in check_shelters.SHELTERS:
        for name in _fixture_pages(shelter["key"]):
            html = load_fixture(name)
            for pet in check_shelters.parse_available_pets(html):
                if pet["external_id"] in seen:
                    continue
                seen.add(pet["external_id"])
                pets.append((shelter["key"], pet))
    rows = []
    with_photos = 0
    held = 0
    for key, pet in pets:
        shelter = shelter_by_key[key]
        row = check_shelters.shelter_pet_row(shelter, pet)
        row["shelter_key"] = key
        if not pet["photo_url"]:
            # Only pets with a real photo are listed. The daily
            # checker still tracks this pet and lists it if a
            # photo shows up later.
            held += 1
            continue
        dest = os.path.join(check_shelters.IMAGES_DIR,
                            "shelter-%s.jpg" % pet["external_id"])
        # A photo already saved for this pet is kept, so a
        # rebuild does not download every photo again.
        if os.path.exists(dest) and os.path.getsize(dest) > 1000:
            row["photo"] = "shelter-%s.jpg" % pet["external_id"]
            with_photos += 1
        elif check_shelters.download_photo(pet["photo_url"], dest):
            row["photo"] = "shelter-%s.jpg" % pet["external_id"]
            with_photos += 1
        else:
            # The photo could not be downloaded, so this pet is
            # left out of the seed; the checker will try again.
            held += 1
            continue
        rows.append(row)
    rows.sort(key=lambda r: (r["shelter_key"], r["name"]))
    out = os.path.join(BASE_DIR, "shelter_seed_data.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    users_out = os.path.join(BASE_DIR, "shelter_seed_users.json")
    with open(users_out, "w", encoding="utf-8") as f:
        json.dump(SHELTER_USERS, f, ensure_ascii=False, indent=1)
    print("Wrote %s with %d real shelter pets (%d with photos, %d held"
          " for no photo)"
          % (out, len(rows), with_photos, held))
    for row in rows:
        print("  %s | %s | %s | %s | $%d | %s" % (
            row["shelter_name"], row["name"], row["breed"],
            row["age_label"], row["price"], row["photo"]))


if __name__ == "__main__":
    main()
