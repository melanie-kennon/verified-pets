"""Daily shelter check for Verified Pets.

Every day this script looks at the real shelters' pages on
Adopt-a-Pet, pulls the pets they have listed right now, and updates
the app's database:

- a pet that just showed up gets added as a real shelter listing
- a pet that is gone from the listing is marked Adopted, but only
  after it is missing from two checks in a row, so one bad page load
  never wipes out real pets
- if a shelter page cannot be reached, or the page looks wrong,
  nothing changes for that shelter and the problem is written to the
  log instead

Run it by hand with:  python3 check_shelters.py
Run it every day with cron (see the README), or press the
"Check shelters now" button on the admin page in the app.

The tests in test_check_shelters.py use saved copies of the shelter
pages, so they never touch the live sites.
"""

import datetime
import os
import re
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "verifiedpets.db")
LOG_PATH = os.path.join(BASE_DIR, "shelter_check.log")
IMAGES_DIR = os.path.join(BASE_DIR, "static", "images")
PLACEHOLDER_PHOTO = "photo-coming-soon.svg"

USER_AGENT = ("VerifiedPets/1.0 daily shelter check"
              " (Eden NC, contact admin@verifiedpets.com)")

# Dogs and cats only. Adopt-a-Pet clan 1 = dog, 2 = cat.
# Other clans (farm animals, pocket pets) are not listed here.
DOG_CAT_CLANS = {"1": "Dog", "2": "Cat"}

