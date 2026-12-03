"""Generate a SYNTHETIC 5,000-product catalogue + policy for local dev/eval/Vercel demo.
Swap with the real files in data/ (adapter.py handles schema). Includes deliberate traps and dirty values."""
import json, random, sys
from pathlib import Path
R = random.Random(7)
out = Path(sys.argv[1] if len(sys.argv) > 1 else "data"); out.mkdir(exist_ok=True)
BR = ["Urbano", "Stride", "Kaveri", "Zephyr", "Bharat", "Nova", "Aero", "Lotus", "Pace", "Monsoon Co", "Vayu", "Tara", "Rangeela", "Orbit", "Himalaya"]
CL = [("blue", ["Blue", "Navy Blue", "Cobalt", "#000080"]), ("black", ["Black", "Jet Black"]), ("white", ["White", "Off White"]),
      ("red", ["Red", "Maroon"]), ("green", ["Green", "Olive"]), ("grey", ["Grey", "Charcoal"]), ("brown", ["Brown", "Tan"]), ("yellow", ["Yellow"])]
SH = ["UK 6", "UK 7", "UK 8", "UK 9", "UK 10", "UK 11"]; CS = ["S", "M", "L", "XL", "XXL"]
# category, noun templates, price range, sizes, materials, feature phrases
CATS = [
 ("Running Shoes", ["Running Shoe", "Jogging Sneaker", "Athletic Shoe", "Trainer"], (799, 4999), SH, ["Mesh", "Synthetic", "Rubber"],
  ["lightweight breathable mesh upper", "cushioned sole for morning jogs", "water-resistant coating", "non-slip rubber outsole", "shock absorbing EVA midsole"]),
 ("Casual Shoes", ["Casual Sneaker", "Canvas Shoe", "Loafer"], (599, 3499), SH, ["Canvas", "Leather", "Synthetic"],
  ["everyday comfort", "soft cushioned insole", "easy slip-on design", "durable stitched sole"]),
 ("Formal Shoes", ["Formal Oxford", "Derby Shoe", "Formal Slip-on"], (999, 5999), SH, ["Leather", "Synthetic"],
  ["genuine leather finish", "polished look for office", "padded collar", "anti-skid sole"]),
 ("Sandals", ["Sandal", "Chappal", "Slider", "Flip Flop"], (199, 1799), SH, ["Rubber", "Foam", "Leather"],
  ["waterproof rubber build", "quick dry straps", "ideal for monsoon", "contoured footbed"]),
 ("Shirts", ["Shirt", "Casual Shirt", "Formal Shirt", "Checked Shirt"], (399, 2499), CS, ["Cotton", "Polyester", "Linen", "Cotton Blend"],
  ["breathable fabric", "regular fit", "wrinkle resistant", "ideal for summer", "machine washable"]),
 ("T-Shirts", ["T-Shirt", "Polo T-Shirt", "Graphic Tee", "Round Neck Tee"], (199, 1299), CS, ["Cotton", "Polyester", "Cotton Blend"],
  ["soft cotton feel", "lightweight everyday wear", "pre-shrunk fabric", "sweat absorbent"]),
 ("Kurtas", ["Kurta", "Cotton Kurta", "Festive Kurta"], (499, 3499), CS, ["Cotton", "Silk", "Linen", "Rayon"],
  ["festive ethnic look", "comfortable straight fit", "soft breathable fabric"]),
 ("Jeans", ["Slim Fit Jeans", "Straight Jeans", "Stretch Jeans"], (699, 3299), ["28", "30", "32", "34", "36"], ["Denim"],
  ["stretchable comfort", "five pocket styling", "mid rise waist"]),
 ("Watches", ["Analog Watch", "Digital Watch", "Chronograph Watch", "Smartwatch"], (499, 9999), [], ["Steel", "Silicone", "Leather"],
  ["water resistant up to 30m", "not suitable for swimming", "scratch resistant glass", "long battery life", "backlit display"]),
 ("Headphones", ["Wireless Headphones", "Bluetooth Earbuds", "Over-ear Headphones", "Neckband"], (399, 7999), [], ["Plastic", "Silicone"],
  ["deep bass", "up to 20 hours playback", "built-in microphone", "fast charging"]),
 ("Backpacks", ["Backpack", "Laptop Backpack", "Travel Backpack", "School Bag"], (499, 3999), [], ["Nylon", "Polyester", "Canvas"],
  ["water resistant fabric", "padded shoulder straps", "multiple compartments", "fits 15 inch laptop"]),
 ("Power Banks", ["Power Bank 10000mAh", "Power Bank 20000mAh", "Slim Power Bank"], (699, 2999), [], ["Plastic"],
  ["fast charging", "dual USB output", "LED indicator"]),
 ("Phone Cases", ["Silicone Phone Case", "Armor Phone Case", "Clear Phone Case"], (149, 799), [], ["Silicone", "Plastic"],
  ["shock proof corners", "fits most Android smartphones", "slim grip"]),
 ("Water Bottles", ["Steel Water Bottle", "Insulated Bottle", "Sipper Bottle"], (199, 1499), [], ["Steel", "Plastic"],
  ["keeps drinks cold for 12 hours", "leak proof lid", "BPA free"]),
 ("Sunglasses", ["Aviator Sunglasses", "Wayfarer Sunglasses", "Sports Sunglasses"], (299, 2499), [], ["Plastic", "Steel"],
  ["UV400 protection", "lightweight frame", "polarized lenses"]),
]
W = [("Shirts", 14), ("T-Shirts", 14)]
prods, pid = [], 1000
def add(cat, noun, brand, color_canon, color_raw, price, size, mat, feats, stock, rating, rc):
    global pid; pid += 1
    title = f"{brand} {color_canon.title() if R.random() < .7 else color_raw} {noun}"
    desc = f"{title}. " + ". ".join(f.capitalize() for f in feats) + "."
    if size: desc += f" Sizes: {', '.join(size)}."
    attrs = {"brand": brand, "colour": color_raw, "material": mat}
    if size: attrs["size"] = ", ".join(size)
    prods.append({"product_id": f"P{pid}", "title": title, "description": desc, "attributes": attrs, "price": price,
                  "stock_status": stock, "category": cat, "rating": rating, "rating_count": rc})
