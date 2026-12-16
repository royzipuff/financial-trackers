"""Classification tables — names, categories, aliases. No amounts or rates: FX
comes from the bank snapshot. Insight thresholds live in analyze.py with the
logic that uses them.

Your own merchant → category answers do NOT go in this file: they live in
`my_categories.json` at the project root (not committed, see .gitignore), so a
`git pull` never conflicts with them and they never leave your computer.
"""
from __future__ import annotations

import json

from fx import project_root

# Bank debit-currency code (currencyAmount.currencyCode) → SWIFT.
CURRENCY_CODES = {0: "ILS", 19: "USD", 100: "EUR"}

# Card product names as the portal prints them → English label. A product not
# listed here keeps the portal's own name.
CARD_LABELS = {
    "מסטרקארד": "Mastercard",
    "מסטרקארד ביזנס זהב": "Mastercard Business Gold",
    "מסטרקארד זהב": "Mastercard Gold",
    "מסטרקארד פלטינה": "Mastercard Platinum",
    "ויזה": "Visa",
    "ויזה זהב": "Visa Gold",
    "ויזה פלטינה": "Visa Platinum",
    "אמריקן אקספרס": "American Express",
    "ישראכרט": "Isracard",
}

# ── Merchant aliases ────────────────────────────────────────────────────────
# Applied AFTER mechanical cleaning (normalize.py). First regex match wins; the
# value is the display name. Keep the portal's Hebrew business names — only
# merge branches of one chain and tidy foreign billing descriptors.
ALIASES: list[tuple[str, str]] = [
    (r"^SPOTIFY", "Spotify"),
    (r"NETFLIX", "Netflix"),
    (r"HBOMAX|HBO MAX", "HBO Max"),
    (r"DISNEY ?PLUS|DISNEYPLUS", "Disney+"),
    (r"^APPLE\.COM", "Apple (App Store / iCloud)"),
    (r"^GOOGLE", "Google"),
    (r"^AMAZON PRIME", "Amazon Prime"),
    (r"^AMAZON", "Amazon"),
    (r"^ALIEXPRESS", "AliExpress"),
    (r"^AIRBNB", "Airbnb"),
    (r"^BKG$|BOOKING\.COM", "Booking.com"),
    (r"^WOLT", "Wolt"),
    (r"^LIME", "Lime scooters"),
    (r"^STEAMGAMES", "Steam"),
    (r"^TEMU", "Temu"),
    (r"^IHERB", "iHerb"),
    (r"^AIRALO", "Airalo (eSIM)"),
    (r"^GLOBAL-E", "Global-e (online store)"),
    (r"^GETT$", "Gett"),
    (r"^איקאה|^IKEA", "IKEA"),
    (r"^סופר ?-? ?פארם", "סופר-פארם"),
    (r"^אי אם פי אם", "AM:PM"),
    (r"^שופרסל", "שופרסל"),
    (r"^רמי לוי", "רמי לוי"),
    (r"^ויקטורי", "ויקטורי"),
    (r"^יוחננוף", "יוחננוף"),
    (r"^פז ", "פז"),
    (r"^רב חן", "רב חן"),
    (r"^קיי\.אס\.פי", "KSP"),
    (r"^העברה ב ?BIT", "העברה בBIT"),
]

# ── Categories ──────────────────────────────────────────────────────────────
# One English category per transaction. Precedence (normalize.categorize):
#   0. your own mapping (my_categories.json), exact display name
#   1. MERCHANT_CATEGORY regex on the display name
#   2. the bank's own category via BANK_CATEGORY (Hebrew on some cards, MCC
#      text on others)
#   3. the category this merchant got elsewhere in the snapshot (some cards'
#      online charges and open cycle carry no bank category)
#   4. foreign-currency purchase with no category → "Travel"
#   5. "Other"
# A category of your own (say "Pets") needs no code: use
# its name in my_categories.json.
CATEGORIES = [
    "Groceries", "Restaurants & cafés", "Food delivery", "Health & pharmacy",
    "Home & furniture", "Kids & baby", "Clothing", "Travel", "Subscriptions & digital",
    "Gaming", "Online shopping", "Transport & car", "Bills & utilities", "Insurance",
    "Leisure & culture", "Bit transfers", "Other",
]

# ── Your categories ─────────────────────────────────────────────────────────
# Exact display name → category, for merchants the rules below file wrongly or
# leave in "Other". Checked FIRST, because you know what the merchant is and the
# bank's category often does not. Kept in `my_categories.json` at the project
# root, e.g. {"קפה השכונה": "Restaurants & cafés"} — the name exactly as the
# report prints it. USER_CATEGORY below is only the empty default.
USER_CATEGORY: dict[str, str] = {}
MY_CATEGORIES_FILE = "my_categories.json"


def user_categories() -> dict[str, str]:
    """USER_CATEGORY merged with my_categories.json (the file wins)."""
    path = project_root() / MY_CATEGORIES_FILE
    mine: dict[str, str] = {}
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
        if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
            raise ValueError(f"{path} must be a JSON object of \"merchant name\": \"Category\"")
        mine = data
    return {**USER_CATEGORY, **mine}


