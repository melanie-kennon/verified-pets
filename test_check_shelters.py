"""Tests for the daily shelter checker (check_shelters.py).

Run with: python3 test_check_shelters.py

These tests use saved copies of the shelters' Adopt-a-Pet pages
in tests/fixtures/, so they never touch the live sites.
"""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_shelters as cs  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "tests", "fixtures")

PASSED = 0


def check(name, ok):
    global PASSED
    assert ok, name
    PASSED += 1
    print("ok -", name)


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


# 1. Friends of Eden page: all 6 real pets, with photos
pets = cs.parse_available_pets(fixture("foe-shelter-page.html"))
check("eden page has 6 pets", len(pets) == 6)
names = {p["name"] for p in pets}
check("eden names are right",
      names == {"Lola", "Charlotte", "Dottie", "Cherry", "Walter",
                "Winston"})
lola = [p for p in pets if p["name"] == "Lola"][0]
check("lola is a cat", lola["species"] == "Cat")
check("lola breed is Domestic Shorthair",
      lola["breed"] == "Domestic Shorthair")
check("lola is female", lola["sex"] == "Female")
check("lola age is 8 mos", lola["age_label"] == "8 mos")
check("lola age is 8 months", lola["age_months"] == 8)
check("lola has a photo", lola["photo_url"] is not None)
check("lola page link is her own",
      "48695198" in lola["page_url"])
check("all eden pets have photos",
      all(p["photo_url"] for p in pets))

# 2. Rockingham page 1: 9 pets on the page, 8 dogs and cats
pets = cs.parse_available_pets(fixture("rockingham-page1.html"))
check("rockingham page 1 has 8 dogs and cats", len(pets) == 8)
names = {p["name"] for p in pets}
check("pig is skipped", "62136426" not in names)
saber = [p for p in pets if p["name"] == "Saber"][0]
check("saber is a dog", saber["species"] == "Dog")
check("saber is male", saber["sex"] == "Male")
check("saber age is 2 yrs", saber["age_label"] == "2 yrs")
check("saber has a photo", saber["photo_url"] is not None)
helmet = [p for p in pets if p["name"] == "Helmet"][0]
check("helmet has no photo", helmet["photo_url"] is None)

# 3. Rockingham page 2: different pets, Dayzee is there
pets = cs.parse_available_pets(fixture("rockingham-page2.html"))
check("rockingham page 2 has 9 pets", len(pets) == 9)
names = {p["name"] for p in pets}
check("page 2 has Dayzee", "Dayzee" in names)
check("page 2 has no page 1 pets", "Helmet" not in names)
dayzee = [p for p in pets if p["name"] == "Dayzee"][0]
check("dayzee age is 2 yrs 10 mos", dayzee["age_label"] == "2 yrs 10 mos")
check("dayzee is female", dayzee["sex"] == "Female")

# 4. Broken pages read as no pets, never a crash
check("empty page reads as no pets", cs.parse_available_pets("") == [])
check("garbage page reads as no pets",
      cs.parse_available_pets("<html><body>hello</body></html>") == [])
check("none reads as no pets", cs.parse_available_pets(None) == [])

# 5. Age labels turn into months
check("2 yrs 1 mo is 25 months", cs.age_to_months("2 yrs 1 mo") == 25)
check("5 mos is 5 months", cs.age_to_months("5 mos") == 5)
check("3 yrs is 36 months", cs.age_to_months("3 yrs") == 36)
check("1 yr 7 mos is 19 months", cs.age_to_months("1 yr 7 mos") == 19)
check("adult is about 3 years", cs.age_to_months("adult") == 36)
check("young is about 1 year", cs.age_to_months("young") == 12)
check("senior is about 7 years", cs.age_to_months("senior") == 84)
check("puppy is about 3 months", cs.age_to_months("puppy") == 3)
check("kitten is about 3 months", cs.age_to_months("kitten") == 3)
check("word ages work in any case", cs.age_to_months("Adult") == 36)
check("blank age still has no month count", cs.age_to_months("") is None)

# 5b. Word-age pages parse, and kittens with no sex listed yet parse
pets = cs.parse_available_pets(fixture("dekalb-lifeline-page1.html"))
check("dekalb page 1 has 9 pets", len(pets) == 9)
check("dekalb word ages parse",
      all(p["age_months"] is not None for p in pets))