n = 0
while len(prods) < 4985:
    cat, nouns, (lo, hi), sizes, mats, feats = R.choice(CATS)
    cc, raws = R.choice(CL); raw = R.choice(raws)
    price = int(R.uniform(lo, hi) // 10 * 10 + R.choice([9, 9, 0, 0, 49]))
    sz = R.sample(sizes, k=min(len(sizes), R.randint(2, 5))) if sizes else []
    add(cat, R.choice(nouns), R.choice(BR), cc, raw, price, sz, R.choice(mats), R.sample(feats, k=min(len(feats), R.randint(2, 3))),
        R.choices(["In Stock", "Out of Stock", "In Stock", "Limited Stock"], [6, 1, 3, 1])[0], round(R.uniform(3.0, 4.9), 1), R.randint(3, 2400))
# deliberate traps: three blue running shoes whose titles differ (RT-03 trap) + extra messy rows
for brand, noun, raw, price in [("Stride", "Blue Running Shoe", "Blue", 1499), ("Aero", "Navy Jogging Sneaker", "Navy Blue", 1899), ("Pace", "Cobalt Athletic Shoe", "Cobalt", 2100)]:
    pid += 1
    prods.append({"product_id": f"P{pid}", "title": f"{brand} {noun}", "description": f"{brand} {noun}. Lightweight breathable mesh upper. Cushioned sole for morning jogs. Sizes: UK 7, UK 8, UK 9.",
                  "attributes": {"brand": brand, "colour": raw, "material": "Mesh", "size": "UK 7, UK 8, UK 9"}, "price": price, "stock_status": "In Stock",
                  "category": "Running Shoes", "rating": 4.2, "rating_count": 310})
for i in range(12):   # dirty rows: colour only in description, odd size, missing rating
    pid += 1
    prods.append({"product_id": f"P{pid}", "title": f"Kaveri Plain Cotton Shirt {i}", "description": "Pure cotton shirt in blue. Regular fit. Size: Free Size.",
                  "attributes": "brand: Kaveri; material: Cotton", "price": f"Rs. {499 + i * 20}", "stock_status": "in stock", "category": "Shirts", "rating": "", "rating_count": ""})
R.shuffle(prods)
json.dump(prods, open(out / "catalogue.json", "w"), indent=0)
(out / "policy.txt").write_text("""STORE POLICY

RETURNS
Most products can be returned within 7 days of delivery if they are unused and in original packaging. Innerwear, socks and personal care items cannot be returned. Footwear must be returned with the original box. Refunds are issued to the original payment method within 5 to 7 working days after the item passes inspection.

EXCHANGES
Size exchanges are allowed within 10 days of delivery, subject to stock availability. Exchange is not available for watches and electronics.

SHIPPING
Standard delivery takes 3 to 6 working days. Orders above ₹999 ship free; a shipping fee of ₹49 applies to orders below ₹999. Cash on delivery is available for orders up to ₹5000. Remote pin codes may take up to 10 working days.

WARRANTY
Electronics such as headphones, power banks and smartwatches carry a 12 month manufacturer warranty against defects. The warranty does not cover physical damage, water damage or unauthorised repairs. Watches carry a 6 month warranty on the movement only.

CANCELLATION
Orders can be cancelled before dispatch at no charge. Once an order is dispatched it cannot be cancelled but may be returned under the Returns policy.
""")
print(len(prods), "products ->", out)
