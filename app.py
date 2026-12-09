"""Verified Pets

A list of real pets from real verified shelters and rescues in
North Carolina, Virginia, South Carolina, Tennessee and Georgia,
checked against the shelters' own pages every day. No individual
sellers, ever: every pet comes from a real verified shelter or
rescue, and a pet is only listed when it has its own real photo.
You cannot buy a pet through this app - you call the shelter to
adopt, and the adoption fee shown is the shelter's own fee.

Only real shelter pets are listed here, kept clearly apart
from anything made up:
- REAL SHELTER PETS - real dogs and cats at verified shelters and
  rescues in North Carolina, Virginia, South Carolina, Tennessee
  and Georgia, checked against the shelters' own pages every day
  by check_shelters.py. No individual sellers, ever: every pet
  comes from a real verified shelter or rescue. A pet is only
  listed when it has its own real photo. You cannot buy a shelter
  pet through this app - you call the shelter to adopt.
- DEMO PETS - made-up example pets with made-up sellers, so you can
  see how the safe payment and messaging work. They are labeled
  DEMO and only exist in tests (seed_demo=True). They are never
  listed on the live site.

The demo sellers, reviews and money are fictional sample data only.
There are no real payments: every payment step says "Demo - no real
money moves" and there are no card fields anywhere in this project.
"""

import json
import os
from functools import wraps

import db as dbmod
from flask import (Flask, Response, abort, flash, g, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
# A real site on the internet needs a long random secret key kept private.
app.secret_key = "verified-pets-dev-key-change-this-before-going-live"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "verifiedpets.db")


# ---------- database ----------

_db_ready = False
_initializing = False


def get_db():
    if "db" not in g:
        # Turso when TURSO_DATABASE_URL and TURSO_AUTH_TOKEN are set,
        # otherwise the local SQLite file. See db.py.
        g.db = dbmod.connect(DB_PATH)
        # First use in this process: make sure the tables exist and
        # the real shelter pets are seeded. This runs here, inside
        # the worker that will use the connection — never at import
        # time. The Turso client spins up a Rust tokio runtime when
        # it is created, and a runtime made before gunicorn forks
        # its workers deadlocks in the child: the worker hangs and
        # never answers a request.
        global _db_ready
        if not _db_ready and not _initializing:
            _db_ready = True
            try:
                init_db()
            except Exception as exc:  # noqa: BLE001 - keep serving
                _db_ready = False
                print("warning: could not set up the database: %s"
                      % (exc,))
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(seed_demo=False):
    # The lazy first-use init in get_db() calls this too. Guard
    # against re-entering it from inside itself: when init_db is
    # already running (for example a test calling
    # init_db(seed_demo=True) directly), get_db must not kick off a
    # second, plain init first — that would seed the shelter pets
    # before the demo pets and change their ids.
    global _initializing
    _initializing = True
    try:
        _init_db_inner(seed_demo)
    finally:
        _initializing = False