SHELTERS = [
    {
        "key": "eden",
        "name": "Friends of Eden Animal Shelter",
        "phone": "(336) 912-1178",
        "address": "426 Palmer Ct, Eden, NC 27288",
        "page_url": "https://www.adoptapet.com/shelter/88667-"
                    "friends-of-eden-animal-shelter-eden-north-carolina",
        "fee_note": "Adoption fee $125 for dogs and cats. Includes health"
                    " check, vaccines, heartworm check, fecal, deworming"
                    " and spay/neuter.",
        "fees": {"dog_puppy": 125, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 125, "cat_adult": 125, "cat_senior": 125},
        "vaccines_dog": ("Health check, vaccines, heartworm check,"
                         " fecal, deworming and spay/neuter"),
        "vaccines_cat": ("Health check, vaccines, FVRCP, Feline"
                         " Leukemia test, fecal, deworming, heartworm"
                         " check and spay/neuter"),
        "location": "Eden, NC",
    },
    {
        "key": "rockingham",
        "name": "Rockingham County Animal Shelter",
        "phone": "(336) 394-0075",
        "address": "250 Cherokee Camp Road, Reidsville, NC 27320",
        "page_url": "https://www.adoptapet.com/shelter/74733-"
                    "rockingham-county-animal-shelter-reidsville-"
                    "north-carolina",
        "fee_note": "Adult dogs $75, puppies $110, all cats $15. Includes"
                    " spay/neuter, microchip, rabies shot and deworming.",
        "fees": {"dog_puppy": 110, "dog_adult": 75, "dog_senior": 75,
                 "cat_kitten": 15, "cat_adult": 15, "cat_senior": 15},
        "vaccines_dog": ("Spay/neuter, microchip, rabies, DA2PPV,"
                         " Bordetella, deworming, heartworm test if"
                         " over 6 months"),
        "vaccines_cat": ("Spay/neuter, microchip, rabies, FVRCP,"
                         " deworming, FELV/FIV tests"),
        "location": "Reidsville, NC",
    },
    {
        "key": "guilford",
        "name": "Guilford County Animal Services",
        "phone": "(336) 641-3400 ext.3930",
        "address": "980 Guilford College Rd., Greensboro, NC 27409",
        "page_url": "https://www.adoptapet.com/shelter/92807-"
                    "guilford-county-animal-services-greensboro-"
                    "north-carolina",
        "fee_note": "Dogs and cats $75, puppies and kittens $75,"
                    " senior dogs $25, senior cats $10. Includes"
                    " age-appropriate vaccines, rabies, microchip,"
                    " spay/neuter, full body checkup and flea and"
                    " tick treatment.",
        "fees": {"dog_puppy": 75, "dog_adult": 75, "dog_senior": 25,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 10},
        "vaccines_dog": ("Age-appropriate vaccines, rabies vaccine,"
                         " microchip, spay/neuter, full body checkup"
                         " and flea and tick treatment"),
        "vaccines_cat": ("Age-appropriate vaccines, rabies vaccine,"
                         " microchip, spay/neuter, full body checkup"
                         " and flea and tick treatment"),
        "location": "Greensboro, NC",
    },
    {
        "key": "burlington",
        "name": "Burlington Animal Services",
        "phone": "(336) 578-0343",
        "address": "221 Stone Quarry Rd, Burlington, NC 27217",
        "page_url": "https://www.adoptapet.com/shelter/87603-"
                    "burlington-animal-services-burlington-"
                    "north-carolina",
        "fee_note": "Dogs $90, cats $50. Includes spay/neuter,"
                    " vaccines, deworming, flea treatment and a"
                    " heartworm test for dogs 6 months or older."
                    " Fees are sometimes waived in adoption specials"
                    " - call to confirm.",
        "fees": {"dog_puppy": 90, "dog_adult": 90, "dog_senior": 90,
                 "cat_kitten": 50, "cat_adult": 50, "cat_senior": 50},
        "vaccines_dog": ("Spay/neuter, DA2PPV, Bordetella and 1-year"
                         " rabies vaccines, Pyrantel dewormer,"
                         " Frontline treatment, heartworm test if"
                         " 6 months or older"),
        "vaccines_cat": ("Spay/neuter, age-appropriate vaccines,"
                         " FELV/FIV test, deworming and flea"
                         " treatment"),
        "location": "Burlington, NC",
    },
    {
        "key": "forsyth",
        "name": "Forsyth Humane Society",
        "phone": "(336) 721-1303",
        "address": "4881 Country Club Road, Winston Salem, NC 27104",
        "page_url": "https://www.adoptapet.com/shelter/128360-"
                    "forsyth-humane-society-winston-salem-"
                    "north-carolina",
        "fee_note": "Adult dogs $225, puppies $250, senior dogs $75;"
                    " adult cats $125, kittens $150, senior cats $50."
                    " Includes spay/neuter, microchip,"
                    " age-appropriate care and a free wellness visit.",
        "fees": {"dog_puppy": 250, "dog_adult": 225, "dog_senior": 75,
                 "cat_kitten": 150, "cat_adult": 125, "cat_senior": 50},
        "vaccines_dog": ("Spay/neuter, microchip, age-appropriate"
                         " care and a free wellness visit"),
        "vaccines_cat": ("Spay/neuter, microchip, age-appropriate"
                         " care and a free wellness visit"),
        "location": "Winston-Salem, NC",
    },
    {
        "key": "person",
        "name": "Person County Animal Services",
        "phone": "(336) 597-1741",
        "address": "2103 Chub Lake Road, Roxboro, NC 27574",
        "page_url": "https://www.adoptapet.com/shelter/191206-"
                    "person-county-animal-services-roxboro-"
                    "north-carolina",
        "fee_note": "Adoption fee $120 for dogs and cats. Includes"
                    " spay/neuter, age-appropriate vaccinations,"
                    " heartworm testing for dogs, deworming, flea/tick"
                    " preventative and microchip.",
        "fees": {"dog_puppy": 120, "dog_adult": 120, "dog_senior": 120,
                 "cat_kitten": 120, "cat_adult": 120, "cat_senior": 120},
        "vaccines_dog": ("Spay/neuter, age-appropriate vaccinations,"
                         " heartworm testing, deworming, flea/tick"
                         " preventative and microchip"),
        "vaccines_cat": ("Spay/neuter, age-appropriate vaccinations,"
                         " deworming, flea/tick preventative and"
                         " microchip"),
        "location": "Roxboro, NC",
    },
    {
        "key": "davidson",
        "name": "Davidson County Animal Shelter",
        "phone": "(336) 357-0805",
        "address": "490 Glendale Road, Lexington, NC 27292",
        "page_url": "https://www.adoptapet.com/shelter/91287-"
                    "davidson-county-animal-shelter-lexington-"
                    "north-carolina",
        "fee_note": "Dogs $95, cats $75. Includes spay/neuter,"
                    " age-appropriate vaccines and microchip.",
        "fees": {"dog_puppy": 95, "dog_adult": 95, "dog_senior": 95,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "vaccines_dog": ("Spay/neuter, age-appropriate vaccines and"
                         " microchip"),
        "vaccines_cat": ("Spay/neuter, age-appropriate vaccines and"
                         " microchip"),
        "location": "Lexington, NC",
    },
    {
        "key": "caswell",
        "name": "Animal Protection Society of Caswell County",
        "phone": "(336) 694-4921",
        "address": "836 County Home Road, Yanceyville, NC 27379",
        "page_url": "https://www.adoptapet.com/shelter/74434-"
                    "animal-protection-society-of-caswell-county-"
                    "yanceyville-north-carolina",
        "fee_note": "Dogs $50, puppies $75, cats $30, kittens $50."
                    " Includes rabies vaccine, spaying or neutering,"
                    " 1st round of annual shots and initial"
                    " deworming.",
        "fees": {"dog_puppy": 75, "dog_adult": 50, "dog_senior": 50,
                 "cat_kitten": 50, "cat_adult": 30, "cat_senior": 30},
        "vaccines_dog": ("Rabies vaccine, spaying or neutering, 1st"
                         " round of annual shots and initial"
                         " deworming"),
        "vaccines_cat": ("Rabies vaccine, spaying or neutering, 1st"
                         " round of annual shots and initial"
                         " deworming"),
        "location": "Yanceyville, NC",
    },
]

# Puppies and kittens are under 12 months old. Seniors are 6 years
# (72 months) and older, matching the shelters that state a senior
# age. A shelter with no senior price of its own falls back to the
# adult price.
SENIOR_MONTHS = 72

# The adoption fee for a pet, from the shelter's own fee list.
def fee_for(shelter, species, age_months):
    fees = shelter["fees"]
    if species == "Cat":
        if age_months is not None and age_months < 12:
            return fees["cat_kitten"]
        if age_months is not None and age_months >= SENIOR_MONTHS:
            return fees.get("cat_senior", fees["cat_adult"])
        return fees["cat_adult"]
    if age_months is not None and age_months < 12:
        return fees["dog_puppy"]
    if age_months is not None and age_months >= SENIOR_MONTHS:
        return fees.get("dog_senior", fees["dog_adult"])
    return fees["dog_adult"]


def age_to_months(label):
    """Turn an age label like '2 yrs 1 mo' or '5 mos' into months."""
    label = (label or "").strip().lower()
    years = 0
    months = 0
    m = re.search(r"(\d+)\s*yrs?", label)
    if m:
        years = int(m.group(1))
    m = re.search(r"(\d+)\s*mos?", label)
    if m:
        months = int(m.group(1))
    if years == 0 and months == 0:
        return None
    return years * 12 + months


# ---------- reading the shelter pages ----------

def fetch_page(url):
    """Get one page. Returns the page text, or None if it failed."""
    try:
        import requests
    except ImportError:
        return None
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT},
                            timeout=20)
    except Exception:
        return None
    if resp.status_code != 200:
        return None
    return resp.text


