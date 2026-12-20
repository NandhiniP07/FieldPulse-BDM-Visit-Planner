import json
import mimetypes
import os
import sqlite3
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from db_init import DB_PATH, REFERENCE_DATE, init_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
MONTHS = ["2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07"]


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def format_inr(amount: float) -> str:
    if amount >= 100000:
        return f"₹{amount / 100000:.2f}L"
    if amount >= 1000:
        return f"₹{amount / 1000:.1f}K"
    return f"₹{amount:,.0f}"


def compute_outlet_priority(outlet: dict, billing_by_month: dict, last_visit: dict):
    score = 0
    reasons = []

    jul_rec = billing_by_month.get("2026-07")
    jun_rec = billing_by_month.get("2026-06")
    jul_val = jul_rec["value"] if jul_rec is not None else None
    jun_val = jun_rec["value"] if jun_rec is not None else None
    has_any_billing = len(billing_by_month) > 0
    total_6m = sum(m.get("value", 0.0) for m in billing_by_month.values())

    positive_months = [
        m for m in MONTHS
        if billing_by_month.get(m) is not None and billing_by_month[m].get("value", 0) > 0
    ]
    last_pos_month = positive_months[-1] if positive_months else None
    last_pos_val = billing_by_month[last_pos_month]["value"] if last_pos_month else None
    trailing_missing_months = 0
    if last_pos_month:
        trailing_months = MONTHS[MONTHS.index(last_pos_month) + 1:]
        if len(trailing_months) >= 2 and all(m not in billing_by_month for m in trailing_months):
            trailing_missing_months = len(trailing_months)

    mom_pct = None
    if jun_val is not None and jun_val > 0 and jul_val is not None:
        mom_pct = round(((jul_val - jun_val) / jun_val) * 100, 1)

    # 1. Declining or prolonged missing billing
    if jun_val is not None and jun_val > 0 and jul_val == 0:
        score += 35
        reasons.append(f"Confirmed ₹0 billing in Jul 2026 (down from {format_inr(jun_val)} in Jun)")
    elif jun_val is not None and jun_val > 0 and jul_val is None:
        score += 30
        reasons.append(f"No Jul 2026 billing record (Jun was {format_inr(jun_val)}) — verify if unbilled or data lag")
    elif trailing_missing_months >= 2:
        score += 30
        reasons.append(
            f"No billing records for {trailing_missing_months} months after {format_inr(last_pos_val)} in {last_pos_month} — potential reactivation opportunity (verify if unbilled or data lag)"
        )
    elif mom_pct is not None and mom_pct <= -50:
        score += 30
        reasons.append(f"Billing dropped {abs(mom_pct):.0f}% MoM ({format_inr(jun_val)} → {format_inr(jul_val)})")
    elif mom_pct is not None and mom_pct <= -20:
        score += 20
        reasons.append(f"Billing declined {abs(mom_pct):.0f}% MoM ({format_inr(jun_val)} → {format_inr(jul_val)})")

    # 2. Inactive / Dormant / Hold status
    status = outlet["status"]
    if status == "Hold":
        score += 20
        reasons.append("Account is on Hold — resolve credit or payment blocker")
    elif status in ("Dormant", "Inactive"):
        if total_6m > 0:
            score += 20
            reasons.append(f"Status is {status} despite {format_inr(total_6m)} 6-mo billing — reactivation priority")
        else:
            score += 10
            reasons.append(f"Status is {status} with no recent billing (cold reactivation)")
    elif not has_any_billing:
        score += 10
        reasons.append("No billing records in Feb–Jul 2026")

    # 3. High-value account
    if total_6m >= 500000:
        score += 15
        reasons.append(f"High-value account ({format_inr(total_6m)} over 6 months)")

    # 4. Visit gap (visit log covers May–Jul 2026)
    days_since_visit = None
    if last_visit and last_visit.get("visit_date"):
        try:
            dt = datetime.strptime(last_visit["visit_date"], "%Y-%m-%d")
            days_since_visit = max(0, (REFERENCE_DATE - dt).days)
            if days_since_visit >= 45:
                score += 20
                reasons.append(f"Not visited in {days_since_visit} days (last: {last_visit['visit_date']})")
            elif days_since_visit >= 21:
                score += 10
                reasons.append(f"Last visited {days_since_visit} days ago ({last_visit['visit_date']})")
        except ValueError:
            pass
    else:
        score += 20
        reasons.append("No recorded visits in May–Jul 2026 log")

    if not reasons:
        reasons.append("Healthy active account — routine relationship & order check-in")

    score = min(100, score)
    if score >= 50:
        tier = "High"
    elif score >= 25:
        tier = "Medium"
    else:
        tier = "Low"

    return {
        "priority_score": score,
        "priority_tier": tier,
        "reasons": reasons,
        "jul_value": jul_val,
        "jun_value": jun_val,
        "has_any_billing": has_any_billing,
        "trailing_missing_months": trailing_missing_months,
        "last_pos_month": last_pos_month,
        "last_pos_value": last_pos_val,
        "mom_pct": mom_pct,
        "total_6m_value": total_6m,
        "last_visit_date": last_visit["visit_date"] if last_visit else None,
        "days_since_visit": days_since_visit,
    }