pets = cs.parse_available_pets(fixture("atlanta-humane-page1.html"))
check("atlanta humane page 1 has 9 pets", len(pets) == 9)
unknown = [p for p in pets if p["sex"] == "Unknown"]
check("kitten with no sex listed shows Unknown", len(unknown) == 1)

# 6. Adoption fees match the shelters' own pages
eden = [s for s in cs.SHELTERS if s["key"] == "eden"][0]
rock = [s for s in cs.SHELTERS if s["key"] == "rockingham"][0]
check("eden cat fee is 125", cs.fee_for(eden, "Cat", 5) == 125)
check("eden dog fee is 125", cs.fee_for(eden, "Dog", 24) == 125)
check("rockingham cat fee is 15", cs.fee_for(rock, "Cat", 36) == 15)
check("rockingham puppy fee is 110", cs.fee_for(rock, "Dog", 9) == 110)
check("rockingham adult dog fee is 75", cs.fee_for(rock, "Dog", 24) == 75)
guilford = [s for s in cs.SHELTERS if s["key"] == "guilford"][0]
check("guilford dog fee is 75", cs.fee_for(guilford, "Dog", 24) == 75)
check("guilford senior dog fee is 25",
      cs.fee_for(guilford, "Dog", 84) == 25)
check("guilford senior cat fee is 10",
      cs.fee_for(guilford, "Cat", 96) == 10)
burl = [s for s in cs.SHELTERS if s["key"] == "burlington"][0]
check("burlington dog fee is 90", cs.fee_for(burl, "Dog", 24) == 90)
check("burlington cat fee is 50", cs.fee_for(burl, "Cat", 24) == 50)
forsyth = [s for s in cs.SHELTERS if s["key"] == "forsyth"][0]
check("forsyth puppy fee is 250", cs.fee_for(forsyth, "Dog", 9) == 250)
check("forsyth adult dog fee is 225",
      cs.fee_for(forsyth, "Dog", 24) == 225)
check("forsyth senior dog fee is 75",
      cs.fee_for(forsyth, "Dog", 84) == 75)
check("forsyth kitten fee is 150", cs.fee_for(forsyth, "Cat", 5) == 150)
check("forsyth adult cat fee is 125",
      cs.fee_for(forsyth, "Cat", 24) == 125)
check("forsyth senior cat fee is 50",
      cs.fee_for(forsyth, "Cat", 84) == 50)
person = [s for s in cs.SHELTERS if s["key"] == "person"][0]
check("person dog fee is 120", cs.fee_for(person, "Dog", 24) == 120)
check("person cat fee is 120", cs.fee_for(person, "Cat", 24) == 120)
davidson = [s for s in cs.SHELTERS if s["key"] == "davidson"][0]
check("davidson dog fee is 95", cs.fee_for(davidson, "Dog", 24) == 95)
check("davidson cat fee is 75", cs.fee_for(davidson, "Cat", 24) == 75)
caswell = [s for s in cs.SHELTERS if s["key"] == "caswell"][0]
check("caswell adult dog fee is 50",
      cs.fee_for(caswell, "Dog", 24) == 50)
check("caswell puppy fee is 75", cs.fee_for(caswell, "Dog", 9) == 75)
check("caswell adult cat fee is 30",
      cs.fee_for(caswell, "Cat", 24) == 30)
check("caswell kitten fee is 50", cs.fee_for(caswell, "Cat", 5) == 50)

# 6b. Every shelter's fees resolve to a real number
for _s in cs.SHELTERS:
    for _species in ("Dog", "Cat"):
        for _age in (3, 24, 96):
            _fee = cs.fee_for(_s, _species, _age)
            check("fee for %s %s at %d months is a number"
                  % (_s["key"], _species, _age),
                  isinstance(_fee, int) and _fee >= 0)
_kc = [s for s in cs.SHELTERS if s["key"] == "kitty-city-macon"][0]
check("kitty-city dog fee falls back to the cat fee",
      cs.fee_for(_kc, "Dog", 24) == 160)
_mc = [s for s in cs.SHELTERS if s["key"] == "marion-county"][0]
check("marion-county senior cat is free",
      cs.fee_for(_mc, "Cat", 96) == 0)
_yw = [s for s in cs.SHELTERS if s["key"] == "young-williams"][0]
check("young-williams cat over 3 years is free",
      cs.fee_for(_yw, "Cat", 96) == 0)