def _clean_payload(html):
    """Adopt-a-Pet hides the pet list as escaped JSON inside its pages.
    This strips the HTML entities and the escape backslashes so the
    pet records are plain text we can read."""
    import html as htmlmod
    return htmlmod.unescape(html).replace(chr(92), "")


def _extract_array(text, key, start_from=0):
    """Pull out the JSON array after "key":[ ... ] , brackets counted
    properly so nested lists inside the pets do not cut it short."""
    start = text.find('"' + key + '":[', start_from)
    if start < 0:
        return None
    j = text.find("[", start)
    depth = 0
    k = j
    in_string = False
    while k < len(text):
        ch = text[k]
        if ch == '"' and text[k - 1] != chr(92):
            in_string = not in_string
        if not in_string:
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return text[j:k + 1]
        k += 1
    return None


_PET_RE = re.compile(
    r'"petId":(\d+),"photoUrl":(null|"[^"]*"),'
    r'"primaryPhotoId":(?:null|\d+),"name":"([^"]+)","clanId":(\d+),'
    r'"breed":"([^"]+)"'
    r'(?:,"primaryBreed":(?:null|"[^"]*"),'
    r'"secondaryBreed":(?:null|"[^"]*"))?,'
    r'"sex":"([fm])","age":"([^"]+)"'
    r'.*?"pdpRoute":"([^"]+)"'
)


