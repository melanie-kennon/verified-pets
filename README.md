# Verified Pets

A pet marketplace where every pet and every seller is checked first,
so nobody loses money to scammers.

**Two kinds of pets live here, kept clearly apart:**

- **Real shelter pets** — real dogs and cats at 8 real shelters
  around Eden, NC: Friends of Eden in Eden, Rockingham County in
  Reidsville, Guilford County in Greensboro, Burlington Animal
  Services in Burlington, Forsyth Humane Society in Winston-Salem,
  Person County in Roxboro, Davidson County in Lexington, and the
  Animal Protection Society of Caswell County in Yanceyville. Their
  names, breeds, ages and adoption fees come straight from the
  shelters' own Adopt-a-Pet pages, and the app checks those pages
  every day to add new pets and mark adopted ones. You cannot buy a
  shelter pet here — you call the shelter to adopt.
- **Demo pets** — made-up example pets with made-up sellers, so you
  can see how the safe payment, messages and favorites work. They are
  labeled DEMO, and the money is pretend: every payment step says
  "Demo - no real money moves" and there are no card fields anywhere
  in this project.

## Why I built it

It was very hard to find real, honest dog listings online. Too many
fake posts, stolen photos, and sellers who take your money and vanish.
I wanted a place where every pet is verified before it shows up, and
where your money is held safe until the pet is home with you, healthy.

## How verification works

1. **Seller shows ID.** Every seller shows a photo ID and proves their
   phone number before they can list anything. No ID, no listing.
2. **A vet checks the pet.** A real vet looks at the pet, gives the
   vaccines it needs, and signs a health form with the date. The vet's
   name, clinic, and check date are shown right on the pet's page.
3. **Live video call with the pet.** Before you pay, you can ask for a
   live video call so you can see the pet moving around in real time.
4. **Money is held safe.** When you buy, your money goes into holding
   first. The seller can see the money is held, but they cannot take
   it yet. It only moves after you say the pet arrived healthy.
5. **Reviews after every sale.** Sellers with bad reviews lose their
   verified badge.

## What is inside

- **Find a Pet** — search only shows verified pets. Filter by species,
  breed, size, town, and max price. Real shelter pets are listed
  first, demo pets in their own section below.
- **Pet pages** — photo, price, vet record (vet name, clinic, check
  date, vaccines, health note, spayed / neutered), and the seller's
  checks, past sales, and reviews. Shelter pet pages show the
  shelter's name, address, phone, adoption fee, what the fee covers,
  and a link to the pet's own Adopt-a-Pet page instead of a buy
  button.
- **Seller profiles** — ID checked, phone checked, past sales, star
  rating, and reviews from past buyers.
- **Favorites** — save pets you like.
- **Messages** — buyers and sellers can message each other about a pet.
- **Safe payment (demo)** — request to buy, pay into holding, confirm
  the pet arrived healthy, money releases. Cancel any time before it
  releases and the pet is listed again.
- **Report a scam** — a report button on every listing, checked by the
  safety team.
- **Safety tips** — never pay by gift card, never wire money, only pay
  inside Verified Pets, ask for a video call, meet in a safe place.
- **List a Pet** — sellers send a listing for checking first. It only
  shows in search after it is approved.
- **Admin page** — the verification queue (approve or reject a listing),
  scam reports, all users, and the shelter check (see below).

## The real shelter pets

Checked live on Dec 9, 2026 on the shelters' own Adopt-a-Pet pages.
A pet is only listed here if the shelter's page lists it right now.
488 real shelter pets from 8 shelters are listed here now.

**Friends of Eden Animal Shelter** — 426 Palmer Ct, Eden, NC 27288,
(336) 912-1178. Adoption fee **$125** for dogs and cats, and that
covers the health check, vaccines, heartworm check, fecal, deworming
and spay/neuter. Pets here now: Lola, Charlotte, Dottie, Cherry,
Walter and Winston.

**Rockingham County Animal Shelter** — 250 Cherokee Camp Road,
Reidsville, NC 27320, (336) 394-0075. Adult dogs **$75**, puppies
**$110**, all cats **$15**. That covers spay/neuter, microchip,
rabies shot and deworming. 58 dogs and cats are listed here now,
including Dayzee, Almond, Saber, Justice, Charlie, Rocky and Storm.

