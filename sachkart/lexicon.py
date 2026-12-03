"""Small hand-written Hinglish lexicon (category/need words only). Check the catalogue `category` column first."""
# word -> extra search terms (category synonyms)
CATEGORY_WORDS = {
    "joote": ["shoes"], "joota": ["shoes"], "jute": ["shoes"], "juta": ["shoes"], "shoe": ["shoes"], "sneakers": ["shoes", "sneaker"],
    "sneaker": ["shoes", "sneaker"], "chappal": ["sandals"], "chappals": ["sandals"], "sandal": ["sandals"], "slippers": ["sandals"],
    "kapde": ["shirts"], "kapda": ["shirts"], "shirt": ["shirts"], "kameez": ["shirts"], "tee": ["t", "shirts"], "tshirt": ["t", "shirts"], "tshirts": ["t", "shirts"],
    "ghadi": ["watches"], "watch": ["watches"], "ghadiyan": ["watches"], "kurti": ["kurtas"], "kurta": ["kurtas"],
    "earphones": ["headphones"], "earphone": ["headphones"], "earbuds": ["headphones"], "headphone": ["headphones"],
    "bag": ["backpacks"], "baag": ["backpacks"], "bagpack": ["backpacks"], "chashma": ["sunglasses"], "goggles": ["sunglasses"],
    "bottle": ["water", "bottles"], "powerbank": ["power", "banks"], "jean": ["jeans"], "pant": ["jeans"], "pants": ["jeans"],
}
# need word -> BM25 expansion terms (rank only, never refuse)
NEEDS = {
    "halka": ["lightweight", "light"], "halki": ["lightweight", "light"], "light": ["lightweight", "light"], "lightweight": ["lightweight"],
    "monsoon": ["waterproof", "rubber", "water"], "barish": ["waterproof", "rubber", "water"], "baarish": ["waterproof", "rubber", "water"],
    "rain": ["waterproof", "rubber", "water"], "waterproof": ["waterproof", "water"],
    "summer": ["cotton", "breathable"], "garmi": ["cotton", "breathable"], "garmiyon": ["cotton", "breathable"],
    "jog": ["running", "jogs", "cushioned"], "jogging": ["running", "jogs", "cushioned"], "running": ["running"], "gym": ["running", "lightweight"],
    "morning": [], "comfortable": ["comfort", "cushioned", "soft"], "comfy": ["comfort", "cushioned", "soft"], "aaramdayak": ["comfort", "soft"],
    "breathable": ["breathable"], "durable": ["durable"], "office": ["formal"], "party": ["festive"], "shaadi": ["festive"], "festive": ["festive"],
}
TYPOS = {"soul": "sole", "sol": "sole", "soal": "sole", "sool": "sole", "jeens": "jeans", "shooz": "shoes", "shose": "shoes"}   # common Hinglish/phone-keyboard slips
NEEDS.update({"bhari": ["thick", "heavy", "cushioned"], "bhaari": ["thick", "heavy", "cushioned"], "heavy": ["thick", "heavy"], "mota": ["thick", "heavy"], "moti": ["thick", "heavy"],
              "thick": ["thick"], "chunky": ["chunky", "thick"], "grip": ["grip"], "gripper": ["grip"]})
