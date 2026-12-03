"""Text helpers: tokenizing, stemming, canonical colour/size/stock/price (used at ingest AND query time)."""
import re

STOP = set("""a an the is are was were be do does did you your yours i me my mine we us our to of for in on at with and or
please show tell give any koi bhi hai hain ho hota hoti hote kya kitna kitne kitni ka ki ke se ye yeh woh wo mein me
mujhe mera meri chahiye chahie dikha dikhao do de dena bhai yaar yar batao bata na ek aur liye mast achha accha acha
sell sells have has there can could would should get want need looking look find it its them these those this that
how much many what whats what's which who when where if so also just only aur toh to bas hi koi thoda thodi
lena le lo dekho dekhna kuch kuchh app aap apke apka hamare humare hum tum tumhare ji sir madam hello hi hey
under below above over upto within max maximum min minimum budget tak andar neeche upar se kam zyada less more than
chal chalo fir phir theek thik bol bolo wahi wahin matlab haan han fine okay hmm dikhado dikhade waise ab abhi
chize chiz cheeze cheezein apne apna apni aapke apka catalogue catalog inventory store out sold bechte bechta bechti milta milti milte rakhte rakhta rakhti rs inr rupees rupee rupaye k size sz uk ind number no not nahi nahin without forget actually""".split())

DEVA = {   # Devanagari Hindi -> Roman Hinglish (applied before everything else; nukta stripped first)
    "जूते": "joote", "जूता": "joote", "जुते": "joote", "जूतों": "joote", "चप्पल": "chappal", "चप्पलें": "chappal", "घड़ी": "ghadi", "घडी": "ghadi",
    "कपड़े": "kapde", "कपडे": "kapde", "बैग": "bag", "बैकपैक": "backpack", "हेडफोन": "headphones", "ईयरफोन": "earphones", "इयरफोन": "earphones",
    "इयरबड्स": "earbuds", "चश्मा": "chashma", "बोतल": "bottle", "कुर्ता": "kurta", "कुर्ती": "kurti", "शर्ट": "shirt", "कमीज": "shirt", "जींस": "jeans",
    "टी-शर्ट": "tshirt", "टीशर्ट": "tshirt", "पावरबैंक": "powerbank", "पावर बैंक": "power bank", "फोन केस": "phone case", "कवर": "case",
    "नीला": "blue", "नीले": "blue", "नीली": "blue", "काला": "black", "काले": "black", "काली": "black", "लाल": "red", "सफेद": "white", "सफ़ेद": "white",
    "हरा": "green", "हरे": "green", "हरी": "green", "पीला": "yellow", "पीले": "yellow", "गुलाबी": "pink", "भूरा": "brown", "भूरे": "brown", "ग्रे": "grey",
    "रिटर्न": "return", "रिफंड": "refund", "वापसी": "wapas", "डिलीवरी": "delivery", "डिलिवरी": "delivery", "शिपिंग": "shipping", "वारंटी": "warranty",
    "गारंटी": "guarantee", "पॉलिसी": "policy", "पालिसी": "policy", "एक्सचेंज": "exchange", "कैंसिल": "cancel", "कीमत": "price", "दाम": "price",
    "कितने": "kitne", "कितना": "kitna", "कितनी": "kitni", "तक": "tak", "अंदर": "andar", "सस्ता": "sasta", "सस्ती": "sasti", "हल्का": "halka",
    "हल्की": "halki", "बारिश": "barish", "मानसून": "monsoon", "ऑर्डर": "order", "आर्डर": "order", "ट्रैक": "track", "कॉटन": "cotton", "लेदर": "leather",
    "साइज": "size", "रुपये": "rs", "रुपए": "rs", "रुपया": "rs", "हजार": "hazaar", "स्टॉक": "stock", "उपलब्ध": "available",
    "क्या": "kya", "है": "hai", "हैं": "hain", "में": "mein", "का": "ka", "की": "ki", "के": "ke", "मुझे": "mujhe", "चाहिए": "chahiye", "दिखाओ": "dikhao",
    "दिखा": "dikha", "बताओ": "batao", "कब": "kab", "कहाँ": "kahan", "मेरा": "mera", "दिन": "din", "और": "aur", "या": "ya", "सौ": "sau", "एक": "ek", "दो": "do", "तीन": "teen", "चार": "char", "पांच": "paanch", "पाँच": "paanch", "छह": "chhe", "सात": "saat", "आठ": "aath", "नौ": "nau", "दस": "das", "डेढ़": "dedh", "ढाई": "dhai",
}
_DEVA_RE = re.compile("|".join(sorted(map(re.escape, DEVA), key=len, reverse=True)))
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

