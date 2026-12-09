"""End-to-end test of the Turso path. Run with:
python3 test_turso_path.py

Points TURSO_DATABASE_URL at a throwaway local file and runs the
app through the real libsql client: home page, pet page, sign-up,
favoriting a pet, and the admin page saying Turso, plus the daily
shelter checker against the same file. It never touches the live
Turso database or the live Adopt-a-Pet pages (the shelter fetcher
is stubbed with the saved fixtures, like test_app.py).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TURSO_FILE = "/tmp/test_pets_turso_path.db"
if os.path.exists(TURSO_FILE):
    os.remove(TURSO_FILE)
os.environ["TURSO_DATABASE_URL"] = TURSO_FILE
os.environ["TURSO_AUTH_TOKEN"] = "test-token"

import db as dbmod  # noqa: E402
import app as appmod  # noqa: E402
import check_shelters as csmod  # noqa: E402

appmod.app.config["TESTING"] = True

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


check("app knows it is on Turso", dbmod.using_turso() is True)

# Home page: all seeded shelter pets, plus the demo pets.
r = client.get("/")
check("home loads on Turso", r.status_code == 200)
check("home shows 12652 real shelter pets",
      b"12652 real shelter pets" in r.data)
check("home shows Lola the shelter cat", b"Lola" in r.data)
check("home shows shelter Rocky", b"Rocky" in r.data)
check("home shows demo Buddy", b"Buddy" in r.data)

# Pet page.
r = client.get("/pet/1")
check("pet page loads on Turso", r.status_code == 200)
check("pet page shows vet name", b"Dr. Emily Carter" in r.data)

# Sign up and log in, then favorite a pet.
r = client.post("/register", data={
    "name": "Tara Turso", "email": "tara@example.com",
    "password": "tara123", "role": "buyer",
    "phone": "(336) 555-0100", "location": "Eden, NC"},
    follow_redirects=True)
check("register works on Turso", b"Account created" in r.data)
r = login("tara@example.com", "tara123")
check("new user can log in on Turso", b"Welcome back, Tara Turso" in r.data)
r = client.post("/favorite/1", follow_redirects=True)
check("favoriting works on Turso", b"favorites" in r.data.lower())
r = client.get("/favorites")
check("favorites page shows Buddy", b"Buddy" in r.data)

# Admin page says the app is on Turso.
login("admin@verifiedpets.com", "admin123")
r = client.get("/admin")
check("admin page loads on Turso", r.status_code == 200)
check("admin page says Turso (live database)",
      b"Turso (live database)" in r.data)

# The checker can create a shelter user through the same
# connection (exercises lastrowid on the wrapped cursor).
with appmod.app.app_context():
    db = appmod.get_db()
    new_id = csmod.shelter_user_id(db, {
        "key": "test-shelter", "name": "Test Shelter",
        "phone": "(336) 555-0000", "location": "Eden, NC"})
    check("checker can create a shelter user on Turso",
          isinstance(new_id, int) and new_id > 0)
    db.commit()

# Daily shelter check runs against the same Turso file, using the
# saved fixtures instead of the live shelter pages.
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "tests", "fixtures")


def _read_fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def _test_fetcher(url):
    import re as _re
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
r = client.post("/admin/check-shelters", follow_redirects=True)
check("admin shelter check runs on Turso", b"Shelter check done" in r.data)
check("admin shelter check adds none on Turso",
      b"0 new pets added" in r.data)
r = client.get("/admin")
check("admin page shows shelter checks on Turso",
      b"Friends of Eden Animal Shelter" in r.data)
csmod.fetch_page = _orig_fetch
csmod.download_photo = _orig_download

# The data the app wrote is really in the file, read back through
# a plain libsql connection — so the app truly talked to Turso's
# client, not a hidden SQLite file.
import libsql  # noqa: E402

raw = libsql.connect(TURSO_FILE)
check("raw libsql sees 12652 available shelter pets",
      raw.execute("SELECT COUNT(*) FROM pets WHERE source = 'shelter'"
                  " AND status = 'available'").fetchone()[0] == 12652)
check("raw libsql sees the 175 held pets waiting for a photo",
      raw.execute("SELECT COUNT(*) FROM pets WHERE source = 'shelter'"
                  " AND status = 'pending'").fetchone()[0] == 175)
check("raw libsql sees 7 demo pets (6 listed + Rocky pending)",
      raw.execute("SELECT COUNT(*) FROM pets WHERE source = 'demo'"
                  ).fetchone()[0] == 7)
check("raw libsql sees 100 users (98 seeded + Tara + 1 test shelter)",
      raw.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 100)
check("raw libsql sees the new user",
      raw.execute("SELECT COUNT(*) FROM users WHERE email = ?",
                  ("tara@example.com",)).fetchone()[0] == 1)
check("raw libsql sees the favorite",
      raw.execute("SELECT COUNT(*) FROM favorites").fetchone()[0] == 1)
check("raw libsql sees shelter check rows",
      raw.execute("SELECT COUNT(*) FROM shelter_checks").fetchone()[0] > 0)
raw.close()

os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)
os.remove(TURSO_FILE)
check("env vars cleaned up", dbmod.using_turso() is False)

print("\n%d checks passed." % PASSED)