_rc = [s for s in cs.SHELTERS if s["key"] == "roanoke-rcacp"][0]
check("roanoke-rcacp cats are free",
      cs.fee_for(_rc, "Cat", 24) == 0)
check("90 shelters in the checker", len(cs.SHELTERS) == 90)

# 7. The daily check: add, two-miss rule, and failed pages
DB = os.path.join(HERE, "test_shelters.db")
if os.path.exists(DB):
    os.remove(DB)
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
conn.executescript("""
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL, role TEXT NOT NULL,
        phone TEXT NOT NULL, location TEXT NOT NULL,
        bio TEXT DEFAULT '', id_checked INTEGER NOT NULL DEFAULT 0,
        phone_checked INTEGER NOT NULL DEFAULT 0,
        past_sales INTEGER NOT NULL DEFAULT 0,
        member_since TEXT NOT NULL);
    CREATE TABLE pets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, species TEXT NOT NULL, breed TEXT NOT NULL,
        age_months INTEGER NOT NULL, age_label TEXT NOT NULL,
        size TEXT NOT NULL, gender TEXT NOT NULL, price INTEGER NOT NULL,
        location TEXT NOT NULL, seller_id INTEGER NOT NULL,
        photo TEXT NOT NULL, description TEXT NOT NULL,
        verified INTEGER NOT NULL DEFAULT 0,
        verification_status TEXT NOT NULL DEFAULT 'pending',
        vet_name TEXT NOT NULL, vet_clinic TEXT NOT NULL,
        vet_date TEXT NOT NULL, vaccines TEXT NOT NULL,
        health_note TEXT NOT NULL, spayed_neutered TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'available',
        source TEXT NOT NULL DEFAULT 'demo', external_id TEXT,
        shelter_name TEXT, shelter_phone TEXT, shelter_address TEXT,
        shelter_url TEXT, last_seen TEXT,
        missed_checks INTEGER NOT NULL DEFAULT 0);
""")
conn.execute(
    "INSERT INTO users (name, email, password_hash, role, phone,"
    " location, bio, id_checked, phone_checked, past_sales,"
    " member_since) VALUES ('Friends of Eden Animal Shelter',"
    " 'shelter-eden@verifiedpets.com', 'x', 'seller', '(336) 912-1178',"
    " 'Eden, NC', '', 1, 1, 0, 'Dec 2026')")
# Lola is listed right now; Ghost is not on any page any more.
conn.execute(
    "INSERT INTO pets (name, species, breed, age_months, age_label,"
    " size, gender, price, location, seller_id, photo, description,"
    " verified, verification_status, vet_name, vet_clinic, vet_date,"
    " vaccines, health_note, spayed_neutered, status, source,"
    " external_id, shelter_name, shelter_phone, shelter_address,"
    " shelter_url, last_seen, missed_checks)"
    " VALUES ('Lola', 'Cat', 'Domestic Shorthair', 8, '8 mos', 'Small',"
    " 'Female', 125, 'Eden, NC', 1, 'photo-coming-soon.svg', 'x', 1,"
    " 'verified', 'x', 'x', 'x', 'x', 'x', 'Yes', 'available',"
    " 'shelter', '48695198', 'Friends of Eden Animal Shelter',"
    " '(336) 912-1178', '426 Palmer Ct, Eden, NC 27288', 'x',"
    " '2026-12-01', 0)")
conn.execute(
    "INSERT INTO pets (name, species, breed, age_months, age_label,"
    " size, gender, price, location, seller_id, photo, description,"
    " verified, verification_status, vet_name, vet_clinic, vet_date,"
    " vaccines, health_note, spayed_neutered, status, source,"
    " external_id, shelter_name, shelter_phone, shelter_address,"
    " shelter_url, last_seen, missed_checks)"
    " VALUES ('Ghost', 'Cat', 'Tabby', 6, '6 mos', 'Small', 'Female',"
    " 125, 'Eden, NC', 1, 'photo-coming-soon.svg', 'x', 1, 'verified',"
    " 'x', 'x', 'x', 'x', 'x', 'Yes', 'available', 'shelter',"
    " '99999999', 'Friends of Eden Animal Shelter', '(336) 912-1178',"
    " '426 Palmer Ct, Eden, NC 27288', 'x', '2026-12-01', 0)")
conn.commit()
conn.close()


def eden_only_fetcher(url):
    if "88667" in url:
        return fixture("foe-shelter-page.html")
    return None


