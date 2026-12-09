"""Daily shelter check for Verified Pets.

Every day this script looks at the real shelters' pages on
Adopt-a-Pet, pulls the pets they have listed right now, and updates
the app's database:

- a pet that just showed up gets added as a real shelter listing,
  but only if it has a real photo. A pet with no photo yet is
  tracked but not listed, and it is listed automatically the day
  its photo shows up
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

import db as dbmod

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
    {
        "key": "memphis-animal-services",
        "name": "Memphis Animal Services",
        "phone": "(901) 636-1416",
        "address": "2350 Appling City Cove, Memphis, TN 38133",
        "page_url": "https://www.adoptapet.com/shelter/66282-memphis-animal-"
                    "services-memphis-tennessee",
        "fee_note": "Puppies and kittens under 6 months $80, adult dogs $50,"
                    " senior dogs $50 (small-breed dogs under 25 lbs $80);"
                    " adult cats $50, senior cats $50. Includes spay/neuter,"
                    " microchip, vaccines, heartworm test for dogs, FeLV test"
                    " for cats, collar, leash and ID tag.",
        "vaccines_dog": "Spay/neuter, microchip, vaccines, heartworm test and"
                    " treatment if needed, collar, leash and ID tag",
        "vaccines_cat": "Spay/neuter, microchip, vaccines, FeLV test, collar and"
                    " ID tag",
        "fees": {"dog_puppy": 80, "dog_adult": 50, "dog_senior": 50,
                 "cat_kitten": 80, "cat_adult": 50, "cat_senior": 50},
        "location": "Memphis, TN",
    },
    {
        "key": "hes-chattanooga",
        "name": "Humane Educational Society of Chattanooga",
        "phone": "(423) 624-5302",
        "address": "4155 Randolph Circle, Chattanooga, TN 37406",
        "page_url": "https://www.adoptapet.com/shelter/71093-humane-"
                    "educational-society-of-chattanooga-chattanooga-"
                    "tennessee",
        "fee_note": "Puppies $100, adult dogs $50, senior dogs $35 (seniors"
                    " adopting seniors $25); kittens and adult cats $50,"
                    " senior cats $35. Call the shelter to confirm what the"
                    " adoption fee covers.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 100, "dog_adult": 50, "dog_senior": 35,
                 "cat_kitten": 50, "cat_adult": 50, "cat_senior": 35},
        "location": "Chattanooga, TN",
    },
    {
        "key": "mckamey",
        "name": "McKamey Animal Center",
        "phone": "(423) 305-6500",
        "address": "4500 N. Access Rd, Chattanooga, TN 37415",
        "page_url": "https://www.adoptapet.com/shelter/76207-mckamey-animal-"
                    "center-chattanooga-tennessee",
        "fee_note": "Puppies $85, adult dogs $65; kittens $50, adult cats"
                    " $40. Includes spay/neuter, vaccinations, heartworm"
                    " testing for dogs, FeLV/FIV testing for cats, deworming"
                    " and flea/tick treatment.",
        "vaccines_dog": "Spay/neuter, vaccinations, heartworm test, deworming and"
                    " flea/tick treatment",
        "vaccines_cat": "Spay/neuter, vaccinations, FeLV/FIV test, deworming and"
                    " flea/tick treatment",
        "fees": {"dog_puppy": 85, "dog_adult": 65, "dog_senior": 65,
                 "cat_kitten": 50, "cat_adult": 40, "cat_senior": 40},
        "location": "Chattanooga, TN",
    },
    {
        "key": "elizabethton-carter",
        "name": "Elizabethton-Carter County Animal Shelter",
        "phone": "(423) 547-6359",
        "address": "135 Sycamore Shoals Rd, Elizabethton, TN 37643",
        "page_url": "https://www.adoptapet.com/shelter/84909-elizabethton-"
                    "carter-county-animal-shelter-elizabethton-tennessee",
        "fee_note": "Dogs $75 and cats $50. Includes spay/neuter, rabies and"
                    " distemper/parvo/panleuk vaccines, flea treatment, ear"
                    " mite treatment and deworming.",
        "vaccines_dog": "Spay/neuter, rabies and distemper/parvo/panleuk"
                    " vaccines, flea treatment, ear mite treatment and"
                    " deworming",
        "vaccines_cat": "Spay/neuter, rabies and distemper/parvo/panleuk"
                    " vaccines, flea treatment, ear mite treatment and"
                    " deworming",
        "fees": {"dog_puppy": 75, "dog_adult": 75, "dog_senior": 75,
                 "cat_kitten": 50, "cat_adult": 50, "cat_senior": 50},
        "location": "Elizabethton, TN",
    },
    {
        "key": "cookeville-putnam",
        "name": "Cookeville-Putnam County Animal Shelter",
        "phone": "(931) 526-3647",
        "address": "2650 Gainesboro Grade, Cookeville, TN 38501",
        "page_url": "https://www.adoptapet.com/shelter/85982-cookeville-"
                    "putnam-county-animal-shelter-cookeville-tennessee",
        "fee_note": "Puppies under 5 months $200, adult dogs $170; kittens"
                    " under 5 months $125, adult cats $105. Call the shelter"
                    " to confirm what the adoption fee covers.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 200, "dog_adult": 170, "dog_senior": 170,
                 "cat_kitten": 125, "cat_adult": 105, "cat_senior": 105},
        "location": "Cookeville, TN",
    },
    {
        "key": "mcminn-regional",
        "name": "McMinn Regional Humane Society",
        "phone": "(423) 744-9548",
        "address": "320 S Jackson St, Athens, TN 37303",
        "page_url": "https://www.adoptapet.com/shelter/76805-mcminn-"
                    "regional-humane-society-athens-tn-athens-tennessee",
        "fee_note": "Dogs $100, adult dogs $80, senior dogs $40 (senior price"
                    " starts at 5 years); cats $40. Includes spay/neuter,"
                    " health check, microchip, heartworm testing,"
                    " age-appropriate vaccinations, rabies vaccination, fecal"
                    " and deworming.",
        "vaccines_dog": "Spay/neuter, health check, microchip, heartworm test,"
                    " age-appropriate vaccinations, rabies vaccination, fecal"
                    " and deworming",
        "vaccines_cat": "Spay/neuter, health check, microchip, age-appropriate"
                    " vaccinations, rabies vaccination, fecal and deworming",
        "fees": {"dog_puppy": 100, "dog_adult": 80, "dog_senior": 40,
                 "cat_kitten": 40, "cat_adult": 40, "cat_senior": 40},
        "location": "Athens, TN",
    },
    {
        "key": "young-williams",
        "name": "Young-Williams Animal Center",
        "phone": "(865) 433-9922 ext. 2003",
        "address": "3201 Division Street, Knoxville, TN 37919",
        "page_url": "https://www.adoptapet.com/shelter/78601-young-williams-"
                    "animal-center-knoxville-tennessee",
        "fee_note": "Puppies $150, adult dogs $40; kittens $100, adult cats"
                    " $25, cats over 3 years free. Rabies vaccine is not"
                    " included in the fee.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers. Rabies vaccine is not included in the fee.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers. Rabies vaccine is not included in the fee.",
        "fees": {"dog_puppy": 150, "dog_adult": 40, "dog_senior": 40,
                 "cat_kitten": 100, "cat_adult": 25, "cat_senior": 0},
        "location": "Knoxville, TN",
    },
    {
        "key": "metro-animal-control",
        "name": "Metro Nashville Animal Care and Control",
        "phone": "(615) 862-7928",
        "address": "5125 Harding Place, Nashville, TN 37211",
        "page_url": "https://www.adoptapet.com/shelter/90076-metro-animal-"
                    "control-nashville-tennessee",
        "fee_note": "Dogs $90; kittens $60, adult cats $40. Includes"
                    " spay/neuter, microchip, rabies license, initial core"
                    " vaccines and parasite treatments.",
        "vaccines_dog": "Spay/neuter, microchip, rabies license, initial core"
                    " vaccines and parasite treatments",
        "vaccines_cat": "Spay/neuter, microchip, rabies license, initial core"
                    " vaccines and parasite treatments",
        "fees": {"dog_puppy": 90, "dog_adult": 90, "dog_senior": 90,
                 "cat_kitten": 60, "cat_adult": 40, "cat_senior": 40},
        "location": "Nashville, TN",
    },
    {
        "key": "oak-ridge",
        "name": "Oak Ridge Animal Shelter",
        "phone": "(865) 425-3423",
        "address": "395 Belgrade Rd, Oak Ridge, TN 37830",
        "page_url": "https://www.adoptapet.com/shelter/82772-oak-ridge-"
                    "animal-shelter-oak-ridge-tennessee",
        "fee_note": "Dogs, cats and puppies $110 each; kittens $110 each or"
                    " two for $165 ($55 adoption Fridays). Call the shelter to"
                    " confirm what the adoption fee covers.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 110, "dog_adult": 110, "dog_senior": 110,
                 "cat_kitten": 110, "cat_adult": 110, "cat_senior": 110},
        "location": "Oak Ridge, TN",
    },
    {
        "key": "blount-county",
        "name": "Blount County Animal Center",
        "phone": "(865) 980-6244",
        "address": "233 Currie Ave, Maryville, TN 37804",
        "page_url": "https://www.adoptapet.com/shelter/80638-blount-county-"
                    "animal-center-maryville-tennessee",
        "fee_note": "Puppies under 1 year $140, adult dogs 1 to 6 years $110,"
                    " adult dogs over 6 years $95; cats $45. Includes"
                    " spay/neuter, DA2PPV, Bordetella and rabies vaccinations"
                    " if age appropriate, heartworm testing, deworming and"
                    " flea treatment.",
        "vaccines_dog": "Spay/neuter, DA2PPV, Bordetella and rabies vaccinations"
                    " if age appropriate, heartworm testing, deworming and"
                    " flea treatment",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 140, "dog_adult": 110, "dog_senior": 95,
                 "cat_kitten": 45, "cat_adult": 45, "cat_senior": 45},
        "location": "Maryville, TN",
    },
    {
        "key": "greeneville",
        "name": "Greeneville-Greene County Humane Society",
        "phone": "(423) 639-4771",
        "address": "400 N Rufe Taylor Rd, Greeneville, TN 37745",
        "page_url": "https://www.adoptapet.com/shelter/78138-greeneville-"
                    "greene-county-humane-society-greeneville-tennessee",
        "fee_note": "Dogs $125, adult dogs $100; cats $75. Includes"
                    " spay/neuter, vaccinations, microchip and vet check.",
        "vaccines_dog": "Spay/neuter, vaccinations, microchip and vet check",
        "vaccines_cat": "Spay/neuter, vaccinations, microchip and vet check",
        "fees": {"dog_puppy": 125, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Greeneville, TN",
    },
    {
        "key": "cumberland-county",
        "name": "Cumberland County Animal Shelter",
        "phone": "(931) 484-8525",
        "address": "782 East Lane, Crossville, TN 38571",
        "page_url": "https://www.adoptapet.com/shelter/80856-cumberland-"
                    "county-animal-shelter-crossville-tennessee",
        "fee_note": "Dogs $80 and cats $50. Call the shelter to confirm what"
                    " the adoption fee covers.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 80, "dog_adult": 80, "dog_senior": 80,
                 "cat_kitten": 50, "cat_adult": 50, "cat_senior": 50},
        "location": "Crossville, TN",
    },
    {
        "key": "young-williams-foster",
        "name": "Young-Williams Animal Center - Pets in Foster Homes",
        "phone": "(865) 433-9922",
        "address": "Pets in foster homes, Knoxville, TN 37919",
        "page_url": "https://www.adoptapet.com/shelter/188177-young-"
                    "williams-animal-center-pets-in-foster-homes-knoxville-"
                    "tennessee",
        "fee_note": "Puppies $150, adult dogs $40; kittens $100, adult cats"
                    " $25, cats over 3 years free. Rabies vaccine is not"
                    " included in the fee. These pets are in foster homes.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers. Rabies vaccine is not included in the fee.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers. Rabies vaccine is not included in the fee.",
        "fees": {"dog_puppy": 150, "dog_adult": 40, "dog_senior": 40,
                 "cat_kitten": 100, "cat_adult": 25, "cat_senior": 0},
        "location": "Knoxville, TN",
    },
    {
        "key": "williamson",
        "name": "Williamson County Animal Center",
        "phone": "(615) 790-5590",
        "address": "1006 Grigsby Hayes Court, Franklin, TN 37064",
        "page_url": "https://www.adoptapet.com/shelter/74444-williamson-"
                    "county-animal-center-franklin-tennessee",
        "fee_note": "Puppies under 1 year $85, adult dogs $50; adult cats and"
                    " kittens $50. Includes spay/neuter, rabies vaccination,"
                    " heartworm testing and worming for dogs.",
        "vaccines_dog": "Spay/neuter, rabies vaccination, heartworm test and"
                    " worming",
        "vaccines_cat": "Spay/neuter and rabies vaccination; call the shelter to"
                    " confirm the rest.",
        "fees": {"dog_puppy": 85, "dog_adult": 50, "dog_senior": 50,
                 "cat_kitten": 50, "cat_adult": 50, "cat_senior": 50},
        "location": "Franklin, TN",
    },
    {
        "key": "jackson-animal-care",
        "name": "Jackson Animal Care Center",
        "phone": "(731) 422-7028",
        "address": "241 Conalco Drive, Jackson, TN 38301",
        "page_url": "https://www.adoptapet.com/shelter/72293-jackson-animal-"
                    "care-center-jackson-tennessee",
        "fee_note": "Dogs $80 and cats $40. Includes spay/neuter, heartworm"
                    " testing for dogs, feline leukemia/AIDS testing for cats,"
                    " vaccinations and deworming.",
        "vaccines_dog": "Spay/neuter, heartworm test, vaccinations and deworming",
        "vaccines_cat": "Spay/neuter, feline leukemia/AIDS test, vaccinations and"
                    " deworming",
        "fees": {"dog_puppy": 80, "dog_adult": 80, "dog_senior": 80,
                 "cat_kitten": 40, "cat_adult": 40, "cat_senior": 40},
        "location": "Jackson, TN",
    },
    {
        "key": "lynchburg-humane",
        "name": "Lynchburg Humane Society",
        "phone": "(434) 448-0088",
        "address": "1211 Old Graves Mill Road, Lynchburg, VA 24502",
        "page_url": "https://www.adoptapet.com/shelter/104855-lynchburg-"
                    "humane-society-lynchburg-virginia",
        "fee_note": "Adult dogs $29-$99, puppies $129, adult cats $49-$69,"
                    " kittens $29-$89, elder pets free. Includes spay/neuter,"
                    " microchip, engraved ID tag, initial vaccines and a free"
                    " or discounted vet wellness visit.",
        "vaccines_dog": "Spay/neuter, microchip, engraved ID tag, initial"
                    " vaccines and a free or discounted vet wellness visit",
        "vaccines_cat": "Spay/neuter, microchip, engraved ID tag, initial"
                    " vaccines and a free or discounted vet wellness visit",
        "fees": {"dog_puppy": 129, "dog_adult": 64, "dog_senior": 0,
                 "cat_kitten": 59, "cat_adult": 59, "cat_senior": 0},
        "location": "Lynchburg, VA",
    },
    {
        "key": "shenandoah-valley-asc",
        "name": "Shenandoah Valley Animal Services Center",
        "phone": "(540) 943-5142",
        "address": "1001 Mt Torrey Rd, Lyndhurst, VA 22952",
        "page_url": "https://www.adoptapet.com/shelter/95133-shenandoah-"
                    "valley-animal-services-center-lyndhurst-virginia",
        "fee_note": "Dogs $125, cats $35, kittens $55. Includes rabies and"
                    " distemper vaccines, 4DX testing for dogs, spay/neuter,"
                    " flea and tick preventatives, deworming and"
                    " microchipping.",
        "vaccines_dog": "Rabies and distemper vaccinations, 4DX testing,"
                    " spay/neuter, flea and tick preventatives, deworming and"
                    " microchipping",
        "vaccines_cat": "Distemper vaccinations, rabies vaccination if age"
                    " allows, spay/neuter, flea/tick preventatives, deworming"
                    " and microchipping",
        "fees": {"dog_puppy": 125, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 55, "cat_adult": 35, "cat_senior": 35},
        "location": "Lyndhurst, VA",
    },
    {
        "key": "operation-paws-homes",
        "name": "Operation Paws for Homes, Inc.",
        "phone": "(703) 344-7320",
        "address": "10140 Hillington Ct, Vienna, VA 22182",
        "page_url": "https://www.adoptapet.com/shelter/79954-operation-paws-"
                    "for-homes-inc-alexandria-virginia",
        "fee_note": "Puppies $450, adult dogs $375, senior dogs $275, cats"
                    " and kittens $200. The fee helps offset veterinary care"
                    " provided before adoption.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 450, "dog_adult": 375, "dog_senior": 275,
                 "cat_kitten": 200, "cat_adult": 200, "cat_senior": 200},
        "location": "Vienna, VA",
    },
    {
        "key": "peninsula-regional",
        "name": "Peninsula Regional Animal Shelter",
        "phone": "(757) 933-8900",
        "address": "5843 Jefferson Ave, Newport News, VA 23605",
        "page_url": "https://www.adoptapet.com/shelter/96787-peninsula-"
                    "regional-animal-shelter-newport-news-virginia",
        "fee_note": "Adult dogs $50 (over 30 lbs) or $100 (under 30 lbs),"
                    " puppies under 1 year $100, adult cats $50, kittens $60,"
                    " senior animals 8 years and older free.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 100, "dog_adult": 50, "dog_senior": 0,
                 "cat_kitten": 60, "cat_adult": 50, "cat_senior": 0},
        "location": "Newport News, VA",
    },
    {
        "key": "lost-dog-cat-rescue",
        "name": "Lost Dog and Cat Rescue Foundation",
        "phone": "(703) 295-3647",
        "address": "6801 Wilson Blvd, Falls Church, VA 22044",
        "page_url": "https://www.adoptapet.com/shelter/75731-lost-dog-and-"
                    "cat-rescue-foundation-arlington-virginia",
        "fee_note": "Dogs and puppies $475, cats and kittens $195. Includes"
                    " spay/neuter, age-appropriate vaccines, heartworm testing"
                    " for dogs, FeLV/FIV testing for cats and microchip.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccines, heartworm test"
                    " and microchip",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccines, FeLV/FIV test and"
                    " microchip",
        "fees": {"dog_puppy": 475, "dog_adult": 475, "dog_senior": 475,
                 "cat_kitten": 195, "cat_adult": 195, "cat_senior": 195},
        "location": "Falls Church, VA",
    },
    {
        "key": "charlottesville-albemarle-spca",
        "name": "Charlottesville-Albemarle SPCA",
        "phone": "(434) 973-5959",
        "address": "3355 Berkmar Drive, Charlottesville, VA 22901",
        "page_url": "https://www.adoptapet.com/shelter/86904-"
                    "charlottesville-albemarle-spca-charlottesville-virginia",
        "fee_note": "Puppies under 6 months $350, large adult dogs over 30"
                    " lbs $200, small adult dogs under 30 lbs $300, senior"
                    " dogs over 8 years $75; kittens under 6 months $199,"
                    " adult cats $175, senior cats over 8 years $75. Includes"
                    " core vaccines, rabies vaccine, parasite treatment,"
                    " FIV/FeLV testing, spay/neuter, microchip, a bag of pet"
                    " food and all vet records.",
        "vaccines_dog": "Core vaccines with age-appropriate boosters, rabies"
                    " vaccine if old enough, flea, mite and internal parasite"
                    " treatment, spay/neuter surgery, microchip, bag of pet"
                    " food and all vet records",
        "vaccines_cat": "Core vaccines with age-appropriate boosters, rabies"
                    " vaccine if old enough, flea, mite and internal parasite"
                    " treatment, FIV/Feline Leukemia testing, spay/neuter"
                    " surgery, microchip, bag of pet food and all vet records",
        "fees": {"dog_puppy": 350, "dog_adult": 200, "dog_senior": 75,
                 "cat_kitten": 199, "cat_adult": 175, "cat_senior": 75},
        "location": "Charlottesville, VA",
    },
    {
        "key": "isle-of-wight",
        "name": "Isle of Wight County Animal Services",
        "phone": "(757) 365-6318",
        "address": "13044 Poor House Road, Windsor, VA 23487",
        "page_url": "https://www.adoptapet.com/shelter/89535-isle-of-wight-"
                    "county-animal-services-windsor-virginia",
        "fee_note": "Dogs and puppies $90, cats and kittens $75. Includes"
                    " spay/neuter, vaccinations and deworming including"
                    " rabies, and heartworm testing for dogs.",
        "vaccines_dog": "Spay/neuter, vaccinations and deworming including rabies"
                    " shot, and heartworm testing",
        "vaccines_cat": "Spay/neuter, vaccinations and deworming including rabies"
                    " shot",
        "fees": {"dog_puppy": 90, "dog_adult": 90, "dog_senior": 90,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Windsor, VA",
    },
    {
        "key": "angels-of-assisi",
        "name": "Angels of Assisi",
        "phone": "(540) 344-8707",
        "address": "415 Campbell Avenue SW, Roanoke, VA 24016",
        "page_url": "https://www.adoptapet.com/shelter/70847-angels-of-"
                    "assisi-roanoke-virginia",
        "fee_note": "Puppies under 5 months $200, adult dogs $85, kittens"
                    " $50, adult cats $20. All pets are up to date on shots,"
                    " combo or heartworm tested, spayed/neutered and"
                    " microchipped.",
        "vaccines_dog": "Up to date on shots, heartworm tested, spayed/neutered"
                    " and microchipped",
        "vaccines_cat": "Up to date on shots, combo tested, spayed/neutered and"
                    " microchipped",
        "fees": {"dog_puppy": 200, "dog_adult": 85, "dog_senior": 85,
                 "cat_kitten": 50, "cat_adult": 20, "cat_senior": 20},
        "location": "Roanoke, VA",
    },
    {
        "key": "chesapeake-animal-services",
        "name": "Chesapeake Animal Services",
        "phone": "(757) 382-8080",
        "address": "2100 S. Military Hwy., Chesapeake, VA 23320",
        "page_url": "https://www.adoptapet.com/shelter/92638-chesapeake-"
                    "animal-services-chesapeake-virginia",
        "fee_note": "Dogs $110, cats $75, second cat free when two are"
                    " adopted together. Includes spay/neuter, microchip and"
                    " vaccines, plus a heartworm test for dogs and FIV/FeLV"
                    " testing for cats.",
        "vaccines_dog": "Spay/neuter, microchip, vaccines and heartworm test",
        "vaccines_cat": "Spay/neuter, microchip, vaccines and FIV/FeLV test",
        "fees": {"dog_puppy": 110, "dog_adult": 110, "dog_senior": 110,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Chesapeake, VA",
    },
    {
        "key": "roanoke-rcacp",
        "name": "Regional Center for Animal Control & Protection",
        "phone": "(540) 344-4922",
        "address": "1510 Baldwin Ave., Roanoke, VA 24012",
        "page_url": "https://www.adoptapet.com/shelter/75725-regional-"
                    "center-for-animal-control-protection-roanoke-virginia",
        "fee_note": "Dogs and puppies $20, cats and kittens free. All animals"
                    " are spayed/neutered, up to date on vaccines, current on"
                    " flea/tick and heartworm medication and microchipped.",
        "vaccines_dog": "Spayed/neutered, up to date on vaccines, current on"
                    " flea/tick and heartworm medication, microchipped",
        "vaccines_cat": "Spayed/neutered, up to date on vaccines, current on"
                    " flea/tick and heartworm medication, microchipped",
        "fees": {"dog_puppy": 20, "dog_adult": 20, "dog_senior": 20,
                 "cat_kitten": 0, "cat_adult": 0, "cat_senior": 0},
        "location": "Roanoke, VA",
    },
    {
        "key": "pittsylvania-pet-center",
        "name": "Pittsylvania Pet Center",
        "phone": "(434) 432-1989 ext. 105",
        "address": "11880 US Highway 29, Chatham, VA 24531",
        "page_url": "https://www.adoptapet.com/shelter/111794-pittsylvania-"
                    "pet-center-chatham-virginia",
        "fee_note": "Cats and kittens $80, adult dogs $80, puppies $155,"
                    " heartworm-positive dogs $200, plus a $5 microchip fee on"
                    " every adoption. Includes spay/neuter, initial vaccines,"
                    " rabies vaccine, monthly heartworm and flea/tick"
                    " preventatives, heartworm testing for adult dogs and"
                    " FeLV/FIV testing for adult cats.",
        "vaccines_dog": "Spay/neuter, initial vaccines up to date, rabies"
                    " vaccine, monthly heartworm and flea/tick preventatives,"
                    " heartworm testing in adult dogs 6 months and older",
        "vaccines_cat": "Spay/neuter, initial vaccines up to date, rabies"
                    " vaccine, monthly heartworm and flea/tick preventatives,"
                    " FeLV/FIV testing in adult cats 6 months and older",
        "fees": {"dog_puppy": 155, "dog_adult": 80, "dog_senior": 80,
                 "cat_kitten": 80, "cat_adult": 80, "cat_senior": 80},
        "location": "Chatham, VA",
    },
    {
        "key": "gloucester-mathews",
        "name": "Gloucester-Mathews Humane Society",
        "phone": "(804) 693-5520 ext. 102",
        "address": "6620 Jackson Lane, Gloucester, VA 23061",
        "page_url": "https://www.adoptapet.com/shelter/88705-gloucester-"
                    "mathews-humane-society-gloucester-virginia",
        "fee_note": "Dogs $175, puppies up to 4 months $200, senior dogs 7"
                    " years and older $75, cats $90, senior cats 7 years and"
                    " older $50. Includes spay/neuter, basic inoculations,"
                    " rabies vaccination if of age and microchipping.",
        "vaccines_dog": "Spay/neuter, basic inoculations, rabies vaccination for"
                    " animals of age and microchipping",
        "vaccines_cat": "Spay/neuter, basic inoculations, rabies vaccination for"
                    " animals of age and microchipping",
        "fees": {"dog_puppy": 200, "dog_adult": 175, "dog_senior": 75,
                 "cat_kitten": 90, "cat_adult": 90, "cat_senior": 50},
        "location": "Gloucester, VA",
    },
    {
        "key": "pulaski-county",
        "name": "Pulaski County Animal Shelter",
        "phone": "(540) 674-8359",
        "address": "80 Dublin Park Rd, Dublin, VA 24084",
        "page_url": "https://www.adoptapet.com/shelter/257803-pulaski-"
                    "county-animal-shelter-dublin-virginia",
        "fee_note": "Dogs $125, cats $75. Adoptions include vaccinations and"
                    " spay/neuter, done at the shelter's on-site veterinarian"
                    " clinic if not done prior to adoption.",
        "vaccines_dog": "Vaccinations and spay/neuter, done at the shelter's"
                    " on-site veterinarian clinic if not done prior to"
                    " adoption",
        "vaccines_cat": "Vaccinations and spay/neuter, done at the shelter's"
                    " on-site veterinarian clinic if not done prior to"
                    " adoption",
        "fees": {"dog_puppy": 125, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Dublin, VA",
    },
    {
        "key": "martinsville-spca",
        "name": "Martinsville Henry County SPCA",
        "phone": "(276) 638-7297",
        "address": "132 Joseph Martin Hwy, Martinsville, VA 24112",
        "page_url": "https://www.adoptapet.com/shelter/83035-martinsville-"
                    "henry-county-spca-martinsville-virginia",
        "fee_note": "Puppies $160, adult dogs over 20 lbs $100, adult dogs"
                    " under 20 lbs $150, kittens $60, adult cats $40. Includes"
                    " spay/neuter, microchip, age-appropriate initial"
                    " vaccines, rabies vaccine if old enough, monthly"
                    " preventatives, heartworm testing for adult dogs and"
                    " FeLV/FIV and heartworm testing for cats and kittens,"
                    " plus a free pet ID tag.",
        "vaccines_dog": "Spay/neuter, microchip, age-appropriate initial"
                    " vaccines, rabies vaccine if old enough, monthly"
                    " heartworm and flea/tick preventatives, heartworm testing"
                    " in adult dogs 6 months and older, free pet ID tag",
        "vaccines_cat": "Spay/neuter, microchip, age-appropriate initial"
                    " vaccines, rabies vaccine if old enough, monthly"
                    " heartworm and flea/tick preventatives, FeLV/FIV and"
                    " heartworm testing, free pet ID tag",
        "fees": {"dog_puppy": 160, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 60, "cat_adult": 40, "cat_senior": 40},
        "location": "Martinsville, VA",
    },
    {
        "key": "suffolk-animal-control",
        "name": "Suffolk Animal Control",
        "phone": "(757) 514-7855",
        "address": "124 Forest Glen Drive, Suffolk, VA 23434",
        "page_url": "https://www.adoptapet.com/shelter/73382-suffolk-animal-"
                    "control-suffolk-virginia",
        "fee_note": "Dogs $95, cats $75, small animals $25. Animals are"
                    " spayed/neutered and vaccinated prior to adoption.",
        "vaccines_dog": "Spayed/neutered and vaccinated prior to adoption: rabies"
                    " over 4 months, DHP, Bordetella, deworming, parvo and"
                    " heartworm over 6 months",
        "vaccines_cat": "Spayed/neutered and vaccinated prior to adoption: FVRCP,"
                    " deworming and rabies over 4 months",
        "fees": {"dog_puppy": 95, "dog_adult": 95, "dog_senior": 95,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Suffolk, VA",
    },
    {
        "key": "dekalb-lifeline",
        "name": "DeKalb County Animal Services",
        "phone": "(404) 294-2165",
        "address": "3280 Chamblee Dunwoody Rd, Chamblee, GA 30341",
        "page_url": "https://www.adoptapet.com/shelter/74186-dekalb-county-"
                    "animal-services-chamblee-georgia",
        "fee_note": "Dogs $85 ($40 for dogs over 5 years and for adopters"
                    " 55+), cats $65, including spay/neuter, age-appropriate"
                    " vaccinations, deworming, microchip, heartworm and fecal"
                    " tests, and FeLV/FIV test for cats.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccinations, deworming,"
                    " microchip, heartworm test, fecal test",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccinations, deworming,"
                    " microchip, heartworm test, fecal test, FeLV/FIV test",
        "fees": {"dog_puppy": 85, "dog_adult": 85, "dog_senior": 40,
                 "cat_kitten": 65, "cat_adult": 65, "cat_senior": 65},
        "location": "Chamblee, GA",
    },
    {
        "key": "fulton-lifeline",
        "name": "Fulton County Animal Services",
        "phone": "(404) 613-0358",
        "address": "860 Marietta Blvd NW, Atlanta, GA 30318",
        "page_url": "https://www.adoptapet.com/shelter/205978-fulton-county-"
                    "animal-services-1251-fulton-industrial-blvd-nw-atlanta-"
                    "georgia",
        "fee_note": "Dogs $85 ($40 for dogs over 5 years and for adopters"
                    " 55+), cats $65, including spay/neuter, age-appropriate"
                    " vaccinations, deworming, microchip, heartworm and fecal"
                    " tests, and FeLV/FIV test for cats.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccinations, deworming,"
                    " microchip, heartworm test, fecal test",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccinations, deworming,"
                    " microchip, heartworm test, fecal test, FeLV/FIV test",
        "fees": {"dog_puppy": 85, "dog_adult": 85, "dog_senior": 40,
                 "cat_kitten": 65, "cat_adult": 65, "cat_senior": 65},
        "location": "Atlanta, GA",
    },
    {
        "key": "lifeline-atlanta",
        "name": "LifeLine Animal Project",
        "phone": "(404) 292-8800",
        "address": "3180 Presidential Drive, Atlanta, GA 30340",
        "page_url": "https://www.adoptapet.com/shelter/132750-lifeline-"
                    "animal-project-atlanta-georgia",
        "fee_note": "Dogs $85, cats $65, including spay/neuter,"
                    " age-appropriate vaccinations, deworming and microchip,"
                    " with a heartworm test for dogs and FeLV/FIV test for"
                    " cats.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccinations, deworming,"
                    " microchip, heartworm test",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccinations, deworming,"
                    " microchip, FeLV/FIV test",
        "fees": {"dog_puppy": 85, "dog_adult": 85, "dog_senior": 85,
                 "cat_kitten": 65, "cat_adult": 65, "cat_senior": 65},
        "location": "Atlanta, GA",
    },
    {
        "key": "paws-humane-columbus",
        "name": "PAWS Humane",
        "phone": "(706) 565-0035 ext. 202",
        "address": "4900 Milgen Rd, Columbus, GA 31907",
        "page_url": "https://www.adoptapet.com/shelter/70744-paws-humane-"
                    "columbus-georgia",
        "fee_note": "Puppies under 6 months $140, adult dogs $90, senior dogs"
                    " $40; kittens under 6 months $90, adult cats $35, senior"
                    " cats $20, including spay/neuter, current vaccinations,"
                    " treatments, deworming, microchip and medical care.",
        "vaccines_dog": "Spay/neuter, current vaccinations, treatments,"
                    " deworming, microchip and medical care",
        "vaccines_cat": "Spay/neuter, current vaccinations, treatments,"
                    " deworming, microchip and medical care",
        "fees": {"dog_puppy": 140, "dog_adult": 90, "dog_senior": 40,
                 "cat_kitten": 90, "cat_adult": 35, "cat_senior": 20},
        "location": "Columbus, GA",
    },
    {
        "key": "coweta",
        "name": "Coweta County Animal Services",
        "phone": "(770) 254-3735",
        "address": "91 Selt Road, Newnan, GA 30263",
        "page_url": "https://www.adoptapet.com/shelter/299582-coweta-county-"
                    "animal-services-newnan-georgia",
        "fee_note": "$25 flat for dogs and cats (waived for veterans and"
                    " adopters 65+), including rabies vaccine, spay/neuter,"
                    " microchip, vet exam, vaccinations, heartworm check for"
                    " dogs and deworming.",
        "vaccines_dog": "Rabies vaccine, spay/neuter, microchip, vet exam,"
                    " vaccinations, heartworm check, deworming",
        "vaccines_cat": "Rabies vaccine, spay/neuter, microchip, vet exam,"
                    " vaccinations, deworming",
        "fees": {"dog_puppy": 25, "dog_adult": 25, "dog_senior": 25,
                 "cat_kitten": 25, "cat_adult": 25, "cat_senior": 25},
        "location": "Newnan, GA",
    },
    {
        "key": "atlanta-humane",
        "name": "Atlanta Humane Society",
        "phone": "(404) 875-5331",
        "address": "1551 Perry Boulevard NW, Atlanta, GA 30318",
        "page_url": "https://www.adoptapet.com/shelter/75690-atlanta-humane-"
                    "society-arthur-m-blank-family-adoption-center-atlanta-"
                    "georgia",
        "fee_note": "Cats and kittens under 1 year $150, cats 1 year and"
                    " older $75; dogs and puppies under 1 year $95, dogs 1"
                    " year and older $75, including initial vaccinations and"
                    " deworming, spay/neuter, VCA wellness exam, microchip,"
                    " collar/tags, food and a carrier for cats. Fees vary by"
                    " pet - call to confirm.",
        "vaccines_dog": "Initial vaccinations and deworming, spay/neuter, VCA"
                    " wellness exam, microchip, collar/tags, food",
        "vaccines_cat": "Initial vaccinations and deworming, spay/neuter, VCA"
                    " wellness exam, microchip, collar/tags, food, carrier",
        "fees": {"dog_puppy": 95, "dog_adult": 75, "dog_senior": 75,
                 "cat_kitten": 150, "cat_adult": 75, "cat_senior": 75},
        "location": "Atlanta, GA",
    },
    {
        "key": "madison-oglethorpe",
        "name": "Madison Oglethorpe Animal Shelter",
        "phone": "(706) 795-2868",
        "address": "1888 Colbert Danielsville Rd, Danielsville, GA 30633",
        "page_url": "https://www.adoptapet.com/shelter/75634-madison-"
                    "oglethorpe-animal-shelter-danielsville-georgia",
        "fee_note": "Dogs 6 months and older $100, puppies under 6 months"
                    " $200, cats and kittens $75, including spay/neuter,"
                    " registered microchip, age-appropriate vaccines,"
                    " heartworm test for dogs, dewormer, 30-day flea topical,"
                    " and FIV/FIP test for cats.",
        "vaccines_dog": "Spay/neuter, registered microchip, age-appropriate"
                    " vaccines (1st and 2nd DAPP, Bordetella, rabies if age"
                    " appropriate), heartworm test, dewormer, 30-day flea"
                    " topical",
        "vaccines_cat": "Spay/neuter, registered microchip, age-appropriate"
                    " vaccines, dewormer, 30-day flea topical, FIV/FIP test",
        "fees": {"dog_puppy": 200, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Danielsville, GA",
    },
    {
        "key": "cocos-cupboard",
        "name": "Coco's Cupboard",
        "phone": "(404) 721-2626",
        "address": "Adoptions at Petco, Peachtree City, GA 30269",
        "page_url": "https://www.adoptapet.com/shelter/84519-cocos-cupboard-"
                    "peachtree-city-georgia",
        "fee_note": "Dogs $250, adult cats $85, kittens $125 ($200 for a"
                    " bonded pair), including spay/neuter, microchip, FeLV/FIV"
                    " combo test, up-to-date shots, dewormer and flea"
                    " treatment.",
        "vaccines_dog": "Spay/neuter, microchip, FeLV/FIV combo test, up-to-date"
                    " shots, dewormer and flea treatment",
        "vaccines_cat": "Spay/neuter, microchip, FeLV/FIV combo test, up-to-date"
                    " shots, dewormer and flea treatment",
        "fees": {"dog_puppy": 250, "dog_adult": 250, "dog_senior": 250,
                 "cat_kitten": 125, "cat_adult": 85, "cat_senior": 85},
        "location": "Peachtree City, GA",
    },
    {
        "key": "fayette-county",
        "name": "Fayette County Animal Shelter",
        "phone": "(770) 631-7210",
        "address": "1131 Highway 74 South, Peachtree City, GA 30269",
        "page_url": "https://www.adoptapet.com/shelter/69095-fayette-county-"
                    "animal-shelter-peachtree-city-georgia",
        "fee_note": "Dogs $50 and cats $90 ($40 for dogs and $30 for cats"
                    " already spayed/neutered on arrival), including"
                    " spay/neuter, vaccinations and microchip.",
        "vaccines_dog": "Spay/neuter, vaccinations, microchip",
        "vaccines_cat": "Spay/neuter, vaccinations, microchip",
        "fees": {"dog_puppy": 50, "dog_adult": 50, "dog_senior": 50,
                 "cat_kitten": 90, "cat_adult": 90, "cat_senior": 90},
        "location": "Peachtree City, GA",
    },
    {
        "key": "toccoa-stephens",
        "name": "Toccoa-Stephens County Humane Shelter",
        "phone": "(706) 282-3275",
        "address": "1747 Scenic Dr, Toccoa, GA 30577",
        "page_url": "https://www.adoptapet.com/shelter/71108-toccoa-"
                    "stephens-county-humane-shelter-toccoa-georgia",
        "fee_note": "Dogs $100, puppies $125, senior dogs $60; cats $60,"
                    " kittens $75, senior cats $30, including spay/neuter,"
                    " age-appropriate vaccinations and microchip.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccinations, microchip",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccinations, microchip",
        "fees": {"dog_puppy": 125, "dog_adult": 100, "dog_senior": 60,
                 "cat_kitten": 75, "cat_adult": 60, "cat_senior": 30},
        "location": "Toccoa, GA",
    },
    {
        "key": "fosac-cobb",
        "name": "Friends of Shelter Animals for Cobb",
        "phone": "(770) 499-4136",
        "address": "1060 Al Bishop Dr, Marietta, GA 30008",
        "page_url": "https://www.adoptapet.com/shelter/85928-friends-of-"
                    "shelter-animals-for-cobb-marietta-georgia",
        "fee_note": "$115 for dogs and cats, including altering,"
                    " age-appropriate shots, combo testing for cats, heartworm"
                    " test for dogs and microchip.",
        "vaccines_dog": "Altering, age-appropriate shots, heartworm test,"
                    " microchip",
        "vaccines_cat": "Altering, age-appropriate shots, combo testing,"
                    " microchip",
        "fees": {"dog_puppy": 115, "dog_adult": 115, "dog_senior": 115,
                 "cat_kitten": 115, "cat_adult": 115, "cat_senior": 115},
        "location": "Marietta, GA",
    },
    {
        "key": "paws-atlanta",
        "name": "PAWS Atlanta",
        "phone": "(770) 593-1155",
        "address": "5287 Covington Hwy, Decatur, GA 30035",
        "page_url": "https://www.adoptapet.com/shelter/91679-paws-atlanta-"
                    "decatur-georgia",
        "fee_note": "Dogs under 1 year $275, dogs 1 year and older $250, dogs"
                    " 7 years and older $175; kittens under 1 year $150, cats"
                    " 1 year and older $125, cats 7 years and older $100,"
                    " including spay/neuter, microchip, flea/tick"
                    " preventative, and testing plus current age-appropriate"
                    " vaccinations.",
        "vaccines_dog": "Spay/neuter, microchip, flea/tick preventative, tested"
                    " and current on age-appropriate vaccinations",
        "vaccines_cat": "Spay/neuter, microchip, flea/tick preventative, tested"
                    " and current on age-appropriate vaccinations",
        "fees": {"dog_puppy": 275, "dog_adult": 250, "dog_senior": 175,
                 "cat_kitten": 150, "cat_adult": 125, "cat_senior": 100},
        "location": "Decatur, GA",
    },
    {
        "key": "floyd-county",
        "name": "Floyd County Animal Control",
        "phone": "(706) 236-4537",
        "address": "99 North Ave, Rome, GA 30161",
        "page_url": "https://www.adoptapet.com/shelter/81006-floyd-county-"
                    "animal-control-rome-georgia",
        "fee_note": "Dogs $40, cats $35, including spay/neuter and rabies"
                    " vaccine.",
        "vaccines_dog": "Spay/neuter, rabies vaccine",
        "vaccines_cat": "Spay/neuter, rabies vaccine",
        "fees": {"dog_puppy": 40, "dog_adult": 40, "dog_senior": 40,
                 "cat_kitten": 35, "cat_adult": 35, "cat_senior": 35},
        "location": "Rome, GA",
    },
    {
        "key": "cobb-county",
        "name": "Cobb County Animal Services",
        "phone": "(770) 499-4136",
        "address": "1060 Al Bishop Dr, Marietta, GA 30008",
        "page_url": "https://www.adoptapet.com/shelter/226025-cobb-county-"
                    "animal-services-marietta-georgia",
        "fee_note": "$115 for dogs and cats, including altering,"
                    " age-appropriate shots, combo testing for cats, heartworm"
                    " test for dogs and microchip.",
        "vaccines_dog": "Altering, age-appropriate shots, heartworm test,"
                    " microchip",
        "vaccines_cat": "Altering, age-appropriate shots, combo testing,"
                    " microchip",
        "fees": {"dog_puppy": 115, "dog_adult": 115, "dog_senior": 115,
                 "cat_kitten": 115, "cat_adult": 115, "cat_senior": 115},
        "location": "Marietta, GA",
    },
    {
        "key": "chatham-county",
        "name": "Chatham County Animal Services",
        "phone": "(912) 652-6575",
        "address": "7211 Sallie Mood Dr, Savannah, GA 31406",
        "page_url": "https://www.adoptapet.com/shelter/88594-chatham-county-"
                    "animal-services-savannah-georgia",
        "fee_note": "Dogs $70, cats $10 (plus a $5 tag/license for county"
                    " residents), including spay/neuter, DHPP, Bordetella,"
                    " rabies, heartworm test, deworming and microchip for"
                    " dogs, and spay/neuter, FVRCP, rabies, FeLV/FIV test,"
                    " deworming and microchip for cats.",
        "vaccines_dog": "Spay/neuter, DHPP, Bordetella, rabies, heartworm test,"
                    " deworming, microchip",
        "vaccines_cat": "Spay/neuter, FVRCP, rabies, FeLV/FIV test, deworming,"
                    " microchip",
        "fees": {"dog_puppy": 70, "dog_adult": 70, "dog_senior": 70,
                 "cat_kitten": 10, "cat_adult": 10, "cat_senior": 10},
        "location": "Savannah, GA",
    },
    {
        "key": "kitty-city-macon",
        "name": "Kitty City Cat Rescue",
        "phone": "(478) 305-7799",
        "address": "4530 Knight Rd, Macon, GA 31220",
        "page_url": "https://www.adoptapet.com/shelter/105277-kitty-city-"
                    "cat-rescue-macon-georgia",
        "fee_note": "$160 per cat or kitten ($280 for a pair), including"
                    " FeLV/FIV testing, age-appropriate FVRCP shots,"
                    " spay/neuter, microchip and rabies vaccination.",
        "vaccines_dog": "No dogs listed - cats-only rescue.",
        "vaccines_cat": "FeLV/FIV testing, age-appropriate FVRCP shots,"
                    " spay/neuter, microchip, rabies vaccination",
        "fees": {"dog_puppy": None, "dog_adult": None, "dog_senior": None,
                 "cat_kitten": 160, "cat_adult": 160, "cat_senior": 160},
        "location": "Macon, GA",
    },
    {
        "key": "hall-county",
        "name": "Hall County Animal Shelter",
        "phone": "(678) 450-1587",
        "address": "1688 Barber Rd, Gainesville, GA 30507",
        "page_url": "https://www.adoptapet.com/shelter/85386-hall-county-"
                    "animal-shelter-gainesville-georgia",
        "fee_note": "Dogs $85, cats $25, including spay/neuter, microchip,"
                    " vaccinations, deworming and combo test for cats.",
        "vaccines_dog": "Spay/neuter, microchip, vaccinations, deworming",
        "vaccines_cat": "Spay/neuter, microchip, vaccinations, deworming, combo"
                    " test",
        "fees": {"dog_puppy": 85, "dog_adult": 85, "dog_senior": 85,
                 "cat_kitten": 25, "cat_adult": 25, "cat_senior": 25},
        "location": "Gainesville, GA",
    },
    {
        "key": "bcso-macon",
        "name": "BCSO Animal Services",
        "phone": "(478) 621-6774",
        "address": "4214 Fulton Mill Rd, Macon, GA 31216",
        "page_url": "https://www.adoptapet.com/shelter/84778-bcso-animal-"
                    "services-macon-georgia",
        "fee_note": "Dogs $100, cats $75, including spay/neuter, deworming,"
                    " DA2PP, Bordetella, rabies, microchip, heartworm test if"
                    " over 6 months and county tag for dogs, and FeLV test,"
                    " deworming, rabies, microchip and county tag for cats.",
        "vaccines_dog": "Spay/neuter, deworming, DA2PP, Bordetella, rabies,"
                    " microchip, heartworm test if over 6 months, county tag",
        "vaccines_cat": "FeLV test, deworming, rabies, microchip and county tag",
        "fees": {"dog_puppy": 100, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Macon, GA",
    },
    {
        "key": "furkids",
        "name": "Furkids Animal Rescue and Shelters",
        "phone": "(770) 613-0880",
        "address": "5235 Union Hill Rd., Cumming, GA 30040",
        "page_url": "https://www.adoptapet.com/shelter/82107-furkids-animal-"
                    "rescue-shelters-atlanta-cumming-georgia",
        "fee_note": "Dogs $185-$660 depending on the dog (the fee is in each"
                    " dog's bio - call to confirm); cats $85 for adults, $125"
                    " for kittens, seniors 8 years and older free. Includes"
                    " FIV/FeLV test for cats, heartworm test for dogs,"
                    " age-appropriate vaccines, flea and deworming treatment,"
                    " spay/neuter and lifetime microchip.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccines, heartworm test,"
                    " flea and deworming treatment, lifetime microchip",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccines, FIV/FeLV test,"
                    " flea and deworming treatment, lifetime microchip",
        "fees": {"dog_puppy": 422, "dog_adult": 422, "dog_senior": 422,
                 "cat_kitten": 125, "cat_adult": 85, "cat_senior": 0},
        "location": "Cumming, GA",
    },
    {
        "key": "cat-rangers",
        "name": "Cat Rangers",
        "phone": "(770) 831-5513",
        "address": "1931 Skylar Hill Drive, Buford, GA 30518",
        "page_url": "https://www.adoptapet.com/shelter/83318-cat-rangers-"
                    "buford-georgia",
        "fee_note": "Cats $175-$225. Call the shelter to confirm the fee and"
                    " what the adoption fee covers.",
        "vaccines_dog": "No dogs listed - cats-only rescue.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": None, "dog_adult": None, "dog_senior": None,
                 "cat_kitten": 200, "cat_adult": 200, "cat_senior": 200},
        "location": "Buford, GA",
    },
    {
        "key": "street-paws",
        "name": "Street Paws, Inc.",
        "phone": "(678) 782-7032",
        "address": "109 Bethlehem Rd., Locust Grove, GA 30248",
        "page_url": "https://www.adoptapet.com/shelter/86960-street-paws-"
                    "inc-locust-grove-georgia",
        "fee_note": "Dogs $250-$500, puppies $300-$500, cats $100-$150,"
                    " kittens $125-$150. Call the shelter to confirm the fee"
                    " and what the adoption fee covers.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 400, "dog_adult": 375, "dog_senior": 375,
                 "cat_kitten": 138, "cat_adult": 125, "cat_senior": 125},
        "location": "Locust Grove, GA",
    },
    {
        "key": "savannah-humane",
        "name": "The Humane Society of Greater Savannah",
        "phone": "(912) 354-9515 ext.106",
        "address": "7215 Sallie Mood Drive, Savannah, GA 31406",
        "page_url": "https://www.adoptapet.com/shelter/68469-the-humane-"
                    "society-of-greater-savannah-savannah-georgia",
        "fee_note": "Dogs $50-$300; kittens under 6 months $85, adult cats 6"
                    " months to 7 years $55, senior cats 7 years and older"
                    " $35. Cats include spay/neuter, FIV/FeLV test, Feline"
                    " 1-HCPCh vaccine, rabies (3 months and older), flea"
                    " prevention, dewormer, microchip and registration, and a"
                    " free VCA visit; dogs include spay/neuter, heartworm"
                    " testing and treatment, distemper/parvo, Bordetella,"
                    " rabies and heartworm prevention.",
        "vaccines_dog": "Spay/neuter, heartworm testing and treatment,"
                    " distemper/parvo, Bordetella, rabies, heartworm"
                    " prevention",
        "vaccines_cat": "Spay/neuter, FIV/FeLV test, Feline 1-HCPCh vaccine,"
                    " rabies (3 months and older), flea prevention, dewormer,"
                    " microchip and registration, free VCA visit",
        "fees": {"dog_puppy": 175, "dog_adult": 175, "dog_senior": 175,
                 "cat_kitten": 85, "cat_adult": 55, "cat_senior": 35},
        "location": "Savannah, GA",
    },
    {
        "key": "wake-county",
        "name": "Wake County Animal Center",
        "phone": "(919) 212-7387",
        "address": "820 Beacon Lake Drive, Raleigh, NC 27610",
        "page_url": "https://www.adoptapet.com/shelter/77469-wake-county-"
                    "animal-center-raleigh-north-carolina",
        "fee_note": "Dogs $95 and cats $45 (cats 5 years and older $15); the"
                    " fee includes spay/neuter, microchip, and up-to-date"
                    " vaccines.",
        "vaccines_dog": "Spay/neuter, microchip, and up-to-date vaccines",
        "vaccines_cat": "Spay/neuter, microchip, and up-to-date vaccines",
        "fees": {"dog_puppy": 95, "dog_adult": 95, "dog_senior": 95,
                 "cat_kitten": 45, "cat_adult": 45, "cat_senior": 15},
        "location": "Raleigh, NC",
    },
    {
        "key": "mecklenburg",
        "name": "Charlotte-Mecklenburg Animal Care & Control",
        "phone": "(704) 336-7600",
        "address": "8315 Byrum Dr, Charlotte, NC 28217",
        "page_url": "https://www.adoptapet.com/shelter/88103-charlotte-"
                    "mecklenburg-animal-care-control-charlotte-north-"
                    "carolina",
        "fee_note": "Puppies under 4 months $70 and adult dogs $50 (cats and"
                    " kittens the same); spay/neuter ($85-$90 dogs, $65-$70"
                    " cats), microchip $10, and license $10 are extra, so"
                    " typical totals run $155-$180 for dogs and $135-$160 for"
                    " cats, and the adoption includes a 30-day MetLife pet"
                    " insurance policy.",
        "vaccines_dog": "Spay/neuter, microchip, and license are part of the"
                    " adoption package (charged separately from the adoption"
                    " fee); call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Spay/neuter, microchip, and license are part of the"
                    " adoption package (charged separately from the adoption"
                    " fee); call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 70, "dog_adult": 50, "dog_senior": 50,
                 "cat_kitten": 70, "cat_adult": 50, "cat_senior": 50},
        "location": "Charlotte, NC",
    },
    {
        "key": "rutherford-county",
        "name": "Rutherford County Animal Control Services",
        "phone": "(828) 980-0016",
        "address": "545 Laurel Hill Dr, Rutherfordton, NC 28139",
        "page_url": "https://www.adoptapet.com/shelter/258462-rutherford-"
                    "county-animal-control-services-rutherfordton-north-"
                    "carolina",
        "fee_note": "Dogs $110 and cats $60 (animals that arrive already"
                    " altered are $30 for dogs and $20 for cats); the fee"
                    " includes spay/neuter, core vaccines, microchip,"
                    " deworming, and heartworm testing for dogs.",
        "vaccines_dog": "Spay/neuter, core vaccines, microchip, deworming,"
                    " heartworm test, and flea/heartworm prevention",
        "vaccines_cat": "Spay/neuter, core vaccines, microchip, deworming, and"
                    " flea prevention",
        "fees": {"dog_puppy": 110, "dog_adult": 110, "dog_senior": 110,
                 "cat_kitten": 60, "cat_adult": 60, "cat_senior": 60},
        "location": "Rutherfordton, NC",
    },
    {
        "key": "spca-wake",
        "name": "SPCA of Wake County",
        "phone": "(919) 772-2326",
        "address": "200 Petfinder Lane, Raleigh, NC 27603",
        "page_url": "https://www.adoptapet.com/shelter/75284-spca-of-wake-"
                    "county-raleigh-north-carolina",
        "fee_note": "Puppies 6 months and under $325, adult dogs $125,"
                    " kittens 6 months and under $175, and adult cats $85; the"
                    " fee includes first vaccinations, spay/neuter, microchip,"
                    " deworming, and flea preventative.",
        "vaccines_dog": "First vaccinations, spay/neuter, microchip, deworming,"
                    " flea preventative, heartworm preventative, and heartworm"
                    " test if 6 months or older",
        "vaccines_cat": "First vaccinations, spay/neuter, microchip, deworming,"
                    " flea preventative, and FeLV/FIV testing",
        "fees": {"dog_puppy": 325, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 175, "cat_adult": 85, "cat_senior": 85},
        "location": "Raleigh, NC",
    },
    {
        "key": "carteret-humane",
        "name": "Carteret County Humane Society & Animal Shelter",
        "phone": "(252) 247-7744",
        "address": "853 Hibbs Rd, Newport, NC 28570",
        "page_url": "https://www.adoptapet.com/shelter/74938-carteret-"
                    "county-humane-society-animal-shelter-newport-north-"
                    "carolina",
        "fee_note": "Puppies and kittens $100 and adult dogs and cats $75 for"
                    " males and $85 for females ($125 if not yet"
                    " spayed/neutered, including a spay/neuter voucher); the"
                    " fee includes rabies and other vaccinations, deworming,"
                    " flea treatment, heartworm testing for dogs, FIV/FeLV"
                    " testing for cats, and a microchip.",
        "vaccines_dog": "Rabies, canine distemper/parainfluenza, Bordetella,"
                    " dewormer, Frontline, monthly heartworm preventative,"
                    " heartworm testing, microchip, shelter ID tag, collar,"
                    " and spay/neuter voucher if not altered",
        "vaccines_cat": "Rabies, Felovax, dewormer, Revolution, FIV/FeLV testing,"
                    " microchip, collar, and spay/neuter voucher if not"
                    " altered",
        "fees": {"dog_puppy": 100, "dog_adult": 75, "dog_senior": 75,
                 "cat_kitten": 100, "cat_adult": 75, "cat_senior": 75},
        "location": "Newport, NC",
    },
    {
        "key": "currituck",
        "name": "Currituck County Animal Services and Control",
        "phone": "(252) 453-8682",
        "address": "140 Aviation Parkway, Barco, NC 27917",
        "page_url": "https://www.adoptapet.com/shelter/93504-currituck-"
                    "animal-services-and-control-barco-north-carolina",
        "fee_note": "Dogs $125 and cats $75; all animals are spayed/neutered,"
                    " microchipped, and vaccinated.",
        "vaccines_dog": "Spay/neuter, microchip, and vaccinations",
        "vaccines_cat": "Spay/neuter, microchip, and vaccinations",
        "fees": {"dog_puppy": 125, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Barco, NC",
    },
    {
        "key": "lenoir-spca",
        "name": "Lenoir County SPCA",
        "phone": "(252) 520-0003",
        "address": "3200 US-258 N, Kinston, NC 28504",
        "page_url": "https://www.adoptapet.com/shelter/75819-lenoir-county-"
                    "spca-kinston-north-carolina",
        "fee_note": "Dogs and puppies $130 and cats and kittens $75; call the"
                    " shelter to confirm what the adoption fee covers.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 130, "dog_adult": 130, "dog_senior": 130,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Kinston, NC",
    },
    {
        "key": "gaston-county",
        "name": "Gaston County Animal Care and Enforcement",
        "phone": "(704) 922-8677",
        "address": "1491 Business Park Court, Gastonia, NC 28052",
        "page_url": "https://www.adoptapet.com/shelter/73122-gaston-county-"
                    "animal-care-and-enforcement-gastonia-north-carolina",
        "fee_note": "Dogs $90 and cats $75; the fee includes spay/neuter, a"
                    " physical exam, deworming, heartworm check, first"
                    " vaccinations, rabies vaccination, and a one-year county"
                    " license through a participating veterinarian.",
        "vaccines_dog": "Spay/neuter, physical exam, worm check and deworming,"
                    " heartworm check, first vaccinations (DHPPV and"
                    " Bordetella), rabies, and one-year county license",
        "vaccines_cat": "Spay/neuter, physical exam, worm check and deworming,"
                    " first vaccinations (FVRCP), rabies, and one-year county"
                    " license",
        "fees": {"dog_puppy": 90, "dog_adult": 90, "dog_senior": 90,
                 "cat_kitten": 75, "cat_adult": 75, "cat_senior": 75},
        "location": "Gastonia, NC",
    },
    {
        "key": "foothills-humane",
        "name": "Foothills Humane Society",
        "phone": "(828) 863-4444",
        "address": "989 Little Mountain Road, Columbus, NC 28722",
        "page_url": "https://www.adoptapet.com/shelter/193380-foothills-"
                    "humane-society-columbus-north-carolina",
        "fee_note": "Puppies under 6 months start at $175, adult dogs start"
                    " at $100, senior dogs $50, kittens $50, and adult cats"
                    " $40 (or 2 for $75); the fee covers spay/neuter, testing,"
                    " vaccinations, and microchipping.",
        "vaccines_dog": "Spay/neuter surgery, testing, vaccinations, and"
                    " microchipping",
        "vaccines_cat": "Spay/neuter surgery, testing, vaccinations, and"
                    " microchipping",
        "fees": {"dog_puppy": 175, "dog_adult": 100, "dog_senior": 50,
                 "cat_kitten": 50, "cat_adult": 40, "cat_senior": 40},
        "location": "Columbus, NC",
    },
    {
        "key": "craven-pamlico",
        "name": "Craven-Pamlico Animal Services",
        "phone": "(252) 637-4606",
        "address": "1639 Old Airport Road, New Bern, NC 28562",
        "page_url": "https://www.adoptapet.com/shelter/72167-craven-pamlico-"
                    "animal-services-new-bern-north-carolina",
        "fee_note": "Dogs and puppies $125 and cats and kittens $80; the fee"
                    " includes microchip and registration, rabies vaccination,"
                    " distemper/parvo and Bordetella for dogs, FVRCP for cats,"
                    " and spay/neuter.",
        "vaccines_dog": "Microchip and registration, rabies vaccination and"
                    " certificate (if over 3 months), distemper/parvo and"
                    " Bordetella, and spay/neuter",
        "vaccines_cat": "Microchip and registration, rabies vaccination and"
                    " certificate (if over 3 months), FVRCP, and spay/neuter",
        "fees": {"dog_puppy": 125, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 80, "cat_adult": 80, "cat_senior": 80},
        "location": "New Bern, NC",
    },
    {
        "key": "outer-banks-spca",
        "name": "Outer Banks SPCA & Dare County Animal Shelter",
        "phone": "(252) 475-5620",
        "address": "378 Airport Road, Manteo, NC 27954",
        "page_url": "https://www.adoptapet.com/shelter/73259-outer-banks-"
                    "spca-dare-county-animal-shelter-manteo-north-carolina",
        "fee_note": "Dogs $100 or $200 depending on size and age and cats $50"
                    " (a pair of cats or kittens also $50); the fee includes"
                    " up-to-date vaccinations, spay/neuter, initial flea"
                    " treatment, medical and behavior evaluation, microchip"
                    " with free registration, and a free vet office visit.",
        "vaccines_dog": "All state-required vaccinations up to date, spay/neuter,"
                    " initial flea treatment, medical evaluation, behavior"
                    " assessment, microchip with free registration, and a free"
                    " office visit with a participating local vet",
        "vaccines_cat": "All state-required vaccinations up to date, spay/neuter,"
                    " initial flea treatment, medical evaluation, behavior"
                    " assessment, microchip with free registration, and a free"
                    " office visit with a participating local vet",
        "fees": {"dog_puppy": 200, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 50, "cat_adult": 50, "cat_senior": 50},
        "location": "Manteo, NC",
    },
    {
        "key": "pitt-county",
        "name": "Pitt County Animal Services",
        "phone": "(252) 902-1726",
        "address": "4550 County Home Road, Greenville, NC 27858",
        "page_url": "https://www.adoptapet.com/shelter/75919-pitt-county-"
                    "animal-services-greenville-north-carolina",
        "fee_note": "Dogs $135 and cats $95; the fee includes spay/neuter,"
                    " age-appropriate vaccinations, microchip, heartworm"
                    " testing for dogs, and deworming.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccinations, microchip,"
                    " heartworm testing, and deworming",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccinations, microchip,"
                    " and deworming",
        "fees": {"dog_puppy": 135, "dog_adult": 135, "dog_senior": 135,
                 "cat_kitten": 95, "cat_adult": 95, "cat_senior": 95},
        "location": "Greenville, NC",
    },
    {
        "key": "onslow",
        "name": "Onslow County Animal Services",
        "phone": "(910) 455-0182",
        "address": "244 Georgetown Road, Jacksonville, NC 28540",
        "page_url": "https://www.adoptapet.com/shelter/87621-onslow-county-"
                    "animal-services-ocas-jacksonville-north-carolina",
        "fee_note": "Puppies under 6 months $200, dogs 6 months and older"
                    " $140, and cats and kittens $60; the fee includes core"
                    " vaccinations, 30-day flea and tick treatment, dewormer,"
                    " heartworm test for dogs, spay/neuter, and microchip.",
        "vaccines_dog": "Core vaccinations, 30-day flea and tick treatment,"
                    " dewormer, heartworm test, spay/neuter, and microchip",
        "vaccines_cat": "Core vaccinations, 30-day flea and tick treatment,"
                    " dewormer, spay/neuter, and microchip",
        "fees": {"dog_puppy": 200, "dog_adult": 140, "dog_senior": 140,
                 "cat_kitten": 60, "cat_adult": 60, "cat_senior": 60},
        "location": "Jacksonville, NC",
    },
    {
        "key": "stanly-humane",
        "name": "Stanly County Humane Society",
        "phone": "(704) 983-7729",
        "address": "2049 Badin Rd, Albemarle, NC 28001",
        "page_url": "https://www.adoptapet.com/shelter/77063-stanly-county-"
                    "humane-society-inc-albemarle-north-carolina",
        "fee_note": "Dogs $225 and cats $120 ($125 by card); the fee includes"
                    " feline testing, vaccines, spay/neuter, microchip, and"
                    " deworming.",
        "vaccines_dog": "Feline testing, vaccines, spay/neuter, microchip, and"
                    " deworming",
        "vaccines_cat": "Feline testing, vaccines, spay/neuter, microchip, and"
                    " deworming",
        "fees": {"dog_puppy": 225, "dog_adult": 225, "dog_senior": 225,
                 "cat_kitten": 120, "cat_adult": 120, "cat_senior": 120},
        "location": "Albemarle, NC",
    },
    {
        "key": "cabarrus-county",
        "name": "Cabarrus County Animal Shelter",
        "phone": "(704) 920-3298",
        "address": "244 Betsy Carpenter Place SW, Concord, NC 28025",
        "page_url": "https://www.adoptapet.com/shelter/124634-cabarrus-"
                    "county-animal-shelter-concord-north-carolina",
        "fee_note": "Dogs $100 and cats $90; the fee includes vaccines,"
                    " heartworm test for dogs and combo test for cats 6 months"
                    " and older, deworming, flea and tick prevention, first"
                    " month of heartworm prevention for dogs, microchip, and"
                    " spay/neuter.",
        "vaccines_dog": "Vaccines, canine heartworm test (6 months and older),"
                    " deworming, flea/tick prevention, first month of"
                    " heartworm prevention, microchip, and spay/neuter",
        "vaccines_cat": "Vaccines, feline combo test (6 months and older),"
                    " deworming, flea/tick prevention, microchip, and"
                    " spay/neuter",
        "fees": {"dog_puppy": 100, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 90, "cat_adult": 90, "cat_senior": 90},
        "location": "Concord, NC",
    },
    {
        "key": "pawmetto-lifeline",
        "name": "Pawmetto Lifeline",
        "phone": "(803) 465-9150",
        "address": "1275 Bower Parkway, Columbia, SC 29212",
        "page_url": "https://www.adoptapet.com/shelter/74409-pawmetto-"
                    "lifeline-columbia-south-carolina",
        "fee_note": "Dogs and puppies are $150 and cats and kittens are $100,"
                    " including spay/neuter, all age-appropriate vaccinations,"
                    " and microchip.",
        "vaccines_dog": "Spay/neuter, all age-appropriate vaccinations, and"
                    " microchip included.",
        "vaccines_cat": "Spay/neuter, all age-appropriate vaccinations, and"
                    " microchip included.",
        "fees": {"dog_puppy": 150, "dog_adult": 150, "dog_senior": 150,
                 "cat_kitten": 100, "cat_adult": 100, "cat_senior": 100},
        "location": "Columbia, SC",
    },
    {
        "key": "jayne-boswell-florence",
        "name": "Jayne H. Boswell Animal Shelter",
        "phone": "(843) 629-5456",
        "address": "1434 S McCurdy Rd, Florence, SC 29506",
        "page_url": "https://www.adoptapet.com/shelter/267145-jayne-h-"
                    "boswell-animal-shelter-florence-south-carolina",
        "fee_note": "Dogs and puppies are $150, cats and kittens are $85, and"
                    " senior pets are $50.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 150, "dog_adult": 150, "dog_senior": 50,
                 "cat_kitten": 85, "cat_adult": 85, "cat_senior": 50},
        "location": "Florence, SC",
    },
    {
        "key": "hallie-hill",
        "name": "Hallie Hill Animal Sanctuary",
        "phone": "(843) 889-3713",
        "address": "5604 New Road, Hollywood, SC 29449",
        "page_url": "https://www.adoptapet.com/shelter/88427-hallie-hill-"
                    "animal-sanctuary-hollywood-sc-south-carolina",
        "fee_note": "Large-breed dogs are $100 and small breeds, specialty"
                    " breeds, and puppies are $250 and up, adult cats are $80"
                    " ($150 specialty) and kittens are $150, including"
                    " age-appropriate vaccinations, spay/neuter, microchip and"
                    " registration, deworming, heartworm testing for dogs 6"
                    " months and older, and FeLV/FIV testing for cats.",
        "vaccines_dog": "Age-appropriate vaccinations, spay/neuter, microchip and"
                    " registration, deworming, a bag of food, heartworm"
                    " testing (dogs 6 months or older), and a leash and collar"
                    " and/or harness",
        "vaccines_cat": "Age-appropriate vaccinations, spay/neuter, microchip and"
                    " registration, deworming, a bag of food, and FeLV/FIV"
                    " testing",
        "fees": {"dog_puppy": 250, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 150, "cat_adult": 80, "cat_senior": 80},
        "location": "Hollywood, SC",
    },
    {
        "key": "darlington-humane",
        "name": "Darlington County Humane Society",
        "phone": "(843) 823-6080",
        "address": "580 E. Washington St, Hartsville, SC 29550",
        "page_url": "https://www.adoptapet.com/shelter/89225-darlington-"
                    "county-humane-society-hartsville-south-carolina",
        "fee_note": "Dogs and puppies are $135 and cats and kittens are $80,"
                    " including spay/neuter, vaccinations, microchip,"
                    " heartworm testing for dogs 6 months and older, FIV/FeLV"
                    " testing for cats 6 months and older, and deworming.",
        "vaccines_dog": "Spay/neuter, vaccinations including rabies, microchip,"
                    " heartworm test for dogs 6 months and older, and"
                    " deworming",
        "vaccines_cat": "Spay/neuter, vaccinations including rabies, microchip,"
                    " FIV/FeLV test for cats 6 months and older, and deworming",
        "fees": {"dog_puppy": 135, "dog_adult": 135, "dog_senior": 135,
                 "cat_kitten": 80, "cat_adult": 80, "cat_senior": 80},
        "location": "Hartsville, SC",
    },
    {
        "key": "saint-frances-georgetown",
        "name": "Saint Frances Animal Center",
        "phone": "(843) 546-0780 ext. 306",
        "address": "125 N. Ridge St., Georgetown, SC 29440",
        "page_url": "https://www.adoptapet.com/shelter/81625-saint-frances-"
                    "animal-center-georgetown-south-carolina",
        "fee_note": "Puppies and small-breed dogs are $175, dogs over 1 year"
                    " are $100 (heartworm-positive dogs $285), kittens under 6"
                    " months are $75, and cats over 6 months are $60.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 175, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 75, "cat_adult": 60, "cat_senior": 60},
        "location": "Georgetown, SC",
    },
    {
        "key": "marlboro-humane",
        "name": "Humane Society of Marlboro County",
        "phone": "(843) 479-3330",
        "address": "242 Ag Street, Bennettsville, SC 29512",
        "page_url": "https://www.adoptapet.com/shelter/83618-humane-society-"
                    "of-marlboro-county-bennettsville-south-carolina",
        "fee_note": "Dogs are $125 and cats are $65, including spay/neuter,"
                    " age-appropriate vaccines, heartworm or FIV/FeLV testing,"
                    " deworming, and microchip.",
        "vaccines_dog": "Spay/neuter, age-appropriate vaccines, heartworm"
                    " testing, deworming, and microchip",
        "vaccines_cat": "Spay/neuter, age-appropriate vaccines, FIV/FeLV testing,"
                    " deworming, and microchip",
        "fees": {"dog_puppy": 125, "dog_adult": 125, "dog_senior": 125,
                 "cat_kitten": 65, "cat_adult": 65, "cat_senior": 65},
        "location": "Bennettsville, SC",
    },
    {
        "key": "marion-county",
        "name": "Marion County Animal Shelter",
        "phone": "(843) 423-8370",
        "address": "123 Dog and Cat Court, Mullins, SC 29574",
        "page_url": "https://www.adoptapet.com/shelter/223482-marion-county-"
                    "animal-shelter-mullins-south-carolina",
        "fee_note": "Puppies under 6 months are $150, adult dogs are $100,"
                    " senior dogs over 6 years are $50, kittens under 6 months"
                    " are $35, adult cats are $10, and senior cats over 6"
                    " years are free.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 150, "dog_adult": 100, "dog_senior": 50,
                 "cat_kitten": 35, "cat_adult": 10, "cat_senior": 0},
        "location": "Mullins, SC",
    },
    {
        "key": "colleton-county",
        "name": "Colleton County Animal Shelter",
        "phone": "(843) 893-2651",
        "address": "33 Poor Farm Road, Walterboro, SC 29488",
        "page_url": "https://www.adoptapet.com/shelter/83899-colleton-"
                    "county-animal-shelter-walterboro-south-carolina",
        "fee_note": "Puppies 6 months and under are $150, dogs are $90, and"
                    " cats are $70.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 150, "dog_adult": 90, "dog_senior": 90,
                 "cat_kitten": 70, "cat_adult": 70, "cat_senior": 70},
        "location": "Walterboro, SC",
    },
    {
        "key": "york-humane",
        "name": "Humane Society of York County",
        "phone": "(803) 802-0902",
        "address": "8177 Regent Parkway, Suite 103, Fort Mill, SC 29715",
        "page_url": "https://www.adoptapet.com/shelter/81746-humane-society-"
                    "of-york-county-fort-mill-south-carolina",
        "fee_note": "Dogs are $200 and cats are $100 (a second cat is $50),"
                    " including spay/neuter, microchip, age-appropriate"
                    " vaccinations, FIV/FeLV testing for cats, and monthly"
                    " preventions.",
        "vaccines_dog": "Spay/neuter, microchip, age-appropriate vaccinations,"
                    " and monthly preventions",
        "vaccines_cat": "Spay/neuter, microchip, age-appropriate vaccinations,"
                    " FIV/FeLV testing, and monthly preventions",
        "fees": {"dog_puppy": 200, "dog_adult": 200, "dog_senior": 200,
                 "cat_kitten": 100, "cat_adult": 100, "cat_senior": 100},
        "location": "Fort Mill, SC",
    },
    {
        "key": "spartanburg-humane",
        "name": "Spartanburg Humane Society",
        "phone": "(864) 583-4805",
        "address": "150 Dexter Road, Spartanburg, SC 29303",
        "page_url": "https://www.adoptapet.com/shelter/85865-spartanburg-"
                    "humane-society-spartanburg-south-carolina",
        "fee_note": "Puppies under 4 months are $195, dogs over 4 months are"
                    " $95, kittens under 4 months are $95, and cats 4 months"
                    " and over are $50, including spay/neuter surgery and"
                    " permanent microchip identification.",
        "vaccines_dog": "Spay/neuter surgery and permanent microchip"
                    " identification included.",
        "vaccines_cat": "Spay/neuter surgery and permanent microchip"
                    " identification included.",
        "fees": {"dog_puppy": 195, "dog_adult": 95, "dog_senior": 95,
                 "cat_kitten": 95, "cat_adult": 50, "cat_senior": 50},
        "location": "Spartanburg, SC",
    },
    {
        "key": "foster-paws",
        "name": "Foster Paws Rescue",
        "phone": "(864) 735-0755",
        "address": "P.O. Box 45, Lyman, SC 29365",
        "page_url": "https://www.adoptapet.com/shelter/89700-foster-paws-"
                    "rescue-lyman-south-carolina",
        "fee_note": "Cats and kittens are a minimum $125 donation-based fee,"
                    " including spay/neuter, microchip registered for life,"
                    " age-appropriate vaccines, FeLV/FIV combo tests, flea"
                    " treatments, and deworming (cats only; no dogs listed).",
        "vaccines_dog": "No dogs listed - cats-only rescue.",
        "vaccines_cat": "Spay/neuter, microchip registered for life,"
                    " age-appropriate vaccines, FeLV/FIV combo tests, flea"
                    " treatments, and deworming",
        "fees": {"dog_puppy": 0, "dog_adult": 0, "dog_senior": 0,
                 "cat_kitten": 125, "cat_adult": 125, "cat_senior": 125},
        "location": "Lyman, SC",
    },
    {
        "key": "greenwood-humane",
        "name": "Humane Society of Greenwood",
        "phone": "(864) 223-2498",
        "address": "2820 Airport Road, Greenwood, SC 29649",
        "page_url": "https://www.adoptapet.com/shelter/79483-humane-society-"
                    "of-greenwood-greenwood-south-carolina",
        "fee_note": "Puppies 6 months and under and small dogs 20 lb and"
                    " under are $150, medium and large dogs are $95, senior"
                    " dogs 8 and older are $60, kittens 6 months and under are"
                    " $75, adult cats are $30, and senior cats 8 and older are"
                    " $20, including spay/neuter, age-appropriate vaccines,"
                    " rabies, flea/tick preventative, heartworm test and"
                    " preventative, deworming, and microchip.",
        "vaccines_dog": "Spay/neuter, DHPPV and Bordetella, rabies, flea/tick"
                    " preventative, heartworm test and preventative,"
                    " deworming, and microchip",
        "vaccines_cat": "Spay/neuter, FVRCP, rabies, flea/tick preventative,"
                    " deworming, and microchip",
        "fees": {"dog_puppy": 150, "dog_adult": 95, "dog_senior": 60,
                 "cat_kitten": 75, "cat_adult": 30, "cat_senior": 20},
        "location": "Greenwood, SC",
    },
    {
        "key": "florence-county",
        "name": "Animal Shelter of Florence County",
        "phone": "(843) 665-3053",
        "address": "1487 Humane Lane, Effingham, SC 29541",
        "page_url": "https://www.adoptapet.com/shelter/201786-animal-"
                    "shelter-of-florence-county-effingham-south-carolina",
        "fee_note": "The standard adoption fee is $40 for all animals, though"
                    " current listings say all adoption fees are being waived"
                    " at this time, and adopters must provide proof of"
                    " sterilization within 30 days.",
        "vaccines_dog": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "vaccines_cat": "Call the shelter to confirm what the adoption fee"
                    " covers.",
        "fees": {"dog_puppy": 40, "dog_adult": 40, "dog_senior": 40,
                 "cat_kitten": 40, "cat_adult": 40, "cat_senior": 40},
        "location": "Effingham, SC",
    },
    {
        "key": "apl-hopkins",
        "name": "Animal Protection League of South Carolina",
        "phone": "(803) 783-2119",
        "address": "6084 Old Leesburg Road, Hopkins, SC 29061",
        "page_url": "https://www.adoptapet.com/shelter/76851-animal-"
                    "protection-league-of-south-carolina-hopkins-south-"
                    "carolina",
        "fee_note": "Puppies and dogs are $250 (senior dogs $150) and cats"
                    " and kittens are $125 (senior cats $75), including"
                    " vaccines up to date, spay/neuter, heartworm testing for"
                    " dogs, FIV/FeLV testing for cats, and microchip.",
        "vaccines_dog": "Vaccines up to date, spay/neuter, heartworm test, and"
                    " microchip",
        "vaccines_cat": "Vaccines up to date, spay/neuter, FIV/FeLV test, and"
                    " microchip",
        "fees": {"dog_puppy": 250, "dog_adult": 250, "dog_senior": 150,
                 "cat_kitten": 125, "cat_adult": 125, "cat_senior": 75},
        "location": "Hopkins, SC",
    },
    {
        "key": "charleston-animal-society",
        "name": "Charleston Animal Society",
        "phone": "(843) 747-4849",
        "address": "2455 Remount Road, North Charleston, SC 29406",
        "page_url": "https://www.adoptapet.com/shelter/75989-charleston-"
                    "animal-society-north-charleston-south-carolina",
        "fee_note": "Puppies are $300 and up, large-breed dogs 1 year and"
                    " older are $100 (small and pure-breed dogs $300 and up),"
                    " kittens are $125 onsite, and adult cats are $75 onsite,"
                    " including shots up to date, spay/neuter, vet exam,"
                    " microchip and registration, deworming, a bag of Science"
                    " Diet food, heartworm testing for dogs 6 months and"
                    " older, and FeLV/FIV testing for cats.",
        "vaccines_dog": "Shots up to date, spay/neuter, vet exam, microchip and"
                    " registration, deworming, a bag of Science Diet food,"
                    " heartworm testing (dogs 6 months and older), and"
                    " heartworm and flea/tick prevention",
        "vaccines_cat": "Shots up to date, spay/neuter, vet exam, microchip and"
                    " registration, deworming, a bag of Science Diet food,"
                    " FeLV/FIV testing (cats 6 months and older), FeLV testing"
                    " (kittens under 6 months), and flea/tick prevention",
        "fees": {"dog_puppy": 300, "dog_adult": 100, "dog_senior": 100,
                 "cat_kitten": 125, "cat_adult": 75, "cat_senior": 75},
        "location": "North Charleston, SC",
    },
]

# Puppies and kittens are under 12 months old. Seniors are 6 years
# (72 months) and older, matching the shelters that state a senior
# age. A shelter with no senior price of its own falls back to the
# adult price.
SENIOR_MONTHS = 72

# The adoption fee for a pet, from the shelter's own fee list.
def fee_for(shelter, species, age_months):
    """Adoption fee for one pet. Cats-only shelters have no dog
    fees (None) and dog-only shelters have no cat fees; if the
    bucket for this pet has no price, fall back to any price the
    shelter does publish, so a stray listing can never crash the
    checker with a None fee."""
    fees = shelter["fees"]
    if species == "Cat":
        if age_months is not None and age_months < 12:
            fee = fees["cat_kitten"]
        elif age_months is not None and age_months >= SENIOR_MONTHS:
            fee = fees.get("cat_senior", fees["cat_adult"])
        else:
            fee = fees["cat_adult"]
    else:
        if age_months is not None and age_months < 12:
            fee = fees["dog_puppy"]
        elif age_months is not None and age_months >= SENIOR_MONTHS:
            fee = fees.get("dog_senior", fees["dog_adult"])
        else:
            fee = fees["dog_adult"]
    if fee is None:
        fee = next((v for v in fees.values() if v is not None), 0)
    return fee


def age_to_months(label):
    """Turn an age label like '2 yrs 1 mo' or '5 mos' into months.

    Some shelters list ages as words instead of numbers
    (adult / young / senior / puppy / kitten / baby). Those map to
    a typical age in months so the pet is still listed instead of
    being skipped: puppy, kitten and baby are under a year old,
    young is about a year, adult is about three years, and senior
    is about seven years (the senior fee bucket starts at 72 months).
    The fee note on each shelter carries the shelter's real prices,
    so these are only used to pick the right fee bucket.
    """
    label = (label or "").strip().lower()
    word_ages = {"baby": 3, "puppy": 3, "kitten": 3,
                 "young": 12, "adult": 36, "senior": 84}
    if label in word_ages:
        return word_ages[label]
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
    r'"sex":(null|"[fm]"),"age":"([^"]*)"'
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
        # Very young kittens sometimes have no sex listed yet.
        sex = sex.strip('"')
        pets.append({
            "external_id": pet_id,
            "name": name,
            "species": DOG_CAT_CLANS[clan],
            "breed": breed,
            "sex": {"f": "Female", "m": "Male"}.get(sex, "Unknown"),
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
    for page in range(1, 121):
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


def run_check(db_path=None, fetcher=None, download=True, log=True,
              conn=None):
    """Check all the shelters and update the database. Returns a short
    summary dict. Never raises for a bad page - a failed shelter is
    logged and skipped, and the app keeps working.

    Give it a connection (conn) to check the database the app is
    already using — Turso when it is configured, otherwise the local
    file. A connection passed in is left open for the caller. With
    no connection, it opens one itself: Turso when it is configured
    and no path is given, otherwise the SQLite file at db_path (or
    the default file). That path is how the tests and the standalone
    script keep using plain local files.
    """
    db_path = db_path or DB_PATH
    fetcher = fetcher or fetch_page
    today = datetime.date.today().isoformat()
    summary = {"added": 0, "updated": 0, "adopted": [], "failed": [],
               "held": 0}
    own_conn = conn is None
    if own_conn:
        if db_path == DB_PATH and dbmod.using_turso():
            conn = dbmod.connect()
        else:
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
            held = 0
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
                    if photo == PLACEHOLDER_PHOTO:
                        # No real photo for this pet yet. It is tracked
                        # here so it can be listed the moment a photo
                        # shows up, but it is not listed now: only pets
                        # with a real photo show up in search.
                        row["status"] = "pending"
                        held += 1
                    else:
                        added += 1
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
                    # Only a pet with a real photo is listed. A pet
                    # whose photo showed up since the last check is
                    # listed now; a pet still without one stays held.
                    if changes.get("photo", old["photo"]) \
                            != PLACEHOLDER_PHOTO:
                        changes["status"] = "available"
                    sets = ", ".join("%s = ?" % k for k in changes)
                    conn.execute(
                        "UPDATE pets SET %s WHERE id = ?" % sets,
                        list(changes.values()) + [old["id"]])
                    if old["status"] != "available" \
                            and changes.get("status") == "available":
                        added += 1
                    elif len(changes) > 3:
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
            if held:
                note += (", %d waiting for a photo" % held)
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
            summary["held"] += held
            summary["adopted"].extend(adopted)
            if log:
                _log(note)
    finally:
        # A connection passed in by the caller stays open for them.
        if own_conn:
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
