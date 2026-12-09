# Verified Pets

A pet marketplace where every pet and every seller is checked first,
so nobody loses money to scammers.

**Only real shelter pets are listed here. No individual sellers,
ever** — every pet comes from a real verified shelter or rescue, so
nobody can post a fake listing and take your money. That is how the
site can say no scams at all.

- **Real shelter pets** — real dogs and cats at 90 verified shelters
  and rescues in North Carolina, Virginia, South Carolina, Tennessee
  and Georgia (see the list below). Their names, breeds, ages and
  adoption fees come straight from the shelters' own Adopt-a-Pet
  pages, and the app checks those pages every day to add new pets
  and mark adopted ones. A pet is only listed when it has its own
  real photo. You cannot buy a shelter pet here — you call the
  shelter to adopt.
- **Demo pets** — made-up example pets with made-up sellers, so you
  can see how the safe payment, messages and favorites work. They are
  labeled DEMO, and the money is pretend: every payment step says
  "Demo - no real money moves" and there are no card fields anywhere
  in this project. Demo pets only exist in the tests — they are never
  listed on the live site.

## Why I built it

It was very hard to find real, honest dog listings online. Too many
fake posts, stolen photos, and sellers who take your money and vanish.
I wanted a place where every pet is a real pet from a real shelter or
rescue, checked every day, and where you adopt through the shelter
itself.

## How verification works

1. **The shelter is verified first.** Every shelter and rescue on
   this site is a real one. We check it against the shelter's own
   listings before any of its pets show up here. No private sellers,
   ever.
2. **Every pet comes from the shelter itself.** Each pet is a real
   pet at that shelter, with its own real photo, its real adoption
   fee, and the shelter's real name, address, and phone number right
   on the page.
3. **Checked every day.** We check the shelters' own pages every
   day. New pets get added, and pets that found a home come off the
   list.
4. **You adopt through the shelter.** You do not buy a pet on this
   site, and no money moves here. When you find a pet you like, you
   call the shelter to adopt. The fee shown is the shelter's own
   adoption fee.
5. **If a pet is not verified, it does not show up.** A pet with no
   real photo does not get listed. A pet from anyone but a verified
   shelter does not get listed.

## What is inside

- **Find a Pet** — search only shows verified real shelter pets.
  Filter by species, breed, size, town, and max price.
- **Pet pages** — photo, adoption fee, what the fee covers, and the
  shelter's name, address, phone, and a link to the pet's own
  Adopt-a-Pet page instead of a buy button.
- **Favorites** — save pets you like.
- **Report a scam** — a report button on every listing, checked by the
  safety team.
- **Safety tips** — never pay by gift card, never wire money, never
  pay on this site, meet the pet at the shelter.
- **List a Pet** — the listing form still exists for testing, but the
  live site lists verified shelters and rescues only. No individual
  seller listing is ever approved for the live site.
- **Seller profiles, messages, and the safe-payment steps** still exist
  in the code for testing, but the live site lists verified shelters
  and rescues only.
- **Admin page** — the verification queue (approve or reject a listing),
  scam reports, all users, and the shelter check (see below).

## The real shelter pets

Checked live on Dec 9, 2026 on the shelters' own Adopt-a-Pet pages.
A pet is only listed here if the shelter's page lists it right now.
**12,811 real shelter pets from 90 shelters are listed here now**,
every one with its own real photo. Another 154 real pets are tracked
by the daily checker but not listed yet: they have no photo on the
shelter's page. They show up automatically if a photo appears.

**North Carolina — 23 shelters, 2,326 pets.** Biggest: Charlotte-
Mecklenburg Animal Care & Control in Charlotte (288 pets), Wake
County Animal Center in Raleigh (224), Burlington Animal Services
(175). Also Friends of Eden in Eden ($125), Rockingham County in
Reidsville (adult dogs $75, puppies $110, cats $15), Guilford County
in Greensboro ($75), Forsyth Humane Society in Winston-Salem,
Person County in Roxboro ($120), Davidson County in Lexington,
Caswell County in Yanceyville, and 13 more across the state.

**Virginia — 15 shelters, 1,684 pets.** Biggest: Lynchburg Humane
Society (506 pets), Shenandoah Valley Animal Services Center in
Lyndhurst (165), Operation Paws for Homes in Vienna (127). Also
Peninsula Regional in Newport News, Lost Dog and Cat Rescue in Falls
Church, Charlottesville-Albemarle SPCA, Isle of Wight County,
Angels of Assisi in Roanoke, Chesapeake Animal Services, Roanoke
Regional Center, Pittsylvania Pet Center, Gloucester-Mathews Humane
Society, Pulaski County, Martinsville Henry County SPCA, and Suffolk
Animal Control.