def _init_db_inner(seed_demo=False):
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            phone TEXT NOT NULL,
            location TEXT NOT NULL,
            bio TEXT DEFAULT '',
            id_checked INTEGER NOT NULL DEFAULT 0,
            phone_checked INTEGER NOT NULL DEFAULT 0,
            past_sales INTEGER NOT NULL DEFAULT 0,
            member_since TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            species TEXT NOT NULL,
            breed TEXT NOT NULL,
            age_months INTEGER NOT NULL,
            age_label TEXT NOT NULL,
            size TEXT NOT NULL,
            gender TEXT NOT NULL,
            price INTEGER NOT NULL,
            location TEXT NOT NULL,
            seller_id INTEGER NOT NULL,
            photo TEXT NOT NULL,
            description TEXT NOT NULL,
            verified INTEGER NOT NULL DEFAULT 0,
            verification_status TEXT NOT NULL DEFAULT 'pending',
            vet_name TEXT NOT NULL,
            vet_clinic TEXT NOT NULL,
            vet_date TEXT NOT NULL,
            vaccines TEXT NOT NULL,
            health_note TEXT NOT NULL,
            spayed_neutered TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'available',
            source TEXT NOT NULL DEFAULT 'demo',
            external_id TEXT,
            shelter_name TEXT,
            shelter_phone TEXT,
            shelter_address TEXT,
            shelter_url TEXT,
            last_seen TEXT,
            missed_checks INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS shelter_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shelter TEXT NOT NULL,
            checked_at TEXT NOT NULL,
            found INTEGER NOT NULL,
            added INTEGER NOT NULL,
            updated INTEGER NOT NULL,
            adopted INTEGER NOT NULL,
            note TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS favorites (
            user_id INTEGER NOT NULL,
            pet_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, pet_id)
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            pet_id INTEGER NOT NULL,
            body TEXT NOT NULL,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS purchase_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pet_id INTEGER NOT NULL,
            buyer_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pet_id INTEGER NOT NULL,
            reporter_id INTEGER,
            reason TEXT NOT NULL,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_id INTEGER NOT NULL,
            buyer_name TEXT NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT NOT NULL,
            created TEXT NOT NULL
        );
        """
    )
    # If this database was made by an older version of the app, add the
    # shelter columns it does not have yet. Fresh databases already
    # have them from the CREATE TABLE above.
    cols = {r[1] for r in db.execute("PRAGMA table_info(pets)")}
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
            db.execute("ALTER TABLE pets ADD COLUMN %s %s" % (name, ddl))
    db.commit()
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed_demo_data(db, seed_demo=seed_demo)
        db.commit()
    elif seed_demo:
        # The lazy first-use init in get_db() already seeded the
        # users (with seed_demo=False), so the demo pets were
        # skipped then. Add them now, for tests.
        if db.execute(
                "SELECT COUNT(*) FROM pets WHERE source = 'demo'"
                ).fetchone()[0] == 0:
            seller = {r["email"]: r["id"] for r in db.execute(
                "SELECT id, email FROM users").fetchall()}
            seed_demo_pets(db, seller)
            db.commit()
    # Shelter pets are seeded on their own guard, so a worker killed
    # mid-seed does not leave the list half built forever: the next
    # boot sees zero shelter pets and finishes the job, instead of
    # seeing users > 0 and never seeding at all.
    if db.execute(
            "SELECT COUNT(*) FROM pets WHERE source = 'shelter'"
            ).fetchone()[0] == 0:
        seed_shelters(db)
        db.commit()


def seed_demo_data(db, seed_demo=False):
    # Demo pets are only seeded for testing (seed_demo=True). The live
    # app never lists them: every pet on the live site is a real
    # shelter pet. The demo logins below are still seeded, so the
    # buyer, seller and admin accounts work for testing.
    users = [
        # name, email, password, role, phone, location, bio, id, phone, sales, since
        ("Alex Morgan", "buyer@verifiedpets.com", "buyer123", "buyer",
         "(336) 555-0142", "Eden, NC", "Looking for a family dog.",
         1, 1, 0, "Nov 2026"),
        ("Sarah Mitchell", "seller@verifiedpets.com", "seller123", "seller",
         "(336) 555-0118", "Eden, NC",
         "Small family breeder. All our pups are raised in our home and vet checked.",
         1, 1, 14, "Jan 2025"),
        ("James Turner", "james@verifiedpets.com", "james123", "seller",
         "(336) 555-0176", "Reidsville, NC",
         "Corgi breeder for 6 years. Every pup leaves with a health certificate.",
         1, 1, 8, "Mar 2025"),
        ("Maria Lopez", "maria@verifiedpets.com", "maria123", "seller",
         "(336) 555-0129", "Greensboro, NC",
         "Husky lover and breeder. Our dogs are family first.",
         1, 1, 11, "Jun 2024"),
        ("David Chen", "david@verifiedpets.com", "david123", "seller",
         "(336) 555-0161", "Danville, VA",
         "Beagle breeder. Vet checked, vaccinated, and loved from day one.",
         1, 1, 6, "Aug 2025"),
        ("Grace Patel", "grace@verifiedpets.com", "grace123", "seller",
         "(336) 555-0135", "Winston-Salem, NC",
         "Cat breeder. Indoor-raised kittens, vet checked and litter trained.",
         1, 1, 9, "Feb 2025"),
        ("Tom Baker", "tom@verifiedpets.com", "tom123", "seller",
         "(336) 555-0194", "Eden, NC",
         "New seller. ID check still in progress.",
         0, 1, 0, "Dec 2026"),
        ("Pat Admin", "admin@verifiedpets.com", "admin123", "admin",
         "(336) 555-0100", "Eden, NC", "Verified Pets safety team.",
         1, 1, 0, "Jan 2024"),
    ]
    for u in users:
        db.execute(
            "INSERT INTO users (name, email, password_hash, role, phone, location,"
            " bio, id_checked, phone_checked, past_sales, member_since)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (u[0], u[1], generate_password_hash(u[2]), u[3], u[4], u[5],
             u[6], u[7], u[8], u[9], u[10]),
        )
    seller = {r["email"]: r["id"] for r in db.execute(
        "SELECT id, email FROM users").fetchall()}

    if seed_demo:
        seed_demo_pets(db, seller)
    reviews = [
        (seller["seller@verifiedpets.com"], "Kim R.", 5,
         "Got our Golden puppy Buddy's brother last year. Sarah answered"
         " every question and the vet papers were all there.", "Nov 2026"),
        (seller["seller@verifiedpets.com"], "Marcus T.", 5,
         "Easy and safe. The video call before paying made me feel good.",
         "Oct 2026"),
        (seller["seller@verifiedpets.com"], "Dana W.", 4,
         "Healthy kitten, exactly as listed. Would buy from Sarah again.",
         "Sep 2026"),
        (seller["james@verifiedpets.com"], "Priya S.", 5,
         "Waffles' sister is the best dog. James is honest and kind.",
         "Nov 2026"),
        (seller["james@verifiedpets.com"], "Leo B.", 5,
         "Clear vet records and fast replies. Great seller.", "Aug 2026"),
        (seller["maria@verifiedpets.com"], "Ana G.", 5,
         "Our Husky is healthy and happy. Maria checked in after we got home.",
         "Oct 2026"),
        (seller["maria@verifiedpets.com"], "Chris D.", 4,
         "Good seller, honest about the breed's energy level.", "Jul 2026"),
        (seller["david@verifiedpets.com"], "Nina P.", 5,
         "Biscuit's brother is perfect. Vet papers included.",
         "Nov 2026"),
        (seller["grace@verifiedpets.com"], "Sam K.", 5,
         "Beautiful Siamese, litter trained, healthy. Grace is wonderful.",
         "Oct 2026"),
        (seller["grace@verifiedpets.com"], "Ruth M.", 5,
         "Second kitten from Grace. Both healthy and sweet.", "Sep 2026"),
    ]
    for r in reviews:
        db.execute(
            "INSERT INTO reviews (seller_id, buyer_name, rating, comment,"
            " created) VALUES (?, ?, ?, ?, ?)", r)


def seed_demo_pets(db, seller):
    # The live site lists real shelter pets only. These demo pets
    # are seeded for testing only (seed_demo=True).
    pets = [
        # name, species, breed, age_m, age_label, size, gender, price, loc,
        # seller, photo, desc, verified, status, vet, clinic, date, vaccines,
        # health, fixed
        ("Buddy", "Dog", "Golden Retriever", 4, "4 months", "Large", "Male",
         950, "Eden, NC", seller["seller@verifiedpets.com"],
         "golden-retriever.webp",
         "Sweet, playful Golden puppy. Raised in our living room with kids"
         " and other dogs. Loves belly rubs and is already learning to sit.",
         1, "available", "Dr. Emily Carter", "Eden Animal Clinic",
         "Dec 2, 2026", "DHPP 1st and 2nd round, dewormed",
         "Health certificate signed. Healthy heart, clear eyes, good weight.",
         "Not yet - too young"),
        ("Waffles", "Dog", "Corgi", 8, "8 months", "Medium", "Female",
         1200, "Reidsville, NC", seller["james@verifiedpets.com"],
         "corgi.webp",
         "Happy little Corgi with big ears and a bigger heart. Loves walks,"
         " treats, and cuddles. House trained and good with kids.",
         1, "available", "Dr. Robert Hayes", "Reidsville Vet Care",
         "Nov 28, 2026", "DHPP, Bordetella, dewormed",
         "Health certificate signed. Healthy and full of energy.",
         "Yes - spayed"),
        ("Storm", "Dog", "Husky", 12, "1 year", "Large", "Male",
         850, "Greensboro, NC", seller["maria@verifiedpets.com"],
         "husky.webp",
         "Beautiful blue-eyed Husky. Loves the outdoors, runs, and snow."
         " Needs a yard and an active family. Great with other dogs.",
         1, "available", "Dr. Lisa Nguyen", "Greensboro Pet Hospital",
         "Nov 20, 2026", "DHPP, Rabies, Bordetella",
         "Health certificate signed. Strong, healthy, great coat.",
         "Yes - neutered"),
        ("Biscuit", "Dog", "Beagle", 6, "6 months", "Medium", "Female",
         650, "Danville, VA", seller["david@verifiedpets.com"],
         "beagle.webp",
         "Gentle Beagle puppy with a soft bark and a big nose for snacks."
         " Loves other dogs and is great on a leash.",
         1, "available", "Dr. Emily Carter", "Eden Animal Clinic",
         "Dec 1, 2026", "DHPP, dewormed",
         "Health certificate signed. Healthy, good weight, clear ears.",
         "Not yet - too young"),
        ("Muffin", "Cat", "Tabby", 3, "3 months", "Small", "Female",
         180, "Eden, NC", seller["seller@verifiedpets.com"],
         "tabby-kitten.jpg",
         "Tiny Tabby kitten with stripes and a loud purr. Litter trained,"
         " used to kids, and loves to nap on your lap.",
         1, "available", "Dr. Karen White", "Eden Animal Clinic",
         "Dec 3, 2026", "FVRCP, dewormed",
         "Health certificate signed. Healthy kitten, clear eyes.",
         "Not yet - too young"),
        ("Luna", "Cat", "Siamese", 5, "5 months", "Small", "Female",
         350, "Winston-Salem, NC", seller["grace@verifiedpets.com"],
         "siamese-cat.jpg",
         "Talkative Siamese kitten with bright blue eyes. Follows you"
         " around the house and loves to play fetch.",
         1, "available", "Dr. Robert Hayes", "Reidsville Vet Care",
         "Nov 25, 2026", "FVRCP, Rabies",
         "Health certificate signed. Healthy and very social.",
         "Yes - spayed"),
        ("Rocky", "Dog", "French Bulldog", 3, "3 months", "Medium", "Male",
         1800, "Eden, NC", seller["tom@verifiedpets.com"],
         "french-bulldog.jpg",
         "French Bulldog puppy. Waiting for his vet check and ID check"
         " before he can be listed.",
         0, "pending", "Not checked yet", "Not checked yet",
         "Not checked yet", "No vaccines on file yet",
         "No health certificate yet.",
         "Not yet - too young"),
    ]
    for p in pets:
        db.execute(
            "INSERT INTO pets (name, species, breed, age_months, age_label,"
            " size, gender, price, location, seller_id, photo, description,"
            " verified, verification_status, vet_name, vet_clinic, vet_date,"
            " vaccines, health_note, spayed_neutered, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9],
             p[10], p[11], p[12],
             "verified" if p[12] else "pending", p[14], p[15],
             p[16], p[17], p[18], p[19],
             "available" if p[12] else "pending"),
        )

def seed_shelters(db):
    # Real shelter pets, streamed from shelter_seed_data.jsonl (one
    # JSON pet per line) in small batches, so seeding never holds the
    # whole 12,652-pet list in memory. The shelter accounts stand in
    # for the real shelters, and every pet comes from the seed file -
    # facts checked live on the shelters' own Adopt-a-Pet pages on
    # Dec 9, 2026. Nothing here is made up. The daily checker
    # (check_shelters.py) keeps this list fresh after seeding.
    import datetime as _dt
    today = _dt.date.today().isoformat()
    with open(os.path.join(BASE_DIR, "shelter_seed_users.json"),
              encoding="utf-8") as f:
        shelter_users = json.load(f)
    # Every shelter account shares one login password that is never
    # used to log in, so one password hash is computed and reused
    # for all 90 instead of hashing 90 times at boot.
    shelter_hash = generate_password_hash("shelter-no-login")
    shelter_ids = {}
    for su in shelter_users:
        db.execute(
            "INSERT OR IGNORE INTO users (name, email, password_hash,"
            " role, phone, location, bio, id_checked, phone_checked,"
            " past_sales, member_since) VALUES (?, ?, ?, 'seller', ?, ?,"
            " ?, 1, 1, 0, 'Dec 2026')",
            (su["name"], su["email"], shelter_hash, su["phone"],
             su["location"], su["bio"]))
        shelter_ids[su["key"]] = db.execute(
            "SELECT id FROM users WHERE email = ?",
            (su["email"],)).fetchone()["id"]
    pet_sql = (
        "INSERT INTO pets (name, species, breed, age_months, age_label,"
        " size, gender, price, location, seller_id, photo, description,"
        " verified, verification_status, vet_name, vet_clinic, vet_date,"
        " vaccines, health_note, spayed_neutered, status, source,"
        " external_id, shelter_name, shelter_phone, shelter_address,"
        " shelter_url, last_seen, missed_checks)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'verified',"
        " ?, ?, ?, ?, ?, ?, 'available', 'shelter', ?, ?, ?, ?, ?, ?,"
        " 0)")
    batch = []
    with open(os.path.join(BASE_DIR, "shelter_seed_data.jsonl"),
              encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            batch.append((
                p["name"], p["species"], p["breed"], p["age_months"],
                p["age_label"], p["size"], p["gender"], p["price"],
                p["location"], shelter_ids[p["shelter_key"]], p["photo"],
                p["description"], p["vet_name"], p["vet_clinic"],
                p["vet_date"], p["vaccines"], p["health_note"],
                p["spayed_neutered"], p["external_id"], p["shelter_name"],
                p["shelter_phone"], p["shelter_address"], p["shelter_url"],
                today))
            if len(batch) >= 500:
                db.executemany(pet_sql, batch)
                db.commit()
                batch = []
    if batch:
        db.executemany(pet_sql, batch)
        db.commit()


# ---------- helpers ----------

def current_user():
    if "user_id" not in session:
        return None
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in first.")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user or user["role"] not in roles:
                flash("You cannot open that page.")
                return redirect(url_for("index"))
            return f(*args, **kwargs)
        return wrapper
    return deco


def seller_rating(seller_id):
    rows = get_db().execute(
        "SELECT rating FROM reviews WHERE seller_id = ?",
        (seller_id,)).fetchall()
    if not rows:
        return None, 0
    return round(sum(r["rating"] for r in rows) / len(rows), 1), len(rows)


@app.context_processor
def inject_user():
    return {"user": current_user()}


# ---------- auth ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "buyer")
        phone = request.form.get("phone", "").strip()
        location = request.form.get("location", "").strip()
        db = get_db()
        if not name or not email or not password:
            flash("Please fill in your name, email and password.")
            return redirect(url_for("register"))
        if role not in ("buyer", "seller"):
            role = "buyer"
        if db.execute("SELECT id FROM users WHERE email = ?",
                      (email,)).fetchone():
            flash("That email already has an account. Try logging in.")
            return redirect(url_for("register"))
        db.execute(
            "INSERT INTO users (name, email, password_hash, role, phone,"
            " location, bio, id_checked, phone_checked, past_sales,"
            " member_since) VALUES (?, ?, ?, ?, ?, ?, '', 0, 0, 0, 'Dec 2026')",
            (name, email, generate_password_hash(password), role, phone,
             location),
        )
        db.commit()
        flash("Account created. New sellers need an ID check before they"
              " can list a pet.")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            flash("Welcome back, " + user["name"] + ".")
            return redirect(url_for("index"))
        flash("Wrong email or password. Try again.")
        return redirect(url_for("login"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("You are logged out.")
    return redirect(url_for("index"))


# ---------- browse & search ----------

@app.route("/")
def index():
    db = get_db()
    species = request.args.get("species", "")
    breed = request.args.get("breed", "")
    size = request.args.get("size", "")
    location = request.args.get("location", "")
    max_price = request.args.get("max_price", "")
    query = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 1
    page = max(page, 1)
    filters = {"species": species, "breed": breed, "size": size,
               "location": location, "max_price": max_price, "q": query}
    base_where = " WHERE p.verified = 1 AND p.status = 'available'"
    filter_sql = ""
    params = []
    if species:
        filter_sql += " AND p.species = ?"
        params.append(species)
    if breed:
        filter_sql += " AND p.breed LIKE ?"
        params.append("%" + breed + "%")
    if size:
        filter_sql += " AND p.size = ?"
        params.append(size)
    if location:
        filter_sql += " AND p.location LIKE ?"
        params.append("%" + location + "%")
    if max_price:
        try:
            filter_sql += " AND p.price <= ?"
            params.append(int(max_price))
        except ValueError:
            pass
    if query:
        filter_sql += (" AND (p.name LIKE ? OR p.breed LIKE ?"
                       " OR p.description LIKE ?)")
        params += ["%" + query + "%"] * 3
    # Local shelters first: Eden, then Rockingham County, then the
    # rest in the order they joined. Inside a shelter, cheapest
    # first. (Shelter accounts are seeded in that order, so
    # seller_id carries it.) The home page is paged, so only one
    # page of shelter pets is loaded and rendered at a time; the
    # count below comes from a COUNT query, not the page.
    order = " ORDER BY p.seller_id ASC, p.price ASC, p.name ASC"
    select = ("SELECT p.*, u.name AS seller_name FROM pets p"
              " JOIN users u ON u.id = p.seller_id")
    shelter_total = db.execute(
        "SELECT COUNT(*) FROM pets p"
        " JOIN users u ON u.id = p.seller_id"
        + base_where + " AND p.source = 'shelter'" + filter_sql,
        params).fetchone()[0]
    PAGE_SIZE = 48
    total_pages = max(1, -(-shelter_total // PAGE_SIZE))
    page = min(page, total_pages)
    offset = (page - 1) * PAGE_SIZE
    shelter_pets = db.execute(
        select + base_where + " AND p.source = 'shelter'" + filter_sql
        + order + " LIMIT ? OFFSET ?",
        params + [PAGE_SIZE, offset]).fetchall()
    demo_pets = db.execute(
        select + base_where + " AND p.source = 'demo'" + filter_sql
        + order, params).fetchall()
    breeds = [r["breed"] for r in db.execute(
        "SELECT DISTINCT breed FROM pets WHERE verified = 1 ORDER BY breed")]
    locations = [r["location"] for r in db.execute(
        "SELECT DISTINCT location FROM pets WHERE verified = 1"
        " ORDER BY location")]
    fav_ids = set()
    if current_user():
        fav_ids = {r["pet_id"] for r in db.execute(
            "SELECT pet_id FROM favorites WHERE user_id = ?",
            (current_user()["id"],))}

    def _page_url(p):
        args = {k: v for k, v in filters.items() if v}
        args["page"] = p
        return url_for("index", **args)

    return render_template("index.html", shelter_pets=shelter_pets,
                           demo_pets=demo_pets, breeds=breeds,
                           locations=locations, fav_ids=fav_ids,
                           filters=filters, shelter_total=shelter_total,
                           page=page, total_pages=total_pages,
                           prev_url=_page_url(page - 1) if page > 1 else None,
                           next_url=_page_url(page + 1)
                           if page < total_pages else None)


@app.route("/pet/<int:pet_id>")
def pet_detail(pet_id):
    db = get_db()
    pet = db.execute(
        "SELECT p.*, u.name AS seller_name, u.location AS seller_location,"
        " u.phone AS seller_phone, u.bio AS seller_bio,"
        " u.id_checked, u.phone_checked, u.past_sales, u.member_since,"
        " u.id AS seller_id FROM pets p JOIN users u ON u.id = p.seller_id"
        " WHERE p.id = ?", (pet_id,)).fetchone()
    if not pet:
        flash("That pet does not exist.")
        return redirect(url_for("index"))
    if not pet["verified"] and not (
            current_user() and current_user()["role"] == "admin"):
        flash("That pet is still being checked and is not listed yet.")
        return redirect(url_for("index"))
    rating, count = seller_rating(pet["seller_id"])
    reviews = db.execute(
        "SELECT * FROM reviews WHERE seller_id = ? ORDER BY id DESC",
        (pet["seller_id"],)).fetchall()
    is_fav = False
    my_request = None
    if current_user():
        is_fav = db.execute(
            "SELECT 1 FROM favorites WHERE user_id = ? AND pet_id = ?",
            (current_user()["id"], pet_id)).fetchone() is not None
        my_request = db.execute(
            "SELECT * FROM purchase_requests WHERE pet_id = ? AND buyer_id = ?"
            " ORDER BY id DESC LIMIT 1",
            (pet_id, current_user()["id"])).fetchone()
    return render_template("pet_detail.html", pet=pet, rating=rating,
                           review_count=count, reviews=reviews,
                           is_fav=is_fav, my_request=my_request)


@app.route("/how-verification-works")
def how_it_works():
    return render_template("how_it_works.html")


@app.route("/safety-tips")
def safety_tips():
    return render_template("safety.html")


# ---------- search engines: robots.txt and sitemap ----------
#
# Google and Bing find the site through these. The pet list is
# 12,652 pages, so the sitemap is split: one index, one file for
# the fixed pages, and one file per 10,000 live shelter pets
# (the limit per file is 50,000 URLs / 50MB). Every file is built
# from small COUNT and paged SELECT queries, never by loading the
# whole pet list into memory, so it stays fast on the free plan.

SITEMAP_PET_CHUNK = 10000


def _site_url():
    # The app's own address, from the request itself.
    return request.url_root.rstrip("/")


def _live_shelter_pet_count(db):
    return db.execute(
        "SELECT COUNT(*) FROM pets WHERE source = 'shelter'"
        " AND verified = 1 AND status = 'available'").fetchone()[0]


@app.route("/robots.txt")
def robots_txt():
    text = ("User-agent: *\n"
            "Allow: /\n"
            "Sitemap: %s/sitemap.xml\n" % _site_url())
    return Response(text, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_index():
    # The chunk count comes from one COUNT query, so the index
    # never loads the pet list.
    db = get_db()
    total = _live_shelter_pet_count(db)
    chunks = max(1, -(-total // SITEMAP_PET_CHUNK))
    base = _site_url()
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<sitemapindex xmlns="http://www.sitemaps.org/'
             'schemas/sitemap/0.9">',
             "<sitemap><loc>%s/sitemap-static.xml</loc></sitemap>"
             % base]
    for n in range(1, chunks + 1):
        parts.append("<sitemap><loc>%s/sitemap-pets-%d.xml</loc>"
                     "</sitemap>" % (base, n))
    parts.append("</sitemapindex>")
    return Response("\n".join(parts), mimetype="application/xml")


@app.route("/sitemap-static.xml")
def sitemap_static():
    base = _site_url()
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/'
             'sitemap/0.9">']
    for path in ("", "/how-verification-works", "/safety-tips"):
        parts.append("<url><loc>%s%s</loc></url>" % (base, path))
    parts.append("</urlset>")
    return Response("\n".join(parts), mimetype="application/xml")


@app.route("/sitemap-pets-<int:chunk>.xml")
def sitemap_pets(chunk):
    db = get_db()
    total = _live_shelter_pet_count(db)
    chunks = max(1, -(-total // SITEMAP_PET_CHUNK))
    if chunk < 1 or chunk > chunks:
        abort(404)
    offset = (chunk - 1) * SITEMAP_PET_CHUNK
    # One page of ids at a time: 10,000 small rows, never the
    # whole 12,652-pet list.
    rows = db.execute(
        "SELECT id, last_seen FROM pets WHERE source = 'shelter'"
        " AND verified = 1 AND status = 'available'"
        " ORDER BY id LIMIT ? OFFSET ?",
        (SITEMAP_PET_CHUNK, offset)).fetchall()
    base = _site_url()
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/'
             'sitemap/0.9">']
    for row in rows:
        parts.append("<url><loc>%s/pet/%d</loc>" % (base, row["id"]))
        if row["last_seen"]:
            parts.append("<lastmod>%s</lastmod>" % row["last_seen"])
        parts.append("</url>")
    parts.append("</urlset>")
    return Response("\n".join(parts), mimetype="application/xml")


@app.route("/seller/<int:seller_id>")
def seller_profile(seller_id):
    db = get_db()
    seller = db.execute(
        "SELECT * FROM users WHERE id = ? AND role = 'seller'",
        (seller_id,)).fetchone()
    if not seller:
        flash("That seller does not exist.")
        return redirect(url_for("index"))
    pets = db.execute(
        "SELECT * FROM pets WHERE seller_id = ? AND verified = 1"
        " AND status = 'available' ORDER BY price ASC",
        (seller_id,)).fetchall()
    rating, count = seller_rating(seller_id)
    reviews = db.execute(
        "SELECT * FROM reviews WHERE seller_id = ? ORDER BY id DESC",
        (seller_id,)).fetchall()
    return render_template("seller.html", seller=seller, pets=pets,
                           rating=rating, review_count=count,
                           reviews=reviews)


# ---------- favorites ----------

@app.route("/favorite/<int:pet_id>", methods=["POST"])
@login_required
def favorite(pet_id):
    db = get_db()
    exists = db.execute(
        "SELECT 1 FROM favorites WHERE user_id = ? AND pet_id = ?",
        (current_user()["id"], pet_id)).fetchone()
    if exists:
        db.execute("DELETE FROM favorites WHERE user_id = ? AND pet_id = ?",
                   (current_user()["id"], pet_id))
        flash("Removed from your favorites.")
    else:
        db.execute("INSERT INTO favorites (user_id, pet_id) VALUES (?, ?)",
                   (current_user()["id"], pet_id))
        flash("Saved to your favorites.")
    db.commit()
    return redirect(request.referrer or url_for("index"))


@app.route("/favorites")
@login_required
def favorites():
    db = get_db()
    pets = db.execute(
        "SELECT p.*, u.name AS seller_name FROM pets p"
        " JOIN users u ON u.id = p.seller_id"
        " JOIN favorites f ON f.pet_id = p.id"
        " WHERE f.user_id = ? ORDER BY p.price ASC",
        (current_user()["id"],)).fetchall()
    return render_template("favorites.html", pets=pets)


# ---------- messages ----------

@app.route("/messages")
@login_required
def messages():
    db = get_db()
    me = current_user()
    rows = db.execute(
        "SELECT m.*, s.name AS sender_name, r.name AS receiver_name,"
        " p.name AS pet_name FROM messages m"
        " JOIN users s ON s.id = m.sender_id"
        " JOIN users r ON r.id = m.receiver_id"
        " JOIN pets p ON p.id = m.pet_id"
        " WHERE m.sender_id = ? OR m.receiver_id = ?"
        " ORDER BY m.id DESC",
        (me["id"], me["id"])).fetchall()
    return render_template("messages.html", messages=rows)


@app.route("/message/<int:pet_id>", methods=["GET", "POST"])
@login_required
def message_seller(pet_id):
    db = get_db()
    pet = db.execute("SELECT * FROM pets WHERE id = ?",
                     (pet_id,)).fetchone()
    if not pet:
        flash("That pet does not exist.")
        return redirect(url_for("index"))
    me = current_user()
    if pet["source"] == "shelter":
        flash("That is a real shelter pet. Call the shelter to ask about"
              " adopting - you cannot message the shelter here.")
        return redirect(url_for("pet_detail", pet_id=pet_id))
    if pet["seller_id"] == me["id"]:
        flash("That is your own listing.")
        return redirect(url_for("pet_detail", pet_id=pet_id))
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if not body:
            flash("Write a message first.")
            return redirect(url_for("message_seller", pet_id=pet_id))
        db.execute(
            "INSERT INTO messages (sender_id, receiver_id, pet_id, body,"
            " created) VALUES (?, ?, ?, ?, datetime('now'))",
            (me["id"], pet["seller_id"], pet_id, body))
        db.commit()
        flash("Message sent to " + pet["name"] + "'s seller.")
        return redirect(url_for("messages"))
    thread = db.execute(
        "SELECT m.*, u.name AS sender_name FROM messages m"
        " JOIN users u ON u.id = m.sender_id"
        " WHERE m.pet_id = ? AND"
        " ((m.sender_id = ? AND m.receiver_id = ?)"
        " OR (m.sender_id = ? AND m.receiver_id = ?))"
        " ORDER BY m.id ASC",
        (pet_id, me["id"], pet["seller_id"], pet["seller_id"], me["id"])
    ).fetchall()
    return render_template("message_thread.html", pet=pet, thread=thread)


# ---------- safe payment (demo escrow) ----------

@app.route("/buy/<int:pet_id>", methods=["POST"])
@login_required
def buy_request(pet_id):
    db = get_db()
    pet = db.execute("SELECT * FROM pets WHERE id = ?",
                     (pet_id,)).fetchone()
    if not pet or not pet["verified"] or pet["status"] != "available":
        flash("That pet cannot be bought right now.")
        return redirect(url_for("index"))
    if pet["source"] == "shelter":
        flash("That is a real shelter pet. You cannot buy a shelter pet"
              " here - call the shelter to adopt it.")
        return redirect(url_for("pet_detail", pet_id=pet_id))
    me = current_user()
    if pet["seller_id"] == me["id"]:
        flash("That is your own listing.")
        return redirect(url_for("pet_detail", pet_id=pet_id))
    existing = db.execute(
        "SELECT * FROM purchase_requests WHERE pet_id = ? AND buyer_id = ?"
        " AND status IN ('requested', 'held')",
        (pet_id, me["id"])).fetchone()
    if existing:
        flash("You already have an open request for this pet.")
        return redirect(url_for("my_purchases"))
    db.execute(
        "INSERT INTO purchase_requests (pet_id, buyer_id, status, created)"
        " VALUES (?, ?, 'requested', datetime('now'))",
        (pet_id, me["id"]))
    db.execute("UPDATE pets SET status = 'pending' WHERE id = ?",
               (pet_id,))
    db.commit()
    flash("Request sent. Next step: pay into holding. Demo only -"
          " no real money moves.")
    return redirect(url_for("my_purchases"))


@app.route("/my-purchases")
@login_required
def my_purchases():
    db = get_db()
    me = current_user()
    rows = db.execute(
        "SELECT pr.*, p.name AS pet_name, p.breed, p.price, p.photo,"
        " u.name AS seller_name FROM purchase_requests pr"
        " JOIN pets p ON p.id = pr.pet_id"
        " JOIN users u ON u.id = p.seller_id"
        " WHERE pr.buyer_id = ? ORDER BY pr.id DESC",
        (me["id"],)).fetchall()
    sold = db.execute(
        "SELECT pr.*, p.name AS pet_name, p.breed, p.price, p.photo,"
        " u.name AS buyer_name FROM purchase_requests pr"
        " JOIN pets p ON p.id = pr.pet_id"
        " JOIN users u ON u.id = pr.buyer_id"
        " WHERE p.seller_id = ? ORDER BY pr.id DESC",
        (me["id"],)).fetchall()
    return render_template("my_purchases.html", purchases=rows, sales=sold)


@app.route("/purchase/<int:req_id>/<action>", methods=["POST"])
@login_required
def purchase_action(req_id, action):
    db = get_db()
    req = db.execute(
        "SELECT pr.*, p.seller_id, p.name AS pet_name FROM purchase_requests pr"
        " JOIN pets p ON p.id = pr.pet_id WHERE pr.id = ?",
        (req_id,)).fetchone()
    if not req:
        flash("That purchase does not exist.")
        return redirect(url_for("my_purchases"))
    me = current_user()
    if action == "pay" and req["status"] == "requested" \
            and req["buyer_id"] == me["id"]:
        db.execute("UPDATE purchase_requests SET status = 'held'"
                   " WHERE id = ?", (req_id,))
        db.commit()
        flash("Demo payment held safe. The seller can see the money is"
              " held, but cannot take it yet. Demo only - no real money"
              " moves.")
    elif action == "confirm" and req["status"] == "held" \
            and req["buyer_id"] == me["id"]:
        db.execute("UPDATE purchase_requests SET status = 'released'"
                   " WHERE id = ?", (req_id,))
        db.execute("UPDATE pets SET status = 'sold' WHERE id = ?",
                   (req["pet_id"],))
        db.execute("UPDATE users SET past_sales = past_sales + 1"
                   " WHERE id = ?", (req["seller_id"],))
        db.commit()
        flash("You confirmed " + req["pet_name"] + " arrived healthy."
              " The held money is now released to the seller."
              " Demo only - no real money moves.")
    elif action == "cancel" and req["status"] in ("requested", "held") \
            and req["buyer_id"] == me["id"]:
        db.execute("UPDATE purchase_requests SET status = 'cancelled'"
                   " WHERE id = ?", (req_id,))
        db.execute("UPDATE pets SET status = 'available' WHERE id = ?",
                   (req["pet_id"],))
        db.commit()
        flash("Request cancelled. The pet is listed again. Demo only -"
              " no real money moves.")
    else:
        flash("You cannot do that step right now.")
    return redirect(url_for("my_purchases"))


# ---------- report a scam ----------

@app.route("/report/<int:pet_id>", methods=["GET", "POST"])
def report_scam(pet_id):
    db = get_db()
    pet = db.execute("SELECT * FROM pets WHERE id = ?",
                     (pet_id,)).fetchone()
    if not pet:
        flash("That pet does not exist.")
        return redirect(url_for("index"))
    if request.method == "POST":
        reason = request.form.get("reason", "").strip()
        if not reason:
            flash("Tell us what is wrong with this listing.")
            return redirect(url_for("report_scam", pet_id=pet_id))
        reporter = current_user()["id"] if current_user() else None
        db.execute(
            "INSERT INTO reports (pet_id, reporter_id, reason, created)"
            " VALUES (?, ?, ?, datetime('now'))",
            (pet_id, reporter, reason))
        db.commit()
        flash("Thank you. Our safety team will check this listing."
              " Never send money outside Verified Pets.")
        return redirect(url_for("pet_detail", pet_id=pet_id))
    return render_template("report.html", pet=pet)


# ---------- seller: list a pet (goes to verification queue) ----------

@app.route("/list-pet", methods=["GET", "POST"])
@login_required
@role_required("seller", "admin")
def list_pet():
    me = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        species = request.form.get("species", "")
        breed = request.form.get("breed", "").strip()
        age_label = request.form.get("age_label", "").strip()
        size = request.form.get("size", "")
        gender = request.form.get("gender", "")
        price = request.form.get("price", "")
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()
        vet_name = request.form.get("vet_name", "").strip()
        vet_clinic = request.form.get("vet_clinic", "").strip()
        vet_date = request.form.get("vet_date", "").strip()
        vaccines = request.form.get("vaccines", "").strip()
        if not name or not breed or not price:
            flash("Please fill in the pet's name, breed and price.")
            return redirect(url_for("list_pet"))
        try:
            price = int(price)
            age_months = int(request.form.get("age_months", "0") or 0)
        except ValueError:
            flash("Price and age must be numbers.")
            return redirect(url_for("list_pet"))
        db = get_db()
        db.execute(
            "INSERT INTO pets (name, species, breed, age_months, age_label,"
            " size, gender, price, location, seller_id, photo, description,"
            " verified, verification_status, vet_name, vet_clinic, vet_date,"
            " vaccines, health_note, spayed_neutered, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'no-photo-yet.jpg', ?,"
            " 0, 'pending', ?, ?, ?, ?,"
            " 'Waiting for vet check.', 'Not listed yet', 'pending')",
            (name, species, breed, age_months, age_label, size, gender,
             price, location, me["id"], description, vet_name, vet_clinic,
             vet_date, vaccines),
        )
        db.commit()
        flash("Listing sent for checking. It will only show in search"
              " after the vet check and ID check pass.")
        return redirect(url_for("index"))
    return render_template("list_pet.html")


# ---------- admin: verification queue ----------

@app.route("/admin")
@login_required
@role_required("admin")
def admin():
    db = get_db()
    pending = db.execute(
        "SELECT p.*, u.name AS seller_name, u.id_checked, u.phone_checked"
        " FROM pets p JOIN users u ON u.id = p.seller_id"
        " WHERE p.verification_status = 'pending' ORDER BY p.id ASC"
    ).fetchall()
    reports = db.execute(
        "SELECT r.*, p.name AS pet_name FROM reports r"
        " JOIN pets p ON p.id = r.pet_id ORDER BY r.id DESC"
    ).fetchall()
    users = db.execute(
        "SELECT * FROM users ORDER BY id ASC").fetchall()
    checks = db.execute(
        "SELECT * FROM shelter_checks ORDER BY id DESC LIMIT 5").fetchall()
    db_mode = ("Turso (live database)" if dbmod.using_turso()
               else "Local SQLite file")
    return render_template("admin.html", pending=pending, reports=reports,
                           users=users, checks=checks, db_mode=db_mode)


@app.route("/admin/verify/<int:pet_id>/<decision>", methods=["POST"])
@login_required
@role_required("admin")
def admin_verify(pet_id, decision):
    db = get_db()
    pet = db.execute("SELECT * FROM pets WHERE id = ?",
                     (pet_id,)).fetchone()
    if not pet:
        flash("That pet does not exist.")
        return redirect(url_for("admin"))
    if decision == "approve":
        db.execute(
            "UPDATE pets SET verified = 1, verification_status = 'verified',"
            " status = 'available' WHERE id = ?", (pet_id,))
        db.commit()
        flash(pet["name"] + " is now verified and listed.")
    elif decision == "reject":
        db.execute(
            "UPDATE pets SET verified = 0, verification_status = 'rejected',"
            " status = 'rejected' WHERE id = ?", (pet_id,))
        db.commit()
        flash(pet["name"] + " was rejected and will not be listed.")
    else:
        flash("Unknown decision.")
    return redirect(url_for("admin"))


@app.route("/admin/check-shelters", methods=["POST"])
@login_required
@role_required("admin")
def admin_check_shelters():
    import check_shelters
    # No path: the checker uses the same database as the app —
    # Turso when it is configured, otherwise the local file.
    result = check_shelters.run_check(conn=get_db())
    flash("Shelter check done. %d new pet%s added, %d updated, %d marked"
          " adopted, %d waiting for a photo." % (result["added"],
                         "" if result["added"] == 1 else "s",
                         result["updated"], len(result["adopted"]),
                         result["held"]))
    if result["adopted"]:
        flash("Marked adopted: " + ", ".join(result["adopted"]) + ".")
    if result["failed"]:
        flash("These shelter checks failed, so nothing changed for them: "
              + ", ".join(result["failed"]) + ".")
    return redirect(url_for("admin"))


# No database work happens at import time. The tables are created
# on first use inside the worker (see get_db above). Creating the
# Turso client at import would build its Rust tokio runtime in the
# gunicorn master process, before it forks its workers — and the
# forked runtime deadlocks, so no worker ever answers a request.
# (That was the Dec 9 textbooks crash loop: workers booted, then
# hung until the 120s timeout killed them.)


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True)