**Guilford County Animal Services** — 980 Guilford College Rd.,
Greensboro, NC 27409, (336) 641-3400 ext.3930. Dogs and cats **$75**,
puppies and kittens **$75**, senior dogs **$25**, senior cats **$10**.
That covers age-appropriate vaccines, rabies, microchip, spay/neuter,
full body checkup and flea and tick treatment. 118 dogs and cats are
listed here now, including Destini, Ash and Fate.

**Burlington Animal Services** — 221 Stone Quarry Rd, Burlington,
NC 27217, (336) 578-0343. Dogs **$90**, cats **$50**. That covers
spay/neuter, vaccines, deworming, flea treatment and a heartworm test
for dogs 6 months or older. Fees are sometimes waived in adoption
specials — call to confirm. 175 dogs and cats are listed here now,
including TRUFFLE, SPARKLES and OBI.

**Forsyth Humane Society** — 4881 Country Club Road, Winston Salem,
NC 27104, (336) 721-1303. Adult dogs **$225**, puppies **$250**,
senior dogs **$75**; adult cats **$125**, kittens **$150**, senior
cats **$50**. That covers spay/neuter, microchip, age-appropriate
care and a free wellness visit. 26 dogs and cats are listed here
now, including Tommy Boy, Cody and Maggie Mae.

**Person County Animal Services** — 2103 Chub Lake Road, Roxboro,
NC 27574, (336) 597-1741. Adoption fee **$120** for dogs and cats.
That covers spay/neuter, age-appropriate vaccinations, heartworm
testing for dogs, deworming, flea/tick preventative and microchip.
28 dogs and cats are listed here now, including Vera, Sally and
Marie.

**Davidson County Animal Shelter** — 490 Glendale Road, Lexington,
NC 27292, (336) 357-0805. Dogs **$95**, cats **$75**. That covers
spay/neuter, age-appropriate vaccines and microchip. 31 dogs and
cats are listed here now, including Cilantro, Bravo and Link.

**Animal Protection Society of Caswell County** — 836 County Home
Road, Yanceyville, NC 27379, (336) 694-4921. Dogs **$50**, puppies
**$75**, cats **$30**, kittens **$50**. That covers rabies vaccine,
spaying or neutering, 1st round of annual shots and initial
deworming. 46 dogs and cats are listed here now, including Hendrixx,
Ginger and Addie.

Photos are the pets' own listing photos from Adopt-a-Pet. Pets with
no photo yet show a "Photo coming soon" box instead — never another
pet's photo.

## The daily shelter check

`check_shelters.py` looks at all 8 shelters' Adopt-a-Pet pages and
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

## The demo pets (all fictional)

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

## Files

- `app.py` — the whole website: listings, search, vet records,
  messages, safe payment, admin queue
- `templates/` — the pages
- `static/images/` — the pet photos
- `requirements.txt` — Flask and requests
- `check_shelters.py` — the daily shelter check (see above)
- `shelter_seed_data.py` — the real shelter pets, checked Dec 9, 2026
- `build_shelter_seed.py` — rebuilds the seed data from saved pages
- `test_app.py` — automatic tests (run with `python3 test_app.py`)
- `test_check_shelters.py` — tests for the shelter checker, using
  saved copies of the shelter pages in `tests/fixtures/` (no live
  sites are touched by the tests)

## Tests

Run the checks with:

```
python3 test_app.py
python3 test_check_shelters.py
```

They test: only verified pets show in search, real shelter pets and
demo pets stay in their own sections, shelter pet pages show the
shelter and no buy button, filters work, pet pages show the vet
record, logins work, favorites and messages save, the safe payment
steps work in order, scam reports save, the admin can approve and
reject listings, and sellers cannot open admin pages. The shelter
checker tests use saved copies of the shelter pages: they check the
parsing, the fees, the two-miss rule before a pet is marked adopted,
and that a failed page load changes nothing.

## Built by

Melanie Kennon — junior Python developer. Flask, Python and SQLite.