**South Carolina — 15 shelters, 2,059 pets.** Biggest: Pawmetto
Lifeline in Columbia (351 pets), Jayne H. Boswell Animal Shelter in
Florence (195), Hallie Hill Animal Sanctuary in Hollywood (177).
Also Darlington County Humane Society, Saint Frances Animal Center
in Georgetown, Marlboro County Humane Society, Marion County Animal
Shelter, Colleton County, York County Humane Society, Spartanburg
Humane Society, Foster Paws Rescue, Greenwood Humane Society,
Florence County Animal Shelter, Animal Protection League in Hopkins,
and Charleston Animal Society.

**Tennessee — 15 shelters, 1,839 pets.** Biggest: Memphis Animal
Services (508 pets), Humane Educational Society of Chattanooga
(250), McKamey Animal Center in Chattanooga (201). Also
Elizabethton-Carter County, Cookeville-Putnam County, McMinn
Regional in Athens, Young-Williams Animal Center in Knoxville
(including its foster homes), Metro Nashville Animal Care and
Control, Oak Ridge Animal Shelter, Blount County in Maryville,
Greeneville-Greene County Humane Society, Cumberland County in
Crossville, Williamson County in Franklin, and Jackson Animal Care
Center.

**Georgia — 22 shelters, 4,903 pets.** Biggest: DeKalb County Animal
Services in Chamblee (979 pets), Fulton County Animal Services in
Atlanta (844), Furkids Animal Rescue in Cumming (719). Also LifeLine
Animal Project in Atlanta, PAWS Humane in Columbus, Coweta County
in Newnan, Atlanta Humane Society, Madison Oglethorpe Animal
Shelter, Coco's Cupboard in Peachtree City, Fayette County, Toccoa-
Stephens County, Friends of Shelter Animals for Cobb, PAWS Atlanta
in Decatur, Floyd County in Rome, Cobb County, Chatham County in
Savannah, Kitty City Cat Rescue in Macon, Hall County in Gainesville,
Macon-Bibb Animal Services, Cat Rangers in Buford, Street Paws in
Locust Grove, and the Humane Society of Greater Savannah.

Every shelter's address, phone, adoption fees and what the fee
covers are in `check_shelters.py` — nothing was invented. Photos are
the pets' own listing photos from Adopt-a-Pet. A pet with no photo
is never listed with a placeholder or another pet's photo: it is
tracked by the daily checker and listed only when its own real
photo shows up.

## The daily shelter check

`check_shelters.py` looks at all 90 shelters' Adopt-a-Pet pages and
updates the app:

- a pet that just showed up gets added as a real shelter listing
- a pet that is gone from the listing gets marked Adopted, but only
  after it is missing from two checks in a row, so one bad page load
  never wipes out real pets
- if a shelter page cannot be reached, or the page looks wrong,
  nothing changes for that shelter and the problem is written to
  `shelter_check.log` instead

Run it by hand any time:

```
python3 check_shelters.py
```

Or press the **"Check shelters now"** button on the admin page in
the app.

The checker writes its updates into the local database
(`verifiedpets.db`). The live site seeds from
`shelter_seed_data.jsonl` on a fresh start, so after a check,
refresh the seed or a redeploy loses the updates:

```
python3 export_seed_from_db.py
```

That rewrites the seed from the database — only pets that are
really listed (real shelter pets, available, with their own
real photo). It refuses to write if a listed pet's photo file
is missing. Commit the refreshed seed file and any new photos
in `static/images/` with the change.

To run it every day on a Mac, open the Terminal and type
`crontab -e`, then add this line (it runs at 8 in the morning):

```
0 8 * * * cd /Users/melaniekennon/verified-pets && python3 check_shelters.py >> shelter_check.log 2>&1
```

Change `/Users/melaniekennon/verified-pets` to the folder where you
keep the app, and change `python3` to the full path from running
`which python3` in the Terminal if the daily run does not work.
The admin page also shows the last few checks and what they found.

## Demo logins

| Who | Email | Password |
|---|---|---|
| Buyer | buyer@verifiedpets.com | buyer123 |
| Seller (Sarah) | seller@verifiedpets.com | seller123 |
| Admin | admin@verifiedpets.com | admin123 |

## The demo pets (all fictional, tests only)

These pets only exist when the tests run. They are never listed on
the live site.