def failing_fetcher(url):
    return None


# The tests never touch the network: pretend every photo download
# works, so pets with a photo on the page are listed.
_orig_download = cs.download_photo
cs.download_photo = lambda url, dest: True

result = cs.run_check(DB, fetcher=eden_only_fetcher, download=True,
                      log=False)
check("check adds the 5 missing eden pets", result["added"] == 5)
check("rockingham check failed and is reported",
      "Rockingham County Animal Shelter" in result["failed"])
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
ghost = conn.execute(
    "SELECT * FROM pets WHERE name = 'Ghost'").fetchone()
check("ghost missed once but still listed",
      ghost["status"] == "available" and ghost["missed_checks"] == 1)
lola = conn.execute(
    "SELECT * FROM pets WHERE name = 'Lola'").fetchone()
check("lola still listed after check",
      lola["status"] == "available" and lola["missed_checks"] == 0)
n = conn.execute(
    "SELECT COUNT(*) FROM pets WHERE source = 'shelter'").fetchone()[0]
check("shelter pets total is 7 now", n == 7)
conn.close()

# Second check with the same pages: Ghost is gone twice now.
result = cs.run_check(DB, fetcher=eden_only_fetcher, download=True,
                      log=False)
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
ghost = conn.execute(
    "SELECT * FROM pets WHERE name = 'Ghost'").fetchone()
check("ghost marked adopted after two misses",
      ghost["status"] == "adopted")
check("ghost is reported adopted", "Ghost" in result["adopted"])
conn.close()

# A failed check changes nothing at all.
before = cs.run_check(DB, fetcher=failing_fetcher, download=True,
                      log=False)
check("failed check adds nothing", before["added"] == 0)
check("failed check adopts nothing", before["adopted"] == [])
check("all shelters reported failed",
      len(before["failed"]) == len(cs.SHELTERS))

# 8. A brand-new pet with no photo is tracked but NOT listed, and a
# pet whose photo shows up later is listed then
FAKE_PAGE = (
    '<html><body>{"availablePets":['
    '{"petId":12345678,"photoUrl":null,"primaryPhotoId":null,'
    '"name":"Newbie","clanId":2,"breed":"Tabby",'
    '"sex":"f","age":"4 mos","size":null,"description":"",'
    '"details":[],"address":{"city":"Eden","state":"NC"},'
    '"pdpRoute":"https://www.adoptapet.com/pet/12345678-eden-'
    'north-carolina-cat"}'
    ']}</body></html>'
)

FAKE_PAGE_PHOTO = FAKE_PAGE.replace(
    '"photoUrl":null',
    '"photoUrl":"https://example.com/newbie.jpg"')


def fake_fetcher(url):
    if "88667" in url:
        return FAKE_PAGE
    return None


def fake_photo_fetcher(url):
    if "88667" in url:
        return FAKE_PAGE_PHOTO
    return None


# No photo: Newbie is tracked, but nothing new is listed.
result = cs.run_check(DB, fetcher=fake_fetcher, download=False, log=False)
check("pet with no photo adds nothing to the listings",
      result["added"] == 0)
check("pet with no photo is held", result["held"] == 1)
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
newbie = conn.execute(
    "SELECT * FROM pets WHERE external_id = '12345678'").fetchone()
check("newbie is a shelter pet", newbie["source"] == "shelter")
check("newbie fee is 125", newbie["price"] == 125)
check("newbie has the placeholder photo",
      newbie["photo"] == "photo-coming-soon.svg")
check("newbie is held, not listed", newbie["status"] == "pending")
listed = conn.execute(
    "SELECT COUNT(*) FROM pets WHERE external_id = '12345678'"
    " AND status = 'available'").fetchone()[0]
check("newbie does not show in the listings", listed == 0)
conn.close()

# The photo shows up: Newbie is listed now.
result = cs.run_check(DB, fetcher=fake_photo_fetcher, download=True,
                      log=False)
check("pet with a photo now is listed", result["added"] == 1)
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
newbie = conn.execute(
    "SELECT * FROM pets WHERE external_id = '12345678'").fetchone()
check("newbie has her own real photo",
      newbie["photo"] == "shelter-12345678.jpg")
check("newbie is listed now", newbie["status"] == "available")
conn.close()

cs.download_photo = _orig_download

os.remove(DB)
print(f"\n{PASSED} tests passed")
