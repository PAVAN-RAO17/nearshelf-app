import base64
import datetime as dt
import io
import json
import os
import re
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8000"))

CATEGORY_BENCHMARKS = {
    "Dairy": {"margin": 10, "co2_per_kg": 3.2, "weight_g": 500, "sensitivity": 1.25},
    "Bakery": {"margin": 18, "co2_per_kg": 1.4, "weight_g": 400, "sensitivity": 1.2},
    "Fresh": {"margin": 16, "co2_per_kg": 1.6, "weight_g": 800, "sensitivity": 1.25},
    "Pharmacy": {"margin": 22, "co2_per_kg": 2.1, "weight_g": 60, "sensitivity": 1.0},
    "Snacks": {"margin": 20, "co2_per_kg": 2.4, "weight_g": 350, "sensitivity": 0.85},
    "Staples": {"margin": 11, "co2_per_kg": 1.3, "weight_g": 1000, "sensitivity": 0.8},
}

COMBO_PAIRINGS = {
    "paneer": ("Amul Taaza 1L Milk", 56, "Buy 1L Milk + Get Near-Expiry Paneer"),
    "milk": ("Britannia Marie Gold (250g)", 35, "Buy Marie Gold + Get Toned Milk"),
    "bread": ("Amul Pasteurised Butter (100g)", 60, "Buy Amul Butter + Get Brown Bread"),
    "curd": ("Aashirvaad Chakki Atta (1kg)", 62, "Buy 1kg Atta + Get Classic Curd"),
    "batter": ("iD Fresh Coconut Chutney (150g)", 35, "Buy Chutney Pack + Get Idli/Dosa Batter"),
    "yogurt": ("Kellogg's Muesli Mini (40g)", 45, "Buy Muesli Mini + Get Greek Yogurt"),
    "digene": ("Bisleri Mineral Water (1L)", 20, "Buy Bisleri 1L + Get Digene Mint Gel"),
    "dolo": ("Electral ORS Sachet (21.8g)", 22, "Buy ORS Sachet + Get Dolo-650 Strip"),
}

SIMULATED_SCANS = [
    {"name": "Amul Masti Spiced Buttermilk (200ml)", "brand": "Amul", "batchId": "AMB-7204", "qty": 12, "mrp": 15, "days": 2, "category": "Dairy"},
    {"name": "Crocin Advance 500mg (15 Tabs)", "brand": "Haleon", "batchId": "CRC-5519", "qty": 16, "mrp": 32, "days": 5, "category": "Pharmacy"},
    {"name": "Harvest Gold 100% Atta Bread (400g)", "brand": "Harvest Gold", "batchId": "HGB-1928", "qty": 8, "mrp": 55, "days": 1, "category": "Bakery"},
    {"name": "Nandini GoodLife Toned Milk (500ml)", "brand": "Nandini", "batchId": "NGL-3480", "qty": 14, "mrp": 30, "days": 4, "category": "Dairy"},
]
_sim_idx = 0


def offset_date_iso(days: int) -> str:
    return (dt.date.today() + dt.timedelta(days=days)).isoformat()


def format_ddmmyyyy(iso_str: str) -> str:
    try:
        return dt.date.fromisoformat(iso_str).strftime("%d/%m/%Y")
    except ValueError:
        return iso_str