def deva(q: str) -> str:
    if not re.search(r"[\u0900-\u097F]", q): return q
    q = q.replace("\u093c", "").translate(_DIGITS)          # strip nukta, Devanagari digits -> ascii
    return _DEVA_RE.sub(lambda m: f" {DEVA[m.group(0)]} ", q)

def norm(q: str) -> str:
    q = deva(q).lower().replace("₹", " rs ").replace("rs.", " rs ")
    q = re.sub(r"(?<=\d),(?=\d{3})", "", q)
    q = re.sub(r"\bdedh\s+(?:hazaar|hazar)\b", "1500", q); q = re.sub(r"\bdhai\s+(?:hazaar|hazar)\b", "2500", q)
    W = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10}
    q = re.sub(r"\b(ek|do|teen|ch[ao]+r|paanch|panch|chhe|chah|saat|aath|nau)\s+sau\b", lambda m: str(W.get(m.group(1), W.get(m.group(1).replace("aa", "a"), 4)) * 100), q)
    q = re.sub(r"\b(ek|do|teen|ch[ao]+r|paanch|panch|chhe|chah|saat|aath|nau|das)\s+(?:hazaar|hazar)\b", lambda m: str(W.get(m.group(1), 4) * 1000), q)
    q = re.sub(r"(\d+(?:\.\d+)?)\s*(?:hazaar|hazar|thousand)\b", lambda m: str(int(float(m.group(1)) * 1000)), q)
    return q

def tokens(q: str):
    return re.findall(r"[a-z0-9#']+", q.lower().replace("'", ""))

def stem(w: str) -> str:
    w = w.lower()
    if len(w) > 4 and w.endswith("ies"): return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("shes", "ches", "xes", "sses")): return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"): return w[:-1]
    return w

COLORS = {
    "blue": ["blue", "navy", "cobalt", "royal blue", "neela", "nila", "#000080", "sky blue", "teal"],
    "black": ["black", "kala", "kaala", "jet black"], "white": ["white", "safed", "ivory", "off white"],
    "red": ["red", "maroon", "laal", "lal", "burgundy"], "green": ["green", "olive", "hara", "mint"],
    "grey": ["grey", "gray", "charcoal", "silver", "bhura"], "yellow": ["yellow", "peela", "mustard"],
    "pink": ["pink", "gulabi", "magenta"], "brown": ["brown", "tan", "khaki", "coffee"],
    "orange": ["orange", "naranji"], "purple": ["purple", "violet", "lavender", "jamuni"],
    "beige": ["beige", "cream", "nude"],
}
COLOR_WORDS = {w for al in COLORS.values() for a in al for w in tokens(a)}

def canon_color(*texts):
    t = " " + " ".join(str(x) for x in texts if x).lower() + " "
    return sorted({c for c, al in COLORS.items() if any(re.search(rf"(?<![\w#]){re.escape(a)}(?![\w])", t) for a in al)})

SIZE_RE = re.compile(r"\b(xxxl|xxl|xl|xs|xxs|s|m|l|\d{1,2}(?:\.5)?)\b")
def canon_size(raw):
    r = str(raw).lower()
    if "free" in r: return "free"
    r = re.sub(r"\b(uk|ind|india|us|eu|size|sz)\b", " ", r)
    m = SIZE_RE.search(r)
    return m.group(1) if m else None

def canon_sizes(raw):
    out = []
    for part in re.split(r"[,/|;]", str(raw)):
        s = canon_size(part)
        if s and s not in out: out.append(s)
    return out

def canon_stock(raw):
    t = str(raw).strip().lower()
    if t in ("", "none", "nan", "null"): return None
    if re.search(r"out.?of.?stock|sold|unavail|n/?a\b|^0$|^no$|^false$", t): return False
    if re.search(r"in.?stock|avail|^[1-9]\d*$|^yes$|^true$|limited|few left", t): return True
    return None

def canon_price(raw):
    if isinstance(raw, (int, float)): return float(raw)
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(k)?\b", str(raw).lower().replace("rs.", "").replace("₹", ""))
    if not m: return None
    v = float(m.group(1).replace(",", ""))
    return v * 1000 if m.group(2) else v

def fmt_price(p):
    return f"₹{p:,.0f}" if abs(p - round(p)) < 1e-9 else f"₹{p:,.2f}"
