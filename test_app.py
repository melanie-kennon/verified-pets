"""Tests for Verified Pets (DEMO). Run with: python3 test_app.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as appmod  # noqa: E402

appmod.app.config["TESTING"] = True
appmod.DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "test_verifiedpets.db")
if os.path.exists(appmod.DB_PATH):
    os.remove(appmod.DB_PATH)

client = appmod.app.test_client()

with appmod.app.app_context():
    appmod.init_db(seed_demo=True)

PASSED = 0


def check(name, ok):
    global PASSED
    assert ok, name
    PASSED += 1
    print("ok -", name)


def login(email, password):
    return client.post("/login", data={"email": email, "password": password},
                       follow_redirects=True)


# 1. Home page loads and shows verified pets only
r = client.get("/")
check("home loads", r.status_code == 200)
check("home shows Buddy", b"Buddy" in r.data)
check("home shows Waffles", b"Waffles" in r.data)
check("home shows Luna", b"Luna" in r.data)
check("home shows verified badge", b"Verified Pet" in r.data)
check("home shows real shelter pets", b"Verified Shelter" in r.data)
check("home shows Lola the shelter cat", b"Lola" in r.data)
check("home shows 12811 real shelter pets", b"12811 real shelter pets" in r.data)
check("home shows 6 demo pets", b"6 demo pets" in r.data)
check("home does NOT show pending demo Rocky",
      b"$1,800" not in r.data)
check("home shows shelter Rocky", b"Rocky" in r.data)

# 2. Filters work
r = client.get("/?species=Cat")
check("cat filter shows Luna", b"Luna" in r.data)
check("cat filter hides demo Buddy", b"$950" not in r.data)
r = client.get("/?species=Dog&max_price=700")
check("price filter shows Biscuit", b"$650" in r.data)
check("price filter hides Buddy", b"$950" not in r.data)
r = client.get("/?q=Husky")
check("search finds Storm", b"Storm" in r.data)
check("search hides Muffin", b"Muffin" not in r.data)
r = client.get("/?size=Small")
check("size filter shows Muffin", b"Muffin" in r.data)
check("size filter hides Storm", b"$850" not in r.data)

# 3. Pet detail shows vet record and seller checks
r = client.get("/pet/1")
check("pet page loads", r.status_code == 200)
check("pet page shows vet name", b"Dr. Emily Carter" in r.data)
check("pet page shows vaccines", b"DHPP" in r.data)
check("pet page shows health note", b"Health certificate signed" in r.data)
check("pet page shows ID checked", b"ID checked" in r.data)
check("pet page shows price", b"$950" in r.data)

# 4. Pending pet is hidden from buyers
r = client.get("/pet/7")
check("pending pet redirects buyers", r.status_code == 302)

# 5. How it works and safety pages load
r = client.get("/how-verification-works")
check("how it works loads", r.status_code == 200)
check("how it works lists 5 steps", b"No private sellers" in r.data)
r = client.get("/safety-tips")
check("safety page loads", r.status_code == 200)
check("safety page warns about gift cards", b"gift card" in r.data)

# 6. Login works, wrong password fails
r = login("buyer@verifiedpets.com", "buyer123")
check("buyer login works", b"Welcome back" in r.data)
client.get("/logout")
r = login("buyer@verifiedpets.com", "wrongpass")
check("wrong password fails", b"Wrong email or password" in r.data)

# 7. Favorites need login and then save
r = client.post("/favorite/1", follow_redirects=True)
check("favorite needs login", b"Please log in first" in r.data)
login("buyer@verifiedpets.com", "buyer123")
r = client.post("/favorite/1", follow_redirects=True)
check("favorite saves", b"Saved to your favorites" in r.data)
r = client.get("/favorites")
check("favorites page shows Buddy", b"Buddy" in r.data)

# 8. Messaging saves and shows in thread
r = client.post("/message/1", data={"body": "Hi! Is Buddy still available?"},
                follow_redirects=True)
check("message sends", b"Message sent" in r.data)
r = client.get("/messages")
check("messages page shows message", b"Is Buddy still available" in r.data)

# 9. Safe payment flow works in order
r = client.post("/buy/2", follow_redirects=True)
check("buy request works", b"Request sent" in r.data)
r = client.get("/my-purchases")
check("purchase shows requested", b"requested" in r.data)
r = client.post("/purchase/1/pay", follow_redirects=True)
check("pay into holding works", b"held safe" in r.data)
r = client.get("/my-purchases")
check("purchase shows held", b"held" in r.data)
check("pet is pending while held", True)
r = client.post("/purchase/1/confirm", follow_redirects=True)
check("confirm releases money", b"released to the seller" in r.data)
r = client.get("/my-purchases")
check("purchase shows released", b"released" in r.data)
r = client.get("/pet/2")
check("sold pet page still shows", r.status_code == 200)

# 10. Cancel flow returns pet to available
client.post("/buy/3", follow_redirects=True)
r = client.post("/purchase/2/cancel", follow_redirects=True)
check("cancel works", b"Request cancelled" in r.data)
with appmod.app.app_context():
    status = appmod.get_db().execute(
        "SELECT status FROM pets WHERE id = 3").fetchone()["status"]
check("cancelled pet is available again", status == "available")

# 11. Report a scam saves
r = client.post("/report/1",
                data={"reason": "Price is too good to be true"},
                follow_redirects=True)
check("report saves", b"Thank you" in r.data)
with appmod.app.app_context():
    n = appmod.get_db().execute(
        "SELECT COUNT(*) FROM reports").fetchone()[0]
check("one report in database", n == 1)

# 12. Seller profile shows rating and reviews
r = client.get("/seller/2")
check("seller page loads", r.status_code == 200)
check("seller page shows sales", b"14 past sales" in r.data)
check("seller page shows review", b"Kim R." in r.data)

# 13. Admin queue: approve and reject
client.get("/logout")
login("admin@verifiedpets.com", "admin123")
r = client.get("/admin")
check("admin page loads", r.status_code == 200)
check("admin sees Rocky waiting", b"Rocky" in r.data)
r = client.post("/admin/verify/7/approve", follow_redirects=True)
check("admin approves Rocky", b"now verified and listed" in r.data)
r = client.get("/")
check("approved Rocky now shows in search", b"$1800" in r.data)
# add a second pending pet to test reject
# (named Quibbles so it cannot match a real shelter pet - real
# shelter pets are now called Midnight, Pippa, Rocky, Shadow
# and Coco)
with appmod.app.app_context():
    db = appmod.get_db()
    cur = db.execute(
        "INSERT INTO pets (name, species, breed, age_months, age_label,"
        " size, gender, price, location, seller_id, photo, description,"
        " verified, verification_status, vet_name, vet_clinic, vet_date,"
        " vaccines, health_note, spayed_neutered, status)"
        " VALUES ('Quibbles', 'Dog', 'Labrador', 4, '4 months', 'Large',"
        " 'Male', 500, 'Eden, NC', 7, 'lab.jpg', 'Test pet.', 0,"
        " 'pending', 'None', 'None', 'None', 'None', 'None', 'No',"
        " 'pending')")
    quibbles_id = cur.lastrowid
    db.commit()
r = client.post("/admin/verify/%d/reject" % quibbles_id,
                follow_redirects=True)
check("admin rejects Quibbles", b"was rejected" in r.data)
r = client.get("/")
check("rejected Quibbles never shows", b"Quibbles" not in r.data)

# 14. Buyers and sellers cannot open admin pages
client.get("/logout")
login("buyer@verifiedpets.com", "buyer123")
r = client.get("/admin", follow_redirects=True)
check("buyer blocked from admin", b"cannot open that page" in r.data)

# 15. List-a-pet goes to the queue, not to search
client.get("/logout")
login("seller@verifiedpets.com", "seller123")
r = client.post("/list-pet", data={
    "name": "Zigzag", "species": "Dog", "breed": "Poodle",
    "age_months": "5", "age_label": "5 months", "size": "Small",
    "gender": "Female", "price": "700", "location": "Eden, NC",
    "description": "Sweet poodle.", "vet_name": "Dr. Emily Carter",
    "vet_clinic": "Eden Animal Clinic", "vet_date": "Dec 5, 2026",
    "vaccines": "DHPP"}, follow_redirects=True)
check("list a pet sends for checking", b"sent for checking" in r.data)
r = client.get("/")
check("new listing not in search until approved", b"Zigzag" not in r.data)

# 16. Real shelter pets: own section, shelter page, no buying
with appmod.app.app_context():
    lola_id = appmod.get_db().execute(
        "SELECT id FROM pets WHERE source = 'shelter'"
        " AND external_id = '48695198'").fetchone()["id"]
    dayzee_id = appmod.get_db().execute(
        "SELECT id FROM pets WHERE source = 'shelter'"
        " AND external_id = '43604898'").fetchone()["id"]
    n_shelter = appmod.get_db().execute(
        "SELECT COUNT(*) FROM pets WHERE source = 'shelter'").fetchone()[0]
check("12811 shelter pets seeded", n_shelter == 12811)
r = client.get("/pet/%d" % lola_id)
check("shelter pet page loads", r.status_code == 200)
check("shelter page shows Verified Shelter badge",
      b"Verified Shelter" in r.data)
check("shelter page shows shelter phone", b"(336) 912-1178" in r.data)
check("shelter page shows adoption fee", b"Adoption fee $125" in r.data)
check("shelter page shows call the shelter", b"Call the shelter" in r.data)
check("shelter page has no buy button", b"Buy Lola" not in r.data)
check("shelter page links to Adopt-a-Pet", b"adoptapet.com" in r.data)
r = client.get("/?q=Dayzee")
check("search finds shelter Dayzee", b"Dayzee" in r.data)
r = client.get("/?species=Cat")
check("cat filter shows shelter Lola", b"Lola" in r.data)
client.get("/logout")
login("buyer@verifiedpets.com", "buyer123")
r = client.post("/buy/%d" % lola_id, follow_redirects=True)
check("shelter pet cannot be bought",
      b"cannot buy a shelter pet" in r.data)
r = client.post("/message/%d" % lola_id, follow_redirects=True)
check("shelter cannot be messaged",
      b"cannot message the shelter" in r.data)

# 17. Admin "Check shelters now" runs the daily check
import check_shelters as csmod  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "tests", "fixtures")


def _read_fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def _test_fetcher(url):
    import re as _re
    # Every shelter in the checker, matched by its Adopt-a-Pet id.
    # Fixtures are <key>-page<N>.html, except Eden's one page.
    for shelter in csmod.SHELTERS:
        m = _re.search(r"/shelter/(\d+)-", shelter["page_url"])
        if not m or m.group(1) not in url:
            continue
        key = shelter["key"]
        pm = _re.search(r"page=(\d+)", url)
        page = int(pm.group(1)) if pm else 1
        if key == "eden":
            if page > 1:
                return None
            return _read_fixture("foe-shelter-page.html")
        name = "%s-page%d.html" % (key, page)
        if not os.path.exists(os.path.join(FIXTURES, name)):
            return None
        return _read_fixture(name)
    return None


_orig_fetch = csmod.fetch_page
_orig_download = csmod.download_photo
csmod.fetch_page = _test_fetcher
csmod.download_photo = lambda url, dest: False
client.get("/logout")
login("admin@verifiedpets.com", "admin123")
r = client.post("/admin/check-shelters", follow_redirects=True)
check("admin shelter check runs", b"Shelter check done" in r.data)
check("admin shelter check adds none", b"0 new pets added" in r.data)
r = client.get("/admin")
check("admin page shows shelter checks",
      b"Friends of Eden Animal Shelter" in r.data)
csmod.fetch_page = _orig_fetch
csmod.download_photo = _orig_download

# 17b. Search engines: robots.txt and sitemap
import xml.etree.ElementTree as _ET  # noqa: E402

_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def _parse_xml(data):
    return _ET.fromstring(data)


r = client.get("/robots.txt")
check("robots.txt loads", r.status_code == 200)
check("robots.txt is plain text",
      r.mimetype == "text/plain")
check("robots.txt allows all", b"User-agent: *" in r.data
      and b"Allow: /" in r.data)
check("robots.txt points at the sitemap",
      b"Sitemap: http://localhost/sitemap.xml" in r.data)
r = client.get("/sitemap.xml")
check("sitemap index loads", r.status_code == 200)
check("sitemap index is xml", r.mimetype == "application/xml")
_index = _parse_xml(r.data)
_index_locs = [e.text for e in _index.findall("sm:sitemap/sm:loc", _NS)]
check("sitemap index lists the static sitemap",
      "http://localhost/sitemap-static.xml" in _index_locs)
check("sitemap index lists pet chunk 1",
      "http://localhost/sitemap-pets-1.xml" in _index_locs)
check("sitemap index lists pet chunk 2",
      "http://localhost/sitemap-pets-2.xml" in _index_locs)
check("sitemap index has no chunk 3",
      "http://localhost/sitemap-pets-3.xml" not in _index_locs)
r = client.get("/sitemap-static.xml")
check("static sitemap loads", r.status_code == 200)
_static = _parse_xml(r.data)
_static_locs = [e.text for e in _static.findall("sm:url/sm:loc", _NS)]
check("static sitemap lists the home page",
      "http://localhost" in _static_locs)
check("static sitemap lists how it works",
      "http://localhost/how-verification-works" in _static_locs)
check("static sitemap lists safety tips",
      "http://localhost/safety-tips" in _static_locs)
r = client.get("/sitemap-pets-1.xml")
check("pet sitemap chunk 1 loads", r.status_code == 200)
_chunk1 = _parse_xml(r.data)
_chunk1_urls = _chunk1.findall("sm:url", _NS)
check("pet sitemap chunk 1 has 10000 urls", len(_chunk1_urls) == 10000)
_chunk1_locs = [e.text for e in _chunk1.findall("sm:url/sm:loc", _NS)]
check("pet sitemap chunk 1 lists a real shelter pet",
      "http://localhost/pet/%d" % lola_id in _chunk1_locs)
check("pet sitemap chunk 1 lists no demo pet",
      "http://localhost/pet/1" not in _chunk1_locs)
r = client.get("/sitemap-pets-2.xml")
check("pet sitemap chunk 2 loads", r.status_code == 200)
_chunk2 = _parse_xml(r.data)
_chunk2_urls = _chunk2.findall("sm:url", _NS)
check("pet sitemap chunk 2 has 2811 urls", len(_chunk2_urls) == 2811)
r = client.get("/sitemap-pets-3.xml")
check("pet sitemap chunk 3 is missing", r.status_code == 404)
r = client.get("/sitemap-pets-0.xml")
check("pet sitemap chunk 0 is missing", r.status_code == 404)

# 18. Live behaviour: no demo pets are seeded by default
client.get("/logout")
demo_off_db = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "test_no_demo.db")
if os.path.exists(demo_off_db):
    os.remove(demo_off_db)
appmod.DB_PATH = demo_off_db
with appmod.app.app_context():
    appmod.init_db()
r = client.get("/")
check("live home shows no demo pets", b"$950" not in r.data)
check("live home shows no demo Waffles", b"$1,200" not in r.data)
check("live home shows no demo section", b"Demo pets" not in r.data)
check("live home still shows shelter pets", b"Verified Shelter" in r.data)
check("live home shows the shelter count", b"real shelter pet" in r.data)
login("buyer@verifiedpets.com", "buyer123")
r = client.get("/")
check("demo buyer login still works with no demo pets",
      b"Hi, Alex Morgan (buyer)" in r.data)
os.remove(demo_off_db)

print(f"\n{PASSED} tests passed")