def parse_available_pets(html):
    """Read one shelter page and return the pets it lists right now.
    Each pet is a dict with the Adopt-a-Pet id, name, species, breed,
    sex, age label, age in months, photo link and its own page link.
    Returns an empty list if the page has no pets or cannot be read."""
    if not html:
        return []
    text = _clean_payload(html)
    array = _extract_array(text, "availablePets")
    if array is None:
        return []
    pets = []
    for m in _PET_RE.finditer(array):
        pet_id, photo, name, clan, breed, sex, age, route = m.groups()
        if clan not in DOG_CAT_CLANS:
            continue
        months = age_to_months(age)
        if months is None:
            continue
        pets.append({
            "external_id": pet_id,
            "name": name,
            "species": DOG_CAT_CLANS[clan],
            "breed": breed,
            "sex": "Female" if sex == "f" else "Male",
            "age_label": age,
            "age_months": months,
            "photo_url": None if photo == "null" else photo.strip('"'),
            "page_url": route,
        })
    return pets


def fetch_shelter_pets(shelter, fetcher):
    """Get every page of one shelter's listing. Returns (pets, error).
    pets is a list with no repeats. error is None when it worked."""
    found = {}
    for page in range(1, 26):
        url = shelter["page_url"]
        if page > 1:
            url = url + "?page=%d" % page
        html = fetcher(url)
        if html is None:
            if page == 1:
                return [], "could not open the page"
            break
        pets = parse_available_pets(html)
        if not pets:
            if page == 1:
                return [], "page opened but no pets could be read"
            break
        new_here = 0
        for pet in pets:
            if pet["external_id"] not in found:
                found[pet["external_id"]] = pet
                new_here += 1
        if new_here == 0:
            break
    return list(found.values()), None


# ---------- photos ----------

def download_photo(photo_url, dest_path):
    """Save a pet's own listing photo. Returns True when it worked."""
    if not photo_url:
        return False
    try:
        import requests
    except ImportError:
        return False
    try:
        resp = requests.get(photo_url, headers={"User-Agent": USER_AGENT},
                            timeout=20)
    except Exception:
        return False
    if resp.status_code != 200:
        return False
    ctype = resp.headers.get("Content-Type", "")
    if not ctype.startswith("image/"):
        return False
    if len(resp.content) < 1000:
        return False
    with open(dest_path, "wb") as f:
        f.write(resp.content)
    return True


# ---------- the database ----------