def generate_checklist(outlet: dict, prio: dict, last_visit: dict) -> list:
    items = []
    otype = outlet["outlet_type"]
    status = outlet["status"]
    jul_val = prio["jul_value"]
    jun_val = prio["jun_value"]
    mom_pct = prio["mom_pct"]

    # 1. Performance / Billing point
    if jun_val is not None and jun_val > 0 and jul_val == 0:
        items.append(f"Investigate confirmed ₹0 billing in Jul 2026 after {format_inr(jun_val)} in Jun; identify stock or competitor issues.")
    elif jun_val is not None and jun_val > 0 and jul_val is None:
        items.append(f"Verify why Jul 2026 has no billing record after {format_inr(jun_val)} in Jun (confirm if unbilled or data lag).")
    elif prio.get("trailing_missing_months", 0) >= 2:
        items.append(
            f"Investigate {prio['trailing_missing_months']} months of missing billing records since {prio['last_pos_month']} ({format_inr(prio['last_pos_value'])}); confirm if unbilled, inactive, or data lag and assess reactivation."
        )
    elif mom_pct is not None and mom_pct <= -20:
        items.append(f"Review {abs(mom_pct):.0f}% MoM billing drop ({format_inr(jun_val)} → {format_inr(jul_val)}) and plan recovery order.")
    elif mom_pct is not None and mom_pct >= 15:
        items.append(f"Acknowledge {mom_pct:.0f}% MoM growth and pitch higher-margin iPhone models for next order.")
    elif not prio.get("has_any_billing", True):
        items.append("Verify why no billing occurred in Feb–Jul 2026 and assess reactivation potential.")
    else:
        items.append("Review Jul 2026 sell-through and confirm next replenishment order.")

    # 2. Outlet-type specific point
    if otype == "Premium Reseller":
        items.append("Audit Apple demo unit display, flagship stock availability, and staff product readiness.")
    elif otype == "Mobile Specialist":
        items.append("Check multi-brand shelf share, EMI/cashback promo visibility, and fast-moving SKU stock.")
    elif otype == "Multi-Yard":
        items.append("Align bulk allocation across branches and confirm centralized dispatch schedule.")
    else:
        items.append("Check counter visibility, entry-level iPhone stock, and local consumer demand.")

    # 3. Credit / Status point
    if status == "Hold":
        items.append("Resolve account Hold: reconcile overdue invoices and confirm payment clearance timeline.")
    elif outlet["credit_days"] is not None:
        cd = "COD" if outlet["credit_days"] == 0 else f"{outlet['credit_days']} days"
        items.append(f"Collect outstanding dues and confirm adherence to {cd} credit terms.")
    else:
        items.append("Verify credit terms and collect any pending payments.")

    # 4. Follow-up from last visit
    if last_visit and last_visit.get("remarks"):
        items.append(f"Follow up on last visit ({last_visit['visit_date']}): \"{last_visit['remarks'][:80]}\"")
    elif prio["days_since_visit"] is None or prio["days_since_visit"] >= 30:
        items.append("Rebuild cadence: agree on a bi-weekly/monthly check-in schedule with the owner.")

    # 5. Closing action
    items.append("Agree on 1 concrete action item and target order quantity before leaving.")

    return items[:5]


class RequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, filepath):
        static_root = os.path.realpath(STATIC_DIR)
        resolved = os.path.realpath(filepath)
        if not (resolved == static_root or resolved.startswith(static_root + os.sep)):
            self.send_error(403, "Forbidden")
            return
        if not os.path.isfile(resolved):
            self.send_error(404, "File not found")
            return
        mime, _ = mimetypes.guess_type(resolved)
        with open(resolved, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/bdms":
            conn = get_conn()
            rows = conn.execute(
                """
                SELECT b.*, COUNT(o.outlet_code) AS outlet_count
                FROM bdms b
                LEFT JOIN outlets o ON o.bdm_code = b.bdm_code
                GROUP BY b.bdm_code
                ORDER BY b.bdm_code
                """
            ).fetchall()
            conn.close()
            self._send_json([dict(r) for r in rows])
            return

        if path.startswith("/api/bdm/") and path.endswith("/dashboard"):
            bdm_code = path.split("/")[3]
            conn = get_conn()
            bdm = conn.execute("SELECT * FROM bdms WHERE bdm_code = ?", (bdm_code,)).fetchone()
            if not bdm:
                conn.close()
                self._send_json({"error": "BDM not found"}, 404)
                return

            outlets = conn.execute(
                "SELECT * FROM outlets WHERE bdm_code = ? ORDER BY outlet_code", (bdm_code,)
            ).fetchall()

            outlet_codes = [o["outlet_code"] for o in outlets]
            billing_map = {c: {} for c in outlet_codes}
            if outlet_codes:
                placeholders = ",".join("?" for _ in outlet_codes)
                b_rows = conn.execute(
                    f"SELECT outlet_code, month, units, value FROM billing_monthly WHERE outlet_code IN ({placeholders})",
                    outlet_codes,
                ).fetchall()
                for br in b_rows:
                    billing_map[br["outlet_code"]][br["month"]] = {
                        "units": br["units"],
                        "value": br["value"],
                    }

                v_rows = conn.execute(
                    f"""
                    SELECT * FROM visits
                    WHERE outlet_code IN ({placeholders})
                    ORDER BY visit_date DESC, visit_id DESC
                    """,
                    outlet_codes,
                ).fetchall()
                last_visit_map = {}
                for vr in v_rows:
                    oc = vr["outlet_code"]
                    if oc not in last_visit_map:
                        last_visit_map[oc] = dict(vr)
            else:
                last_visit_map = {}

            conn.close()

            enriched = []
            active_jul = 0
            high_prio = 0
            for o in outlets:
                od = dict(o)
                oc = od["outlet_code"]
                prio = compute_outlet_priority(od, billing_map.get(oc, {}), last_visit_map.get(oc))
                if prio["jul_value"] is not None and prio["jul_value"] > 0:
                    active_jul += 1
                if prio["priority_tier"] == "High":
                    high_prio += 1
                enriched.append({**od, **prio})

            enriched.sort(key=lambda x: (-x["priority_score"], -x["total_6m_value"]))

            shortlist = enriched[:5]

            self._send_json(
                {
                    "bdm": dict(bdm),
                    "reporting_period": {
                        "billing_months": "Feb–Jul 2026",
                        "visit_window": "May–Jul 2026",
                        "reference_date": "2026-07-31",
                        "visit_log_note": "Historical visit logs cover May–Jul 2026 only; some entries lack duration/remarks, and GPS alone cannot separate adjacent outlets.",
                    },
                    "summary": {
                        "total_outlets": len(enriched),
                        "active_jul_outlets": active_jul,
                        "high_priority_count": high_prio,
                    },
                    "shortlist": shortlist,
                    "outlets": enriched,
                }
            )
            return

        if path.startswith("/api/outlet/"):
            outlet_code = path.split("/")[3]
            conn = get_conn()
            outlet = conn.execute("SELECT * FROM outlets WHERE outlet_code = ?", (outlet_code,)).fetchone()
            if not outlet:
                conn.close()
                self._send_json({"error": "Outlet not found"}, 404)
                return

            b_rows = conn.execute(
                "SELECT month, units, value FROM billing_monthly WHERE outlet_code = ? ORDER BY month",
                (outlet_code,),
            ).fetchall()
            billing_by_month = {r["month"]: {"units": r["units"], "value": r["value"]} for r in b_rows}
            billing_series = [
                {
                    "month": m,
                    "has_record": m in billing_by_month,
                    "units": billing_by_month[m]["units"] if m in billing_by_month else None,
                    "value": billing_by_month[m]["value"] if m in billing_by_month else None,
                }
                for m in MONTHS
            ]

            v_rows = conn.execute(
                "SELECT * FROM visits WHERE outlet_code = ? ORDER BY visit_date DESC, visit_id DESC LIMIT 15",
                (outlet_code,),
            ).fetchall()
            visits = [dict(v) for v in v_rows]
            conn.close()

            od = dict(outlet)
            last_visit = visits[0] if visits else None
            prio = compute_outlet_priority(od, billing_by_month, last_visit)
            checklist = generate_checklist(od, prio, last_visit)

            self._send_json(
                {
                    "outlet": od,
                    "priority": prio,
                    "billing_series": billing_series,
                    "visits": visits,
                    "checklist": checklist,
                }
            )
            return

        # Static files
        if path == "/" or path == "":
            self._send_file(os.path.join(STATIC_DIR, "index.html"))
        else:
            rel = path.lstrip("/")
            self._send_file(os.path.join(STATIC_DIR, rel))

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/visits":
            self._send_json({"error": "Not found"}, 404)
            return

        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._send_json({"error": "Invalid JSON"}, 400)
            return

        bdm_code = (payload.get("bdm_code") or "").strip()
        outlet_code = (payload.get("outlet_code") or "").strip()
        visit_date = (payload.get("visit_date") or datetime.now().strftime("%Y-%m-%d")).strip()
        purpose = (payload.get("purpose") or "").strip()
        challenges = (payload.get("challenges") or "").strip()
        agreed_actions = (payload.get("agreed_actions") or "").strip()
        follow_up_date = (payload.get("follow_up_date") or "").strip()
        remarks = (payload.get("remarks") or "").strip()

        if not bdm_code or not outlet_code or not agreed_actions:
            self._send_json({"error": "bdm_code, outlet_code, and agreed_actions are required"}, 400)
            return

        conn = get_conn()
        bdm = conn.execute("SELECT name FROM bdms WHERE bdm_code = ?", (bdm_code,)).fetchone()
        outlet = conn.execute("SELECT outlet_name, bdm_code FROM outlets WHERE outlet_code = ?", (outlet_code,)).fetchone()
        if not bdm or not outlet:
            conn.close()
            self._send_json({"error": "Invalid bdm_code or outlet_code"}, 400)
            return
        if outlet["bdm_code"] != bdm_code:
            conn.close()
            self._send_json({"error": "Selected BDM is not assigned to this outlet"}, 403)
            return

        visit_id = f"VNEW-{uuid.uuid4().hex[:8].upper()}"
        check_in = datetime.now().strftime("%H:%M")

        conn.execute(
            """
            INSERT INTO visits (
                visit_id, bdm_code, bdm_name, outlet_code, outlet_name,
                visit_date, check_in, duration_mins, purpose, remarks,
                challenges, agreed_actions, follow_up_date, is_new_log
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                visit_id,
                bdm_code,
                bdm["name"],
                outlet_code,
                outlet["outlet_name"],
                visit_date,
                check_in,
                None,
                purpose or "Field Visit",
                remarks,
                challenges,
                agreed_actions,
                follow_up_date,
            ),
        )
        conn.commit()
        conn.close()

        self._send_json({"status": "saved", "visit_id": visit_id}, 201)


def main():
    if not os.path.exists(DB_PATH):
        init_db()
    port = int(os.environ.get("PORT", 8000))
    server = ThreadingHTTPServer(("127.0.0.1", port), RequestHandler)
    print(f"BDM Visit Planner running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