MERCHANT_CATEGORY: list[tuple[str, str]] = [
    (r"^(UNIQLO|ZARA|H&M|NIKE|ADIDAS|PRIMARK|MANGO|PULL ?& ?BEAR|BERSHKA)", "Clothing"),
    (r"^(SEPHORA|L.?OCCITANE)", "Health & pharmacy"),
    (r"^העברה בBIT|^PAYBOX|^פייבוקס", "Bit transfers"),
    (r"^Wolt|תן ביס|^10BIS", "Food delivery"),
    (r"^(Spotify|Netflix|HBO Max|Disney\+|Apple|Amazon Prime|Google|Airalo)", "Subscriptions & digital"),
    (r"^Steam", "Gaming"),
    (r"^(Amazon|Temu|iHerb|Global-e|AliExpress)$|^(Amazon|Temu|iHerb|Global-e|AliExpress) ", "Online shopping"),
    (r"^(Lime scooters|Gett)", "Transport & car"),
    (r"^(Airbnb|Booking\.com)", "Travel"),
    (r"^(EL AL|ELAL|ISRAIR|ARKIA|WIZZ|RYANAIR|EASYJET)|אל על|ישראייר|ארקיע", "Travel"),
    (r"^IKEA$", "Home & furniture"),
    (r"איתוראן|פוינטר", "Transport & car"),   # car tracking; the bank files it under building/renovation
    (r"ועדי בתים", "Bills & utilities"),      # house committee (vaad bait)
    (r"^ר\.?נהיגה|מ\.תחבורה", "Transport & car"),
    (r"^דמי כרטיס", "Bills & utilities"),
    (r"^(פז|דלק|סונול|דור אלון|TEN)(\s|$)", "Transport & car"),
    (r"מקדונלדס|דיילי קפה|ארומה|קפה קפה|לנדוור|גרג", "Restaurants & cafés"),
    (r"^(שופרסל|רמי לוי|ויקטורי|יוחננוף|טיב טעם|אושר עד|AM:PM)|מאפיית", "Groceries"),
    (r"חניון|פנגו|סלופארק", "Transport & car"),
    (r"צומת ספרים|סטימצקי|^רב חן|יס פלאנט|סינמה סיטי", "Leisure & culture"),
    (r"מוצרי חשמל|^KSP$", "Home & furniture"),
]

BANK_CATEGORY: dict[str, str] = {
    # Hebrew bank categories (some cards)
    "מכולת/סופר": "Groceries", "מעדניות": "Groceries",
    "מסעדות/קפה": "Restaurants & cafés",
    "פארמה": "Health & pharmacy", "שרות רפואי": "Health & pharmacy",
    "כלי בית": "Home & furniture", "רהיטים": "Home & furniture", "בניה/שיפוץ": "Home & furniture",
    "משתלות": "Home & furniture", "מוצרי חשמל": "Home & furniture", "מחשבים": "Home & furniture",
    "צעצועים": "Kids & baby",
    "נופש ותיור": "Travel",
    "דלק": "Transport & car", "שירותי רכב": "Transport & car", "תחבורה": "Transport & car",
    "תש' רשויות": "Bills & utilities", "תקשורת": "Bills & utilities",
    "ביטוח": "Insurance",
    "פנאי/ספורט": "Leisure & culture", "תרבות": "Leisure & culture",
    "ספרים/דיסק": "Leisure & culture", "עיתון/דפוס": "Leisure & culture",
    # MCC descriptions (other cards)
    "GROCERIES/SUPERMARKT": "Groceries", "DAIRY PRODUCTS STORE": "Groceries",
    "BAKERIES": "Groceries", "MISCELLANEOUS FOOD": "Groceries", "CANDY/NUT & CONFECT": "Groceries",
    "BEER,WINE & LIQUOR": "Groceries", "CIGAR STORES & STAND": "Groceries",
    "RESTAURANTS,EATERIES": "Restaurants & cafés", "FAST FOOD RESTAURANT": "Restaurants & cafés",
    "DRINKING PLACES,BARS": "Restaurants & cafés",
    "DRUG STORES,PHARMACY": "Health & pharmacy", "MED./HEALTH PRACT.": "Health & pharmacy",
    "DOCTORS": "Health & pharmacy", "MEDICAL/DENTAL LABS.": "Health & pharmacy",
    "OPTOMETRISTS": "Health & pharmacy", "COSMETIC STORES": "Health & pharmacy",
    "HOUSEHOLD APPL.STORE": "Home & furniture", "FURNITURE,EQUIPMENT": "Home & furniture",
    "SEWING/NEEDLEWORK": "Home & furniture",
    "CHILDREN'S WEAR STRS": "Kids & baby", "HOBBY,TOY & GAME SHP": "Kids & baby",
    "FAMILY CLOTHING STRS": "Clothing", "WOMEN'S STORES": "Clothing",
    "MEN'S & WOMEN'S STRS": "Clothing", "MISCELLANEOUS APPARL": "Clothing",
    "TRAVEL AGENCIES": "Travel", "HOTELS,MOTELS,RESORT": "Travel",
    "TOURIST ATTRACTIONS": "Leisure & culture", "MEMBERSHIP CLUBS": "Leisure & culture",
    "BOOK STORES": "Leisure & culture", "STATIONERY STORES": "Leisure & culture",
    "AUTO PARKING LOTS": "Transport & car", "SERVICE STATIONS": "Transport & car",
    "AUTO (USED) DEALERS": "Transport & car",
    "SERVICES - ELECTRIC UTILITIES": "Bills & utilities", "GOVERNMENT SERVICES": "Bills & utilities",
    "DIGITAL GOODS MULTI CATEGORY": "Subscriptions & digital",
    "DEPARTMENT STORES": "Online shopping", "VARIETY STORES": "Other",
    "MANUAL CASH": "Bills & utilities",
}

# Merchants that bill a subscription even when the amount varies (several plans).
SUBSCRIPTION_MERCHANTS = r"^(Spotify|Netflix|HBO Max|Disney\+|Apple|Amazon Prime|Google)"