def normalize_iso_date(raw: str) -> str:
    s = (raw or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return s
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return offset_date_iso(3)


def days_to_expiry(iso_str: str) -> int:
    try:
        return (dt.date.fromisoformat(iso_str) - dt.date.today()).days
    except ValueError:
        return 7


def infer_category(name: str) -> str:
    low = name.lower()
    if re.search(r"milk|paneer|curd|dahi|yogurt|butter|buttermilk|cheese", low):
        return "Dairy"
    if re.search(r"bread|bun|cake|rusk|biscuit|pav", low):
        return "Bakery"
    if re.search(r"tab|cap|syrup|gel|ors|dolo|crocin|digene|paracetamol|med", low):
        return "Pharmacy"
    if re.search(r"batter|idli|dosa|salad|sprout|chutney", low):
        return "Fresh"
    if re.search(r"bhujia|chips|namkeen|sev|snack", low):
        return "Snacks"
    return "Staples"


def create_initial_state() -> dict:
    batches = [
        {"id": "batch-1", "name": "Amul Taaza Toned Milk (1L)", "brand": "Amul", "batchId": "AML-2612A", "category": "Dairy", "qty": 18, "mrp": 56, "costPrice": 51, "unitWeightGrams": 1030, "co2PerKg": 3.2, "expiryDate": offset_date_iso(1), "dailyVelocity": 6, "shelfLifeDays": 5},
        {"id": "batch-2", "name": "Amul Malai Paneer (200g)", "brand": "Amul", "batchId": "AMP-4410", "category": "Dairy", "qty": 12, "mrp": 90, "costPrice": 78, "unitWeightGrams": 200, "co2PerKg": 6.8, "expiryDate": offset_date_iso(2), "dailyVelocity": 3, "shelfLifeDays": 10},
        {"id": "batch-3", "name": "Britannia 100% Whole Wheat Bread (400g)", "brand": "Britannia", "batchId": "BRB-8812", "category": "Bakery", "qty": 9, "mrp": 55, "costPrice": 46, "unitWeightGrams": 400, "co2PerKg": 1.4, "expiryDate": offset_date_iso(1), "dailyVelocity": 4, "shelfLifeDays": 6},
        {"id": "batch-4", "name": "iD Fresh Idli & Dosa Batter (1kg)", "brand": "iD Fresh", "batchId": "IDF-7721", "category": "Fresh", "qty": 11, "mrp": 95, "costPrice": 79, "unitWeightGrams": 1000, "co2PerKg": 1.6, "expiryDate": offset_date_iso(2), "dailyVelocity": 3, "shelfLifeDays": 7},
        {"id": "batch-5", "name": "Mother Dairy Classic Curd (400g)", "brand": "Mother Dairy", "batchId": "MDC-3091", "category": "Dairy", "qty": 14, "mrp": 40, "costPrice": 35, "unitWeightGrams": 400, "co2PerKg": 3.0, "expiryDate": offset_date_iso(4), "dailyVelocity": 2.5, "shelfLifeDays": 12},
        {"id": "batch-6", "name": "Epigamia Greek Yogurt Strawberry (90g)", "brand": "Epigamia", "batchId": "EPG-1044", "category": "Dairy", "qty": 10, "mrp": 60, "costPrice": 48, "unitWeightGrams": 90, "co2PerKg": 3.1, "expiryDate": offset_date_iso(4), "dailyVelocity": 1.5, "shelfLifeDays": 14},
        {"id": "batch-7", "name": "Digene Antacid Gel Mint (200ml)", "brand": "Abbott", "batchId": "DIG-5520", "category": "Pharmacy", "qty": 8, "mrp": 155, "costPrice": 121, "unitWeightGrams": 240, "co2PerKg": 2.1, "expiryDate": offset_date_iso(5), "dailyVelocity": 1, "shelfLifeDays": 30},
        {"id": "batch-8", "name": "Dolo-650 Paracetamol (15 Tabs)", "brand": "Micro Labs", "batchId": "DL6-9182", "category": "Pharmacy", "qty": 25, "mrp": 34, "costPrice": 26, "unitWeightGrams": 25, "co2PerKg": 2.2, "expiryDate": offset_date_iso(6), "dailyVelocity": 2, "shelfLifeDays": 30},
        {"id": "batch-9", "name": "Electral ORS Powder (21.8g Sachet)", "brand": "FDC", "batchId": "ORS-6123", "category": "Pharmacy", "qty": 30, "mrp": 22, "costPrice": 17, "unitWeightGrams": 22, "co2PerKg": 1.8, "expiryDate": offset_date_iso(11), "dailyVelocity": 2, "shelfLifeDays": 45},
        {"id": "batch-10", "name": "Haldiram's Bhujia Sev (400g)", "brand": "Haldiram's", "batchId": "HLB-4012", "category": "Snacks", "qty": 16, "mrp": 110, "costPrice": 88, "unitWeightGrams": 400, "co2PerKg": 2.4, "expiryDate": offset_date_iso(28), "dailyVelocity": 3, "shelfLifeDays": 90},
        {"id": "batch-11", "name": "Aashirvaad Shudh Chakki Atta (5kg)", "brand": "ITC Aashirvaad", "batchId": "ASH-9901", "category": "Staples", "qty": 10, "mrp": 265, "costPrice": 236, "unitWeightGrams": 5000, "co2PerKg": 1.2, "expiryDate": offset_date_iso(65), "dailyVelocity": 4, "shelfLifeDays": 120},
        {"id": "batch-12", "name": "Tata Sampann Unpolished Toor Dal (1kg)", "brand": "Tata Sampann", "batchId": "TSD-3308", "category": "Staples", "qty": 20, "mrp": 175, "costPrice": 154, "unitWeightGrams": 1000, "co2PerKg": 1.4, "expiryDate": offset_date_iso(90), "dailyVelocity": 5, "shelfLifeDays": 180},
    ]
    return {
        "shopName": "Shree Ganesh Kirana & Meds",
        "moneySaved": 4280,
        "batches": batches,
        "surpriseBags": [{
            "id": "bag-seed-1",
            "title": "Evening Dairy & Bakery Rescue Bag",
            "price": 99,
            "originalValue": 240,
            "items": [
                {"name": "Amul Malai Paneer (200g)", "qty": 1, "mrp": 90},
                {"name": "Britannia 100% Whole Wheat Bread (400g)", "qty": 1, "mrp": 55},
                {"name": "iD Fresh Idli & Dosa Batter (1kg)", "qty": 1, "mrp": 95},
            ],
            "createdAt": offset_date_iso(0),
            "status": "active",
        }],
        "donations": [
            {
                "id": "don-seed-1",
                "ngoName": "Robin Hood Army",
                "ngoArea": "Indiranagar Chapter",
                "items": [
                    {"name": "Amul Taaza Toned Milk (1L)", "qty": 4, "mrp": 56},
                    {"name": "Britannia 100% Whole Wheat Bread (400g)", "qty": 3, "mrp": 55},
                ],
                "totalValue": 389,
                "totalUnits": 7,
                "totalCo2Kg": 14.9,
                "pickupPin": "4829",
                "createdAt": offset_date_iso(0),
                "status": "pending_pickup",
            },
            {
                "id": "don-seed-0",
                "ngoName": "Feeding India (Zomato)",
                "ngoArea": "Koramangala Hub",
                "items": [
                    {"name": "Mother Dairy Classic Curd (400g)", "qty": 10, "mrp": 40},
                    {"name": "iD Fresh Idli & Dosa Batter (1kg)", "qty": 6, "mrp": 95},
                ],
                "totalValue": 970,
                "totalUnits": 16,
                "totalCo2Kg": 21.6,
                "pickupPin": "7315",
                "createdAt": offset_date_iso(-2),
                "status": "completed",
                "completedAt": offset_date_iso(-2),
            },
        ],
    }


def analyze_batch(b: dict) -> dict:
    qty = max(0, int(b.get("qty", 0)))
    days_left = days_to_expiry(b["expiryDate"])
    cat = b.get("category", "Staples")
    bench = CATEGORY_BENCHMARKS.get(cat, CATEGORY_BENCHMARKS["Staples"])
    vel = max(0.5, float(b.get("dailyVelocity", 2)))
    mrp = float(b.get("mrp", 50))
    cost = float(b.get("costPrice", round(mrp * (1 - bench["margin"] / 100))))

    if qty == 0:
        risk = 0
    elif days_left <= 0:
        risk = 100
    else:
        overstock = min(1.6, (qty / vel) / max(0.5, days_left))
        urgency = 62 if days_left <= 1 else 52 if days_left <= 2 else 40 if days_left <= 4 else 28 if days_left <= 7 else 15 if days_left <= 14 else 4
        risk = max(5, min(99, round(urgency + min(42, overstock * 28 * bench["sensitivity"]))))

    unsold = max(0, qty - int(max(0, days_left) * vel))
    loss_cost = round(unsold * cost)
    disc = 45 if days_left <= 1 else 40 if days_left <= 2 else 30 if days_left <= 4 else 25 if unsold > 4 else 20
    disc = min(50, max(20, disc))
    suggested = max(1, round(mrp * (1 - disc / 100)))
    weight_kg = (float(b.get("unitWeightGrams", bench["weight_g"])) * qty) / 1000.0
    co2_risk = round(weight_kg * float(b.get("co2PerKg", bench["co2_per_kg"])), 2)
    reason = (
        f"At {vel:g}/day velocity, ~{unsold} units risk going unsold (₹{loss_cost} wholesale loss)."
        if unsold > 0
        else f"Moves at {vel:g}/day; {disc}% promo secures full margin recovery before {format_ddmmyyyy(b['expiryDate'])}."
    )
    return {
        "daysLeft": days_left,
        "riskScore": risk,
        "projectedUnsoldUnits": unsold,
        "projectedLossAtCost": loss_cost,
        "recommendedDiscountPct": disc,
        "suggestedPrice": suggested,
        "co2AtRiskKg": co2_risk,
        "insightReason": reason,
    }


def analyze_portfolio(state: dict) -> dict:
    batches = state.get("batches", [])
    donations = state.get("donations", [])
    money_saved = float(state.get("moneySaved", 0))
    shop = state.get("shopName", "Shree Ganesh Kirana & Meds")

    batch_metrics = {}
    deals = []
    at_risk_value = 0
    projected_cost_loss = 0

    for b in batches:
        m = analyze_batch(b)
        batch_metrics[b["id"]] = m
        if b["qty"] > 0 and m["daysLeft"] <= 7:
            at_risk_value += int(b["qty"] * b["mrp"])
            projected_cost_loss += m["projectedLossAtCost"]

            pairing = next((v for k, v in COMBO_PAIRINGS.items() if k in b["name"].lower()), None)
            if not pairing and b["category"] == "Pharmacy":
                pairing = ("Bisleri Mineral Water (1L)", 20, f"Buy Bisleri 1L + Get {b['name'].split('(')[0].strip()}")

            use_combo = bool(pairing and (b["category"] in ("Dairy", "Bakery", "Fresh") or m["daysLeft"] <= 5))
            exp_lbl = format_ddmmyyyy(b["expiryDate"])
            short_name = b["name"].split("(")[0].strip()

            if use_combo and pairing:
                staple_name, staple_mrp, pitch = pairing
                orig_mrp = int(b["mrp"] + staple_mrp)
                deal_price = int(staple_mrp + m["suggestedPrice"])
                headline = f"{pitch} at {m['recommendedDiscountPct']}% Off"
                wa = f"🛒 *{shop} — Smart Freshness Combo!*\n✨ *{headline}*\n💰 Combo Price: *₹{deal_price}* (Save ₹{orig_mrp - deal_price}!)\n📦 Stock left: {b['qty']} packs | Best before: {exp_lbl}\n📍 Walk in today or reply *BOOK* to reserve!"
                deal_type = "combo"
            else:
                orig_mrp = int(b["mrp"])
                deal_price = int(m["suggestedPrice"])
                headline = f"{m['recommendedDiscountPct']}% Off {short_name}"
                wa = f"🔥 *{shop} — Flash Shelf Saver!*\n🏷️ *{short_name}*: *₹{deal_price}* only (MRP ₹{orig_mrp} — *{m['recommendedDiscountPct']}% OFF*)\n📦 {b['qty']} units left | Best before: {exp_lbl}\n⚡ Reply *HOLD* to pick up today!"
                deal_type = "markdown"

            deals.append({
                "id": f"deal-{b['id']}",
                "batchIdRef": b["id"],
                "productName": b["name"],
                "daysLeft": m["daysLeft"],
                "riskScore": m["riskScore"],
                "dealType": deal_type,
                "headline": headline,
                "subline": f"{'Combo ' if deal_type == 'combo' else 'Now '}₹{deal_price} (MRP ₹{orig_mrp}) • {b['qty']} left • Exp {exp_lbl}",
                "aiReason": m["insightReason"],
                "discountPct": m["recommendedDiscountPct"],
                "originalMrp": orig_mrp,
                "dealPrice": deal_price,
                "whatsappMessage": wa,
            })

    deals.sort(key=lambda d: d["riskScore"], reverse=True)
    don_co2 = sum(float(d.get("totalCo2Kg", d["totalUnits"] * 0.9)) for d in donations if d["status"] == "completed")
    co2_prevented = round(don_co2 + money_saved * 0.011, 1)

    return {
        "batchMetrics": batch_metrics,
        "deals": deals,
        "atRiskValue": at_risk_value,
        "projectedCostLoss": projected_cost_loss,
        "co2PreventedKg": co2_prevented,
    }


def scan_label(image_b64: str | None, mime_type: str | None, scan_index: int | None = None) -> dict:
    global _sim_idx
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key and image_b64:
        try:
            payload = json.dumps({
                "model": "gemini-3.8-flash",
                "input": [
                    {"type": "text", "text": "Extract Indian retail/pharmacy product batch details from this label photo. Return name with pack size, brand, batchId, estimated qty (integer), mrp (number in INR), and expiryDate in DD/MM/YYYY."},
                    {"type": "image", "data": image_b64, "mime_type": mime_type or "image/jpeg"},
                ],
                "response_format": {
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "brand": {"type": "string"},
                            "batchId": {"type": "string"},
                            "qty": {"type": "integer"},
                            "mrp": {"type": "number"},
                            "expiryDate": {"type": "string"},
                        },
                        "required": ["name", "batchId", "qty", "mrp", "expiryDate"],
                    },
                },
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                data=payload,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = next(
                (c.get("text") for s in data.get("steps", []) if s.get("type") == "model_output" for c in s.get("content", []) if c.get("type") == "text"),
                None,
            )
            if text:
                parsed = json.loads(text)
                name = parsed.get("name", "Amul Taaza Toned Milk (1L)")
                return {
                    "name": name,
                    "brand": parsed.get("brand") or name.split()[0],
                    "batchId": parsed.get("batchId", "BAT-4021"),
                    "qty": max(1, int(parsed.get("qty", 10))),
                    "mrp": max(1, int(float(parsed.get("mrp", 50)))),
                    "expiryDate": normalize_iso_date(parsed.get("expiryDate", "")),
                    "category": infer_category(name),
                    "source": "gemini",
                }
        except Exception:
            pass

    # Vercel functions are stateless between requests. A browser-provided index
    # keeps demo scans rotating consistently across separate serverless calls.
    try:
        index = max(0, int(scan_index)) if scan_index is not None else _sim_idx
    except (TypeError, ValueError):
        index = _sim_idx
    item = SIMULATED_SCANS[index % len(SIMULATED_SCANS)]
    _sim_idx = index + 1
    return {
        "name": item["name"],
        "brand": item["brand"],
        "batchId": item["batchId"],
        "qty": item["qty"],
        "mrp": item["mrp"],
        "expiryDate": offset_date_iso(item["days"]),
        "category": item["category"],
        "source": "simulated",
    }


def build_zip_bytes() -> bytes:
    """Build a source archive for the in-app ZIP download (local server mode)."""
    buf = io.BytesIO()
    excluded_dirs = {"__pycache__", ".git", ".vercel", ".venv", "venv", "node_modules"}
    excluded_files = {".env", "nearshelf-python.zip"}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(BASE_DIR):
            dirs[:] = [d for d in dirs if d not in excluded_dirs]
            for fname in files:
                if fname in excluded_files:
                    continue
                fpath = os.path.join(root, fname)
                relpath = os.path.relpath(fpath, BASE_DIR)
                zf.write(fpath, arcname="nearshelf-python/" + relpath.replace(os.sep, "/"))
    return buf.getvalue()


class NearShelfHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str, extra_headers: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(BASE_DIR, "index.html"), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif self.path == "/api/seed":
            self._send(200, json.dumps(create_initial_state()).encode("utf-8"), "application/json")
        elif self.path == "/nearshelf-python.zip":
            data = build_zip_bytes()
            self._send(200, data, "application/zip", {"Content-Disposition": 'attachment; filename="nearshelf-python.zip"'})
        else:
            self._send(404, b"Not Found", "text/plain")

    def do_POST(self):
        body = self._read_json()
        if self.path == "/api/login":
            ok = body.get("username", "").strip() == "admin123" and body.get("password") == "123"
            self._send(200 if ok else 401, json.dumps({"ok": ok}).encode("utf-8"), "application/json")
        elif self.path == "/api/analyze":
            res = analyze_portfolio(body)
            self._send(200, json.dumps(res).encode("utf-8"), "application/json")
        elif self.path == "/api/scan":
            res = scan_label(body.get("imageBase64"), body.get("mimeType"), body.get("scanIndex"))
            self._send(200, json.dumps(res).encode("utf-8"), "application/json")
        else:
            self._send(404, b"Not Found", "text/plain")


if __name__ == "__main__":
    print(f"NearShelf (Python) running at http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), NearShelfHandler).serve_forever()