CHEAP = {"sasta", "sasti", "cheap", "cheapest", "affordable", "kifayati", "lowest"}
PRICEY = {"expensive", "costliest", "mehenga", "mehnga", "mahanga", "mehengi", "priciest"}
# words that may appear in a "what do you sell / which items are available / how many" question and nothing else
OVERVIEW_WORDS = set("""catalogue catalog catalouge inventory store shop dukan dukaan items item products product chizein cheezein chiz cheez saman samaan maal
sab sabhi saare saari all everything anything list show dikhao dikha dikhana batao bata bataiye konse kaunse kaun kon konsi konsa kaunsi kya kyaa kyon what which whats
types type kinds kind categories category sections section range collection available availability milta milte milti milega milti hai hain sell sells selling offer offers bechte bechta
rakhte rakhta stock full complete puri poori pura whole entire total count kitne kitna kitni how many much you your aap apke aapke apki hamare humare me mein do have has there are is
the a an of in at on for to and or tell give see know get want need please yaar bhai ji sir me hi bhi toh to ye yeh""".split())
BEST = {"best", "top", "rated", "popular", "behtareen", "badhiya", "acchi"}
POLICY_WORDS = {
    "return": "returns", "returns": "returns", "refund": "returns", "wapas": "returns", "vapas": "returns", "returnable": "returns",
    "exchange": "exchanges", "replace": "exchanges", "replacement": "exchanges", "badalna": "exchanges",
    "shipping": "shipping", "delivery": "shipping", "deliver": "shipping", "dispatch": "shipping", "cod": "shipping", "courier": "shipping",
    "warranty": "warranty", "guarantee": "warranty", "repair": "warranty",
    "cancel": "cancellation", "cancellation": "cancellation", "policy": "policy",
}
SCOPE_OUT = r"(track(ing)?\b.*\border|\border\b.*(status|track|kab|where|history|number)|mera order|my order|order (kab|status|history|id)|order ka status|\blogin\b|\bsign ?up\b|my account|mera account|\bpassword\b|\botp\b|\bpay(ment)? (kaise|karna|karun|link|failed)|how (do i|to) pay|upi|credit card|emi\b|apply coupon|\bcoupon\b|promo code|return request|refund status|cancel my order|place (an )?order|order kar)"
GREETING = r"^\s*(hi+|hello+|hey+|namaste|hola|thanks?|thank you|shukriya|dhanyavaad|ok(ay)?|bye)\W*$"
ASK_PRICE = r"\b(price|cost|kitne ka|kitna|kitni|daam|rate|kimat|qeemat|how much|mrp)\b"
ASK_STOCK = r"\b(stock|available|availability|milega|mil jayega|in stock|stock mein)\b"
ASK_RATING = r"\b(rating|ratings|review|reviews|kaisa hai|kaisi hai|how good)\b"
DISCOVERY = r"\b(show|dikha|dikhao|dikhana|suggest|options|option|recommend|dhundh|find|best|list|under|below|tak|within|budget|sasta|cheap|kuch|any|koi|looking|chahiye|need|want|top)\b"
ABSENT_HINTS = {"iphone", "iphones", "macbook", "ipad", "airpods", "ps5", "playstation", "xbox", "samsung", "galaxy", "pixel", "oneplus",
                "nike", "adidas", "puma", "reebok", "levis", "tv", "television", "fridge", "refrigerator", "laptop", "camera", "speaker", "speakers", "mouse", "keyboard", "tablet", "monitor", "printer",
                "toaster", "mixer", "grinder", "sofa", "mattress", "perfume", "lipstick"}  # only used if NOT in vocab

STRICT = {"waterproof": ["waterproof"], "lightweight": ["lightweight", "light"], "bhari": ["thick", "heavy", "chunky"], "bhaari": ["thick", "heavy", "chunky"],
          "heavy": ["thick", "heavy", "chunky"], "mota": ["thick", "heavy", "chunky"], "moti": ["thick", "heavy", "chunky"], "thick": ["thick"], "chunky": ["chunky", "thick"]}   # evidence check for needs

# ---- conversational / filler handling (rules first, LLM only when still unsure)
FILLER = set("""tu tum tumhe tera tere teri krega karega karoge karega kya kaun kaise kyun kyu kar karna krna karo kare karke liya liye hua hui hue gaya gayi
toh to hai hain tha thi the ho hojayega hoga hogi sakta sakte sakti range ki ka ke ko bata batao bataiye dikha dikhao wale wala wali pehele pehle phir
bara bada badi mat bas yaar bhai ji abhi use istemal bol bolo samjha samajh""".split())
ABOUT = r"(^|\b)(tu|tum|aap|app|who are you|what are you|what can you do|tu kya|tum kya|aap kya|kya (kar|kr)(ta|te|ti)? (hai|ho)|kya (kar|kr) (sakta|sakte|skta|sakti)|kaun hai|kaun ho|tera naam|aapka naam|your name|help|madad|kya (kar|kr)(ega|oge|enge)|kaam kya)\b.*(kya|kaun|who|what|naam|name|help|krega|karega|karte|karta|kr sakta|kar sakta|can you do)"
USED = r"\b(use|used|istemal|istamal|pehen|pehna|worn|wear|khol|khola|opened|tag (hata|hat|nikal)|box (nahi|phek|fek)|kharab|damaged|tut|toot|phat|dhul|washed|gandha|dirty)\b"
TYPOS.update({"halke": "halka", "halkee": "halka", "halkaa": "halka", "bhaari": "bhari", "nile": "neela", "neele": "neela", "krna": "karna", "krega": "karega", "pehele": "pehle"})
