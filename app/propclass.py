"""NYS ORPTS property class codes (common ones) for readable output."""
GROUPS = {"1": "Agricultural", "2": "Residential", "3": "Vacant land", "4": "Commercial",
          "5": "Recreation & entertainment", "6": "Community services", "7": "Industrial",
          "8": "Public services", "9": "Wild, forested, conservation lands & parks"}
CODES = {
    "210": "One family year-round residence", "220": "Two family year-round residence",
    "230": "Three family year-round residence", "240": "Rural residence with acreage",
    "260": "Seasonal residences", "270": "Mobile home", "280": "Multiple residences",
    "311": "Residential vacant land", "312": "Vacant land w/ minor improvement",
    "314": "Rural vacant land <10 acres", "322": "Rural vacant >10 acres",
    "411": "Apartments", "414": "Hotel", "415": "Motel", "416": "Mobile home park",
    "418": "Inns, lodges", "421": "Restaurant", "422": "Diners / luncheonettes",
    "425": "Bar", "426": "Fast food", "431": "Auto dealership", "432": "Gas station",
    "433": "Auto body / repair", "438": "Parking lot", "449": "Other storage",
    "451": "Regional shopping center", "452": "Area shopping center", "453": "Large retail outlet",
    "461": "Bank", "464": "Office building", "465": "Professional building",
    "471": "Funeral home", "472": "Dog kennel / vet", "481": "Attached row bldg",
    "482": "Detached row bldg", "483": "Converted residence", "484": "One-story small structure",
    "485": "One-story multi-use", "486": "Mini-mart", "520": "Camps, cottages",
    "590": "Park", "612": "School", "613": "College / university", "620": "Religious",
    "630": "Welfare", "631": "Charitable", "632": "Home for aged", "633": "Orphanage / group home",
    "640": "Health", "641": "Hospital", "642": "Health facility (nursing home etc.)",
    "651": "Highway garage", "652": "Government building", "662": "Police / fire",
    "681": "Cultural", "682": "Recreation facility", "710": "Manufacturing",
    "822": "Water supply", "831": "Telephone", "833": "Electric & gas", "963": "State forest",
}


def describe(code: str | None):
    if not code:
        return None
    code = str(code).strip()
    if code in CODES:
        return CODES[code]
    g = GROUPS.get(code[:1])
    return g