| Pet | Breed | Age | Price |
|---|---|---|---|
| Buddy | Golden Retriever | 4 months | $950 |
| Waffles | Corgi | 8 months | $1,200 |
| Storm | Husky | 1 year | $850 |
| Biscuit | Beagle | 6 months | $650 |
| Muffin | Tabby kitten | 3 months | $180 |
| Luna | Siamese cat | 5 months | $350 |

Total value of all 6 pets: **$4,180**. One more pet (Rocky the French
Bulldog, $1,800) is waiting in the verification queue — the admin can
approve or reject him.

## How to run it in PyCharm (on a Mac)

1. Open the `verified-pets` folder in PyCharm.
2. In the Terminal at the bottom, install the libraries:
   ```
   python3 -m pip install -r requirements.txt
   ```
   (Use the Terminal, not the green Run button, if PyCharm says
   "No interpreter".)
3. Run it:
   ```
   python3 app.py
   ```
4. Open your browser and go to: **http://127.0.0.1:5000**
5. Log in with one of the demo logins above, or sign up for your own
   account.
6. To stop it, press **Ctrl+C** in the Terminal.

The database file `verifiedpets.db` is created automatically on the
first run. To start over, stop the app, delete `verifiedpets.db`,
and run it again.

## The database (Turso)

The live app keeps its pets, users and check history in a Turso
database, so nothing resets when the site restarts or redeploys.
Turso is SQLite-compatible, so all the SQL stayed the same — only
the connection changed (see `db.py`).

- Database: `verified-pets`, AWS US East (Virginia), free
  plan, $0 a month.
- Database URL:
  `libsql://verified-pets-melanie-kennon.aws-us-east-1.turso.io`
- The app talks to Turso with the official `libsql` Python client
  (`pip install libsql`). When the two variables below are set,
  the app uses Turso; when they are missing it falls back to the
  local SQLite file, so local development works with nothing set.

Set these two in the Render dashboard (Environment):

- `TURSO_DATABASE_URL` — the URL above.
- `TURSO_AUTH_TOKEN` — a database token, Read & Write, never
  expiring. The token is secret: it is never in this repo, never
  in `render.yaml` (that file only says `sync: false` for it, so
  Render never overwrites the dashboard value), and never in chat.

To create the tables and seed the real shelter pets in Turso from
your own computer, with the two variables set in your shell:

```bash
python3 migrate_to_turso.py
```

The admin page says which database the live app is using
("Turso (live database)" or "Local SQLite file"), so you can see
at a glance that the switch worked.

One thing the code is careful about: the database connection is
only ever made inside a worker, on first use (see `get_db` in
`app.py`), never at import time. The Turso client starts a Rust
runtime when it is created, and a runtime made before gunicorn
forks its workers deadlocks in the child — that took the sister
site down for half an hour once, so the same mistake is not
repeated here.

## Files

- `app.py` — the whole website: listings, search, vet records,
  messages, safe payment, admin queue
- `db.py` — the database connection: Turso when the two Turso
  variables are set, otherwise the local SQLite file
- `migrate_to_turso.py` — create the tables and seed the real
  shelter pets in Turso (run once, with the variables set)
- `templates/` — the pages
- `static/images/` — the pet photos
- `requirements.txt` — Flask and requests
- `check_shelters.py` — the daily shelter check (see above)
- `export_seed_from_db.py` — refresh the seed files from the
  database after a check, so a redeploy keeps the updates
- `shelter_seed_data.jsonl` + `shelter_seed_users.json` — the real shelter pets, checked Dec 9, 2026
- `build_shelter_seed.py` — rebuilds the seed data from saved pages
- `test_app.py` — automatic tests (run with `python3 test_app.py`)
- `test_turso_path.py` — end-to-end test of the Turso path, using a
  throwaway local file (run with `python3 test_turso_path.py`)
- `test_check_shelters.py` — tests for the shelter checker, using
  saved copies of the shelter pages in `tests/fixtures/` (no live
  sites are touched by the tests)

## Tests

Run the checks with:

```
python3 test_app.py
python3 test_check_shelters.py
```

They test: only verified pets show in search, real shelter pets
show with no demo pets on the live list, shelter pet pages show the
shelter and no buy button, filters work, pet pages show the vet
record, logins work, favorites and messages save, the safe payment
steps work in order, scam reports save, the admin can approve and
reject listings, and sellers cannot open admin pages. The shelter
checker tests use saved copies of the shelter pages: they check the
parsing, the fees, the two-miss rule before a pet is marked adopted,
and that a failed page load changes nothing.

## Built by

Melanie Kennon — junior Python developer. Flask, Python and SQLite.
