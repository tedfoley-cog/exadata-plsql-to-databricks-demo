"""Deterministic synthetic data for the Kestrel Commercial Vehicles (fictional) Exadata estate.

Writes reference extracts to seed/ and the raw Informatica source files for the
2026-11-30 daily close to landing/. Everything here is synthetic.
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED, LANDING = ROOT / "seed", ROOT / "landing"
RUN_DATE = date(2026, 11, 30)
rnd = random.Random(20261130)


def write(path: Path, header: list[str], rows: list[list], delimiter: str = ",") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=delimiter, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def d(x: date | None) -> str:
    return x.isoformat() if x else ""


# ---------------------------------------------------------------- reference
PLANTS = [["BRS", "Bursa Truck Assembly", "TR", "Europe/Istanbul"],
          ["MNS", "Manisa Light Commercial", "TR", "Europe/Istanbul"]]

SUPPLIERS = [
    [101, "Anatolia Steel Forming A.S.", "TR", "TRY"], [102, "Marmara Glass Sanayi", "TR", "TRY"],
    [103, "Rheinland Achsen GmbH", "DE", "EUR"], [104, "Bayern Elektrik GmbH", "DE", "EUR"],
    [105, "Midlands Drivetrain Ltd", "GB", "GBP"], [106, "Ege Plastik Ltd. Sti.", "TR", "TRY"],
    [107, "Torino Freni S.p.A.", "IT", "EUR"], [108, "Kocaeli Kablo A.S.", "TR", "TRY"],
]

MODELS = [  # model_code, name, top part, plant, warranty months
    ["T480", "Kestrel T480 Tractor 4x2", "FG-T480", "BRS", 36],
    ["T330", "Kestrel T330 Rigid 6x2", "FG-T330", "BRS", 36],
    ["V250", "Kestrel V250 Panel Van", "FG-V250", "MNS", 24],
]

parts: dict[str, list] = {}
bom: list[list] = []


def part(no: str, desc: str, ptype: str, cost: float = 0.0, ccy: str = "TRY", sup: int | None = None, uom: str = "EA") -> str:
    parts.setdefault(no, [no, desc, ptype, uom, round(cost, 4), ccy, sup or ""])
    return no


def line(parent: str, child: str, qty: float, scrap: float = 0.0, eff_from: date = date(2020, 1, 1), eff_to: date | None = None) -> None:
    bom.append([parent, child, qty, scrap, d(eff_from), d(eff_to)])


def buy(prefix: str, n: int, desc: str) -> list[str]:
    out = []
    for i in range(n):
        sup = rnd.choice(SUPPLIERS)
        base = rnd.uniform(40, 4200) if sup[3] == "TRY" else rnd.uniform(4, 140)
        out.append(part(f"{prefix}-{i + 1:03d}", f"{desc} {i + 1}", "BUY", base, sup[3], sup[0]))
    return out


for code, name, top, _plant, _w in MODELS:
    part(top, name, "MAKE")
    heavy = code != "V250"
    cab = part(f"CAB-{code}", f"Cab assembly {code}", "MAKE")
    chs = part(f"CHS-{code}", f"Chassis frame {code}", "MAKE")
    ptr = part(f"PTR-{code}", f"Powertrain module {code}", "MAKE")
    ele = part(f"ELK-{code}", f"Electrical kit {code}", "PHANTOM")  # phantom: never stocked
    line(top, cab, 1)
    line(top, chs, 1)
    line(top, ptr, 1)
    line(top, ele, 1)
    for p in buy(f"BP-{code}-CAB", 9, f"Cab component {code}"):
        line(cab, p, rnd.choice([1, 1, 2, 4]), rnd.choice([0, 0, 1.5, 2]))
    sub = part(f"SUB-{code}-DASH", f"Dashboard sub-assembly {code}", "MAKE")
    line(cab, sub, 1, 0.5)
    for p in buy(f"BP-{code}-DSH", 6, f"Dash component {code}"):
        line(sub, p, rnd.choice([1, 2, 3]), rnd.choice([0, 1]))
    for p in buy(f"BP-{code}-CHS", 8, f"Frame component {code}"):
        line(chs, p, rnd.choice([2, 4, 8, 12]) if heavy else rnd.choice([1, 2, 4]), rnd.choice([0, 2.5, 3]))
    axle = part(f"AXL-{code}-R", f"Rear axle {code}", "BUY", rnd.uniform(1800, 2600), "EUR", 103)
    line(chs, axle, 2 if code == "T330" else 1)
    for p in buy(f"BP-{code}-PTR", 7, f"Powertrain component {code}"):
        line(ptr, p, rnd.choice([1, 1, 2, 6]), rnd.choice([0, 0, 1]))
    for p in buy(f"BP-{code}-ELK", 6, f"Harness component {code}"):
        line(ele, p, rnd.choice([1, 2, 10, 24]), rnd.choice([0, 5]))

shared = buy("BP-COM", 6, "Common fastener kit")
for code, _n, _top, _p, _w in MODELS:
    for p in rnd.sample(shared, 3):
        line(f"CHS-{code}", p, rnd.choice([20, 40, 60]), 3)

# Engineering change ECN-26-0412: brake module supersession effective 2026-12-01 (eff_to is exclusive)
old_brk = part("BP-BRK-100", "Brake module Gen1", "BUY", 310.0, "EUR", 107)
new_brk = part("BP-BRK-200", "Brake module Gen2", "BUY", 334.5, "EUR", 107)
for code in ("T480", "T330"):
    line(f"CHS-{code}", old_brk, 6 if code == "T330" else 4, 0, date(2020, 1, 1), date(2026, 12, 1))
    line(f"CHS-{code}", new_brk, 6 if code == "T330" else 4, 0, date(2026, 12, 1), None)

write(SEED / "plants.csv", ["PLANT_CODE", "PLANT_NAME", "COUNTRY", "TIMEZONE"], PLANTS)
write(SEED / "suppliers.csv", ["SUPPLIER_ID", "SUPPLIER_NAME", "COUNTRY", "CURRENCY"], SUPPLIERS)
write(SEED / "parts.csv", ["PART_NO", "DESCRIPTION", "PART_TYPE", "UOM", "STD_COST", "COST_CCY", "SUPPLIER_ID"], list(parts.values()))
write(SEED / "bom_lines.csv", ["PARENT_PART_NO", "CHILD_PART_NO", "QTY_PER", "SCRAP_PCT", "EFF_FROM", "EFF_TO"], bom)
write(SEED / "vehicle_models.csv", ["MODEL_CODE", "MODEL_NAME", "TOP_PART_NO", "PLANT_CODE", "WARRANTY_MONTHS"], MODELS)

# FX: business days only (no weekend/holiday rows -> "last rate on or before")
fx = []
fxr = random.Random(7)
start, end_rates = date(2022, 1, 3), {"EUR": 46.80, "GBP": 54.70, "USD": 40.20}  # 2026-11 levels; ~38%/yr TRY depreciation
day = start
holidays = {date(2026, 10, 29), date(2026, 1, 1), date(2026, 4, 23), date(2026, 5, 1), date(2026, 5, 19), date(2025, 10, 29), date(2025, 1, 1)}
while day <= RUN_DATE:
    years_back = (RUN_DATE - day).days / 365.25
    if day.weekday() < 5 and day not in holidays and day != RUN_DATE:
        for c, r in end_rates.items():
            fx.append([d(day), c, "TRY", round(r / (1.38 ** years_back) * (1 + fxr.gauss(0, 0.004)), 6)])
    day += timedelta(days=1)
write(SEED / "fx_rates.csv", ["RATE_DATE", "FROM_CCY", "TO_CCY", "RATE"], fx)

DEALERS = []
for i, (cty, reg) in enumerate([("TR", "Marmara"), ("TR", "Ege"), ("TR", "Ic Anadolu"), ("TR", "Akdeniz"), ("DE", "DACH"),
                                 ("DE", "DACH"), ("GB", "UK&I"), ("GB", "UK&I"), ("PL", "CEE"), ("RO", "CEE"),
                                 ("TR", "Karadeniz"), ("IT", "South EU")]):
    DEALERS.append([f"D{cty}{i + 11:03d}", f"Kestrel {reg} Dealer {i + 1}", cty, reg])
write(SEED / "dealers.csv", ["DEALER_CODE", "DEALER_NAME", "COUNTRY", "REGION"], DEALERS)

# vehicles built over the last 4 years
vehicles = []
vin_seq = 100000
for code, _n, _top, plant, _w in MODELS:
    for _ in range({"T480": 900, "T330": 650, "V250": 1500}[code]):
        vin_seq += rnd.randint(1, 9)
        built = date(2022, 11, 1) + timedelta(days=rnd.randint(0, (RUN_DATE - date(2022, 11, 1)).days - 3))
        dl = rnd.choice(DEALERS)
        vin = f"NM0{code[0]}K{code[1:]}{'BM'[plant == 'MNS']}{built.year % 10}{vin_seq:07d}"[:17]
        vehicles.append([vin, code, plant, d(built), dl[2], dl[0]])
write(SEED / "vehicles.csv", ["VIN", "MODEL_CODE", "PLANT_CODE", "BUILD_DATE", "MARKET", "SELLING_DEALER"], vehicles)

# production orders: history + next three weeks (spans the ECN on 2026-12-01)
orders = []
oid = 4500000
for wk in range(-6, 4):
    for code, _n, _top, plant, _w in MODELS:
        for _ in range(rnd.randint(3, 5)):
            oid += 1
            start = RUN_DATE + timedelta(days=wk * 7 + rnd.randint(-2, 6))
            status = "CLOSED" if start < RUN_DATE - timedelta(days=3) else rnd.choice(["RELEASED"] * 6 + ["PLANNED", "CANCELLED"])
            qty = rnd.randint(8, 40) if code != "V250" else rnd.randint(20, 90)
            orders.append([oid, plant, code, qty, d(start), d(start + timedelta(days=rnd.randint(1, 4))), status])
write(SEED / "production_orders.csv", ["ORDER_ID", "PLANT_CODE", "MODEL_CODE", "PLANNED_QTY", "SCHED_START", "SCHED_END", "STATUS"], orders)

# ---------------------------------------------------------------- confirmations (MES)
WORK_CENTERS = {"BRS": ["BRS-BODY", "BRS-PAINT", "BRS-FINAL"], "MNS": ["MNS-BODY", "MNS-FINAL"]}
REASONS = ["WELD_POROSITY", "PAINT_RUN", "TORQUE_FAIL", "HARNESS_DAMAGE", "GAP_FLUSH", "LEAK_TEST"]
active = [o for o in orders if o[6] in ("RELEASED", "CLOSED")]


def confirmations(start_utc: datetime, hours: int, conf_start: int, density: int) -> list[list]:
    rows, cid = [], conf_start
    for h in range(hours):
        for _ in range(rnd.randint(density - 2, density + 2)):
            o = rnd.choice(active)
            ts = start_utc + timedelta(hours=h, minutes=rnd.randint(0, 59), seconds=rnd.randint(0, 59))
            good = rnd.randint(0, 6)
            scrap = rnd.choices([0, 1, 2], [80, 15, 5])[0]
            cid += 1
            rows.append([cid, o[0], rnd.choice(WORK_CENTERS[o[1]]), ts.strftime("%Y-%m-%dT%H:%M:%SZ"), good, scrap,
                         rnd.choice(REASONS) if scrap else ""])
    return rows


hist = confirmations(datetime(2026, 11, 1, 3, 0), 28 * 24, 7000000, 5)
write(SEED / "prod_confirmations_hist.csv", ["CONF_ID", "ORDER_ID", "WORK_CENTER", "CONF_TS_UTC", "GOOD_QTY", "SCRAP_QTY", "SCRAP_REASON"], hist)
# daily MES drop: local 2026-11-29 05:00 -> 2026-11-30 06:59 (UTC+3), overlapping the previous drop by design
daily = confirmations(datetime(2026, 11, 29, 2, 0), 26, 7900000, 6)
daily += [r[:] for r in rnd.sample(hist[-120:], 6)]  # MES re-sends: duplicate CONF_IDs already loaded
write(LANDING / "MES_CONF_20261130.csv", ["CONF_ID", "ORDER_ID", "WORK_CENTER", "CONF_TS_UTC", "GOOD_QTY", "SCRAP_QTY", "SCRAP_REASON"], daily)

# ---------------------------------------------------------------- warranty claims
DEFECTS = {"BP": ["E101 Electrical intermittent", "M220 Abnormal noise", "L310 Fluid leak", "C410 Corrosion"]}
STATUSES = ["APPROVED"] * 6 + ["PENDING"] * 3 + ["REJECTED"]
claim_parts = [p for p in parts.values() if p[2] == "BUY"]
vin_index = {v[0]: v for v in vehicles}


def tr_num(x: float, dp: int = 2) -> str:
    s = f"{x:,.{dp}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


hist_claims, ref = [], 26000000
for _ in range(2600):
    v = rnd.choice(vehicles)
    built = date.fromisoformat(v[3])
    fail = built + timedelta(days=rnd.randint(20, 900))
    if fail > date(2026, 11, 26):
        continue
    claim = fail + timedelta(days=rnd.randint(0, 25))
    if claim > date(2026, 11, 27):
        claim = date(2026, 11, 27)
    p = rnd.choice([cp for cp in claim_parts if v[1] in cp[0] or cp[0].startswith(("BP-COM", "BP-BRK"))])
    ccy = rnd.choices(["TRY", "EUR", "GBP"], [6, 3, 1])[0] if v[4] != "TR" else "TRY"
    ref += rnd.randint(1, 4)
    hist_claims.append([f"WC{ref}", v[0], p[0], d(fail), d(claim), round(rnd.uniform(0.5, 14), 1),
                        round(rnd.uniform(200, 18000) if ccy == "TRY" else rnd.uniform(15, 600), 2), ccy,
                        v[5], rnd.choice(DEFECTS["BP"]), rnd.choice(STATUSES)])
write(SEED / "warranty_claims_hist.csv", ["CLAIM_REF", "VIN", "PART_NO", "FAILURE_DATE", "CLAIM_DATE", "LABOR_HRS", "PARTS_COST",
                                          "CURRENCY", "DEALER_CODE", "DEFECT", "STATUS"], hist_claims)

# Dealer portal drop: semicolon file, DD.MM.YYYY, decimal comma, trailer record. Weekend backlog.
rows = []
for _ in range(240):
    v = rnd.choice(vehicles)
    fail = RUN_DATE - timedelta(days=rnd.randint(1, 40))
    if fail < date.fromisoformat(v[3]):
        fail = date.fromisoformat(v[3]) + timedelta(days=2)
    claim = max(fail, min(RUN_DATE - timedelta(days=rnd.randint(0, 2)), fail + timedelta(days=rnd.randint(0, 9))))
    p = rnd.choice([cp for cp in claim_parts if v[1] in cp[0] or cp[0].startswith(("BP-COM", "BP-BRK"))])
    ccy = "TRY" if v[4] == "TR" else rnd.choice(["EUR", "EUR", "GBP"])
    ref += rnd.randint(1, 4)
    dealer = v[5]
    roll = rnd.random()
    if roll < 0.06:
        dealer = ""                       # dealer portal leaves it blank -> trigger back-fills selling dealer
    elif roll < 0.14:
        dealer = " " + dealer.lower()     # free-text entry
    elif roll < 0.18:
        dealer = dealer + "  "
    cost = rnd.uniform(200, 18000) if ccy == "TRY" else rnd.uniform(15, 600)
    rows.append([f"WC{ref}", v[0], p[0], fail.strftime("%d.%m.%Y"), claim.strftime("%d.%m.%Y"), tr_num(rnd.uniform(0.5, 14), 1),
                 tr_num(cost), ccy, dealer, rnd.choice(DEFECTS["BP"]), rnd.choice(["APPROVED", "PENDING", "PENDING", "REJECTED"])])
# status updates for already-loaded claims (MERGE update path)
for hc in rnd.sample(hist_claims[-400:], 18):
    upd = hc[:]
    upd[3] = date.fromisoformat(hc[3]).strftime("%d.%m.%Y")
    upd[4] = date.fromisoformat(hc[4]).strftime("%d.%m.%Y")
    upd[5] = tr_num(hc[5], 1)
    upd[6] = tr_num(hc[6])
    upd[10] = "APPROVED" if hc[10] == "PENDING" else "REJECTED" if hc[10] == "APPROVED" else "PENDING"
    rows.append(upd)
# rejects: failure after claim date, unknown VIN, unparseable date, negative cost
bad = rows[3][:]
bad[0], bad[3], bad[4] = f"WC{ref + 5}", "29.11.2026", "21.11.2026"
rows.append(bad)
bad = rows[7][:]
bad[0], bad[1] = f"WC{ref + 9}", "NM0TK480B9X999999"
rows.append(bad)
bad = rows[11][:]
bad[0], bad[3] = f"WC{ref + 13}", "31.11.2026"
rows.append(bad)
bad = rows[15][:]
bad[0], bad[6] = f"WC{ref + 17}", "-1.250,00"
rows.append(bad)
rnd.shuffle(rows)
path = LANDING / "DLR_CLAIMS_20261130.csv"
write(path, ["CLAIM_REF", "VIN", "PART_NO", "FAILURE_DATE", "CLAIM_DATE", "LABOR_HRS", "PARTS_COST", "CURRENCY",
             "DEALER_CODE", "DEFECT", "STATUS"], rows, delimiter=";")
with path.open("a", encoding="utf-8") as fh:
    fh.write(f"TRL;{len(rows)};20261130\n")

print(f"parts={len(parts)} bom={len(bom)} fx={len(fx)} vehicles={len(vehicles)} orders={len(orders)} "
      f"conf_hist={len(hist)} conf_daily={len(daily)} claims_hist={len(hist_claims)} claims_daily={len(rows)}")