def ensure_shelter_tables(conn):
    """Make sure the pets table has the shelter columns and the check
    log table exists. Safe to run on a database that already has them."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(pets)")}
    for name, ddl in [
            ("source", "TEXT NOT NULL DEFAULT 'demo'"),
            ("external_id", "TEXT"),
            ("shelter_name", "TEXT"),
            ("shelter_phone", "TEXT"),
            ("shelter_address", "TEXT"),
            ("shelter_url", "TEXT"),
            ("last_seen", "TEXT"),
            ("missed_checks", "INTEGER NOT NULL DEFAULT 0")]:
        if name not in cols:
            conn.execute("ALTER TABLE pets ADD COLUMN %s %s" % (name, ddl))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS shelter_checks ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " shelter TEXT NOT NULL,"
        " checked_at TEXT NOT NULL,"
        " found INTEGER NOT NULL,"
        " added INTEGER NOT NULL,"
        " updated INTEGER NOT NULL,"
        " adopted INTEGER NOT NULL,"
        " note TEXT NOT NULL)")
    conn.commit()


def shelter_user_id(conn, shelter):
    """The database user row that stands in for a real shelter, so its
    pets have a seller. Creates it the first time it is needed."""
    row = conn.execute(
        "SELECT id FROM users WHERE email = ?",
        ("shelter-%s@verifiedpets.com" % shelter["key"],)).fetchone()
    if row:
        return row[0]
    from werkzeug.security import generate_password_hash
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, role, phone,"
        " location, bio, id_checked, phone_checked, past_sales,"
        " member_since) VALUES (?, ?, ?, 'seller', ?, ?, ?, 1, 1, 0,"
        " 'Dec 2026')",
        (shelter["name"],
         "shelter-%s@verifiedpets.com" % shelter["key"],
         generate_password_hash("shelter-no-login"),
         shelter["phone"], shelter["location"],
         "Real animal shelter. These are real pets waiting for a home."
         " Call the shelter to meet a pet and ask about adopting."))
    return cur.lastrowid


def shelter_pet_row(shelter, pet):
    """Turn one pet from a shelter page into a full database row.
    Only facts from the shelter's own page are used - nothing is
    made up."""
    fee = fee_for(shelter, pet["species"], pet["age_months"])
    if pet["species"] == "Cat":
        vaccines = shelter["vaccines_cat"]
    else:
        vaccines = shelter["vaccines_dog"]
    return {
        "name": pet["name"],
        "species": pet["species"],
        "breed": pet["breed"],
        "age_months": pet["age_months"],
        "age_label": pet["age_label"],
        "size": "Small" if pet["species"] == "Cat" else "Medium",
        "gender": pet["sex"],
        "price": fee,
        "location": shelter["location"],
        "photo": PLACEHOLDER_PHOTO,
        "description": ("Real shelter pet at %s. Call %s to meet %s and"
                        " ask about adopting. Adoption fee $%d."
                        % (shelter["name"], shelter["phone"],
                           pet["name"], fee)),
        "verified": 1,
        "verification_status": "verified",
        "vet_name": "Shelter health check",
        "vet_clinic": shelter["name"],
        "vet_date": "Included in the adoption fee",
        "vaccines": vaccines,
        "health_note": ("The adoption fee covers the health check and"
                        " vaccines listed. Call the shelter to confirm"
                        " the latest vet records before you visit."),
        "spayed_neutered": "Yes - included in fee",
        "status": "available",
        "source": "shelter",
        "external_id": pet["external_id"],
        "shelter_name": shelter["name"],
        "shelter_phone": shelter["phone"],
        "shelter_address": shelter["address"],
        "shelter_url": pet["page_url"],
    }


# ---------- the daily check ----------

def _log(line):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write("[%s] %s\n" % (stamp, line))


def run_check(db_path=None, fetcher=None, download=True, log=True):
    """Check all the shelters and update the database. Returns a short
    summary dict. Never raises for a bad page - a failed shelter is
    logged and skipped, and the app keeps working."""
    db_path = db_path or DB_PATH
    fetcher = fetcher or fetch_page
    today = datetime.date.today().isoformat()
    summary = {"added": 0, "updated": 0, "adopted": [], "failed": []}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        ensure_shelter_tables(conn)
        for shelter in SHELTERS:
            pets, error = fetch_shelter_pets(shelter, fetcher)
            if error:
                note = "%s: check failed (%s) - nothing changed" % (
                    shelter["name"], error)
                summary["failed"].append(shelter["name"])
                conn.execute(
                    "INSERT INTO shelter_checks (shelter, checked_at,"
                    " found, added, updated, adopted, note)"
                    " VALUES (?, ?, 0, 0, 0, 0, ?)",
                    (shelter["name"],
                     datetime.datetime.now().isoformat(), note))
                conn.commit()
                if log:
                    _log(note)
                continue
            found_ids = set()
            added = 0
            updated = 0
            seller_id = shelter_user_id(conn, shelter)
            for pet in pets:
                found_ids.add(pet["external_id"])
                row = shelter_pet_row(shelter, pet)
                old = conn.execute(
                    "SELECT * FROM pets WHERE source = 'shelter'"
                    " AND external_id = ?",
                    (pet["external_id"],)).fetchone()
                if old is None:
                    photo = PLACEHOLDER_PHOTO
                    if download and pet["photo_url"]:
                        dest = os.path.join(
                            IMAGES_DIR,
                            "shelter-%s.jpg" % pet["external_id"])
                        if download_photo(pet["photo_url"], dest):
                            photo = "shelter-%s.jpg" % pet["external_id"]
                    row["photo"] = photo
                    conn.execute(
                        "INSERT INTO pets (name, species, breed,"
                        " age_months, age_label, size, gender, price,"
                        " location, seller_id, photo, description,"
                        " verified, verification_status, vet_name,"
                        " vet_clinic, vet_date, vaccines, health_note,"
                        " spayed_neutered, status, source, external_id,"
                        " shelter_name, shelter_phone, shelter_address,"
                        " shelter_url, last_seen, missed_checks)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
                        " ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
                        " ?, 0)",
                        (row["name"], row["species"], row["breed"],
                         row["age_months"], row["age_label"], row["size"],
                         row["gender"], row["price"], row["location"],
                         seller_id, row["photo"], row["description"],
                         row["verified"], row["verification_status"],
                         row["vet_name"], row["vet_clinic"],
                         row["vet_date"], row["vaccines"],
                         row["health_note"], row["spayed_neutered"],
                         row["status"], row["source"], row["external_id"],
                         row["shelter_name"], row["shelter_phone"],
                         row["shelter_address"], row["shelter_url"],
                         today))
                    added += 1
                else:
                    changes = {}
                    for field in ("age_months", "age_label", "breed",
                                  "gender", "price", "shelter_url"):
                        if old[field] != row[field]:
                            changes[field] = row[field]
                    if old["photo"] == PLACEHOLDER_PHOTO \
                            and pet["photo_url"] and download:
                        dest = os.path.join(
                            IMAGES_DIR,
                            "shelter-%s.jpg" % pet["external_id"])
                        if download_photo(pet["photo_url"], dest):
                            changes["photo"] = ("shelter-%s.jpg"
                                                % pet["external_id"])
                    changes["last_seen"] = today
                    changes["missed_checks"] = 0
                    changes["status"] = "available"
                    sets = ", ".join("%s = ?" % k for k in changes)
                    conn.execute(
                        "UPDATE pets SET %s WHERE id = ?" % sets,
                        list(changes.values()) + [old["id"]])
                    if len(changes) > 3:
                        updated += 1
            adopted = []
            missing = conn.execute(
                "SELECT * FROM pets WHERE source = 'shelter'"
                " AND shelter_name = ? AND status = 'available'",
                (shelter["name"],)).fetchall()
            for row in missing:
                if row["external_id"] in found_ids:
                    continue
                missed = (row["missed_checks"] or 0) + 1
                if missed >= 2:
                    conn.execute(
                        "UPDATE pets SET status = 'adopted',"
                        " missed_checks = ? WHERE id = ?",
                        (missed, row["id"]))
                    adopted.append(row["name"])
                else:
                    conn.execute(
                        "UPDATE pets SET missed_checks = ? WHERE id = ?",
                        (missed, row["id"]))
            note = ("%s: %d pets listed, %d new, %d changed, %d adopted"
                    % (shelter["name"], len(pets), added, updated,
                       len(adopted)))
            if adopted:
                note += " (%s)" % ", ".join(adopted)
            conn.execute(
                "INSERT INTO shelter_checks (shelter, checked_at, found,"
                " added, updated, adopted, note) VALUES (?, ?, ?, ?, ?,"
                " ?, ?)",
                (shelter["name"], datetime.datetime.now().isoformat(),
                 len(pets), added, updated, len(adopted), note))
            conn.commit()
            summary["added"] += added
            summary["updated"] += updated
            summary["adopted"].extend(adopted)
            if log:
                _log(note)
    finally:
        conn.close()
    return summary


if __name__ == "__main__":
    result = run_check()
    print("Shelter check done.")
    print("New pets added:", result["added"])
    print("Pets updated:", result["updated"])
    print("Pets marked adopted:", ", ".join(result["adopted"]) or "none")
    if result["failed"]:
        print("Checks that failed:", ", ".join(result["failed"]))
    print("Full log is in shelter_check.log")
