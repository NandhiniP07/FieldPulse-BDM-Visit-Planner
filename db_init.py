import csv
import json
import os
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(BASE_DIR, "bdm_planner.db")

TOWN_MAP = {
    "chennai": "Chennai",
    "madras": "Chennai",
    "madurai": "Madurai",
    "mdu": "Madurai",
    "karur": "Karur",
    "tirupur": "Tirupur",
    "tiruppur": "Tirupur",
    "vellore": "Vellore",
    "thanjavur": "Thanjavur",
    "tanjore": "Thanjavur",
    "dindigul": "Dindigul",
    "coimbatore": "Coimbatore",
    "cbe": "Coimbatore",
    "trichy": "Trichy",
    "tiruchirappalli": "Trichy",
    "tirunelveli": "Tirunelveli",
    "nellai": "Tirunelveli",
    "erode": "Erode",
    "salem": "Salem",
}

STATUS_MAP = {
    "active": "Active",
    "dormant": "Dormant",
    "inactive": "Inactive",
    "hold": "Hold",
}

REFERENCE_DATE = datetime(2026, 7, 31)


def normalize_town(raw: str) -> str:
    if not raw:
        return "Unknown"
    key = raw.strip().lower()
    return TOWN_MAP.get(key, raw.strip().title())


def normalize_status(raw: str) -> str:
    if not raw or not raw.strip():
        return "Unknown"
    key = raw.strip().lower()
    return STATUS_MAP.get(key, raw.strip().title())


def normalize_credit_days(raw: str):
    if not raw or not raw.strip():
        return None
    s = raw.strip().lower()
    if s == "cod":
        return 0
    s = s.replace("days", "").strip()
    try:
        return int(float(s))
    except ValueError:
        return None


def normalize_date(raw: str) -> str:
    if not raw or not raw.strip():
        return ""
    s = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def normalize_phone(raw: str) -> str:
    if not raw or not raw.strip() or raw.strip() == "0":
        return ""
    return raw.strip()


def init_db():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE bdms (
            bdm_code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            territory TEXT NOT NULL,
            phone TEXT,
            joined TEXT
        );

        CREATE TABLE outlets (
            outlet_code TEXT PRIMARY KEY,
            outlet_name TEXT NOT NULL,
            outlet_type TEXT NOT NULL,
            town TEXT NOT NULL,
            bdm_code TEXT,
            owner_name TEXT,
            phone TEXT,
            onboarded TEXT,
            credit_days INTEGER,
            latitude REAL,
            longitude REAL,
            status TEXT NOT NULL
        );

        CREATE TABLE billing_monthly (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            outlet_code TEXT NOT NULL,
            month TEXT NOT NULL,
            units INTEGER NOT NULL,
            value REAL NOT NULL,
            UNIQUE(outlet_code, month)
        );

        CREATE TABLE visits (
            visit_id TEXT PRIMARY KEY,
            bdm_code TEXT NOT NULL,
            bdm_name TEXT,
            outlet_code TEXT NOT NULL,
            outlet_name TEXT,
            visit_date TEXT NOT NULL,
            check_in TEXT,
            duration_mins INTEGER,
            purpose TEXT,
            remarks TEXT,
            challenges TEXT,
            agreed_actions TEXT,
            follow_up_date TEXT,
            is_new_log INTEGER DEFAULT 0
        );
        """
    )

    # 1. Load BDMs
    territory_to_bdm = {}
    with open(os.path.join(DATA_DIR, "bdms.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = row["BDM Code"].strip()
            terr = normalize_town(row["Territory"])
            territory_to_bdm[terr] = code
            cur.execute(
                "INSERT INTO bdms (bdm_code, name, territory, phone, joined) VALUES (?, ?, ?, ?, ?)",
                (
                    code,
                    row["Name"].strip(),
                    terr,
                    normalize_phone(row.get("Phone", "")),
                    normalize_date(row.get("Joined", "")),
                ),
            )

    # 2. Load Outlets (deduplicated by Outlet Code)
    seen_outlets = set()
    outlet_names = {}
    with open(os.path.join(DATA_DIR, "outlets.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = row["Outlet Code"].strip()
            if code in seen_outlets:
                continue
            seen_outlets.add(code)

            name = (row.get("Outlet Name") or "").strip()
            if not name:
                name = f"Outlet {code}"
            outlet_names[code] = name

            town = normalize_town(row.get("Town", ""))
            bdm_code = territory_to_bdm.get(town)

            lat = row.get("Latitude", "").strip()
            lon = row.get("Longitude", "").strip()
            lat_val = float(lat) if lat else None
            lon_val = float(lon) if lon else None

            cur.execute(
                """
                INSERT INTO outlets (
                    outlet_code, outlet_name, outlet_type, town, bdm_code,
                    owner_name, phone, onboarded, credit_days, latitude, longitude, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    name,
                    (row.get("Type") or "General Trade").strip(),
                    town,
                    bdm_code,
                    (row.get("Owner Name") or "").strip(),
                    normalize_phone(row.get("Phone", "")),
                    normalize_date(row.get("Onboarded", "")),
                    normalize_credit_days(row.get("Credit Days", "")),
                    lat_val,
                    lon_val,
                    normalize_status(row.get("Status", "")),
                ),
            )

    # 3. Load Billing Monthly
    with open(os.path.join(DATA_DIR, "billing-monthly.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            code = row["Outlet Code"].strip()
            month = row["Month"].strip()
            units = int(float(row["Units"])) if row.get("Units") else 0
            val = float(row["Value"]) if row.get("Value") else 0.0
            cur.execute(
                """
                INSERT INTO billing_monthly (outlet_code, month, units, value)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(outlet_code, month) DO UPDATE SET
                    units = units + excluded.units,
                    value = value + excluded.value
                """,
                (code, month, units, val),
            )

    # 4. Load Visit Log
    with open(os.path.join(DATA_DIR, "visit-log.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vid = row["Visit ID"].strip()
            ocode = row["Outlet Code"].strip()
            oname = (row.get("Outlet Name") or "").strip() or outlet_names.get(ocode, f"Outlet {ocode}")
            dur_raw = (row.get("Duration (mins)") or "").strip()
            dur = int(float(dur_raw)) if dur_raw else None
            cur.execute(
                """
                INSERT OR IGNORE INTO visits (
                    visit_id, bdm_code, bdm_name, outlet_code, outlet_name,
                    visit_date, check_in, duration_mins, purpose, remarks, is_new_log
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    vid,
                    row["BDM Code"].strip(),
                    (row.get("BDM Name") or "").strip(),
                    ocode,
                    oname,
                    normalize_date(row.get("Visit Date", "")),
                    (row.get("Check In") or "").strip(),
                    dur,
                    (row.get("Purpose") or "").strip(),
                    (row.get("Remarks") or "").strip(),
                ),
            )

    conn.commit()
    conn.close()
    print(f"Database initialized at {DB_PATH}")


if __name__ == "__main__":
    init_db()
