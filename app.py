import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

DB_PATH = Path(__file__).parent / "scrapgrid_v2.db"

# Demo/placeholder market rates in PKR (transparent estimates for hackathon MVP)
RATE_TABLE_RS_PER_KG = {
    ("textile_offcuts", "A"): 140,
    ("textile_offcuts", "B"): 90,
    ("textile_offcuts", "C"): 45,
    ("pet_bottles", "A"): 85,
    ("pet_bottles", "B"): 60,
    ("pet_bottles", "C"): 35,
    ("metal_scrap", "A"): 180,
    ("metal_scrap", "B"): 130,
    ("metal_scrap", "C"): 85,
    ("source_reduction", "A"): 0,
    ("source_reduction", "B"): 0,
    ("source_reduction", "C"): 0,
    ("residual_waste", "C"): 0,
}

UNIT_ESTIMATES = {
    "textile_offcuts": {"unit_label": "bundle", "kg_per_unit": 2.0, "pillar": "Reuse"},
    "pet_bottles": {"unit_label": "bottle", "kg_per_unit": 0.035, "pillar": "Recycle"},
    "metal_scrap": {"unit_label": "piece", "kg_per_unit": 0.5, "pillar": "Recycle"},
    "source_reduction": {"unit_label": "refill_pack", "kg_per_unit": 1.0, "pillar": "Reduce"},
    "residual_waste": {"unit_label": "bag", "kg_per_unit": 5.0, "pillar": "Municipal"},
}

CATEGORY_META = {
    "textile_offcuts": {"label": "Textile Offcuts", "pillar": "Reuse", "route": "Recycler Dispatch"},
    "pet_bottles": {"label": "PET Bottles", "pillar": "Recycle", "route": "Recycler Dispatch"},
    "metal_scrap": {"label": "Metal Scrap", "pillar": "Recycle", "route": "Recycler Dispatch"},
    "source_reduction": {"label": "Refill & Source Reduction", "pillar": "Reduce", "route": "Community Reduction"},
    "residual_waste": {"label": "Residual Municipal Waste", "pillar": "Municipal", "route": "Municipal Crew"},
}

SEED_RECYCLERS = [
    ("Surjani Textile Aggregator", "Surjani Town", "textile_offcuts", "0300-2100001"),
    ("SITE Fabric Sorting Hub", "SITE Area", "textile_offcuts", "0300-2100002"),
    ("Korangi Yarn & Reuse Co.", "Korangi", "textile_offcuts", "0300-2100003"),
    ("North Karachi PET Buyers", "Surjani Town", "pet_bottles", "0300-2100004"),
    ("SITE Metal Recyclers", "SITE Area", "metal_scrap", "0300-2100005"),
    ("Karachi Refill & Zero-Waste Desk", "Surjani Town", "source_reduction", "0300-2100006"),
    ("KMC Ward Dispatch Desk", "Surjani Town", "residual_waste", "1339-MUNICIPAL"),
]

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ScrapGrid — 3 Rs Civic Dispatch</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; background: #0f172a; color: #e2e8f0; }
    .wrap { max-width: 880px; margin: 0 auto; padding: 16px; }
    .card { background: #1e293b; border-radius: 12px; padding: 14px; margin-bottom: 12px; }
    .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
    .kpi { background: #0f172a; padding: 10px; border-radius: 8px; }
    .kpi b { font-size: 18px; display: block; color: #38bdf8; }
    button, select, input { padding: 8px 10px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: #f8fafc; }
    button { background: #16a34a; border: none; font-weight: 600; cursor: pointer; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    button.secondary { background: #334155; }
    .ticket { border-left: 4px solid #38bdf8; padding: 10px; background: #0f172a; border-radius: 8px; margin-bottom: 8px; }
    .ticket.reduce { border-left-color: #22c55e; }
    .ticket.reuse { border-left-color: #eab308; }
    .ticket.recycle { border-left-color: #38bdf8; }
    .ticket.municipal { border-left-color: #f97316; }
    .tag { font-size: 11px; padding: 2px 8px; border-radius: 999px; background: #334155; display: inline-block; }
    .muted { color: #94a3b8; font-size: 12px; }
    .err { color: #f87171; font-size: 13px; }
    .ok { color: #4ade80; font-size: 13px; }
  </style>
</head>
<body>
  <div class="wrap">
    <h2>ScrapGrid — 3 Rs Dispatch</h2>
    <p class="muted">Demo/seed data included. Estimated rates (per kg): Textile Offcuts A Rs 140 | PET Bottles A Rs 85 (~Rs 3/bottle) | Metal Scrap A Rs 180 | Reduce = source prevention.</p>

    <div class="card">
      <form id="reportForm" class="row">
        <input type="file" id="photo" accept="image/*" required />
        <select id="categoryHint">
          <option value="auto">Auto-detect item</option>
          <option value="textile_offcuts">Textile Offcuts (Reuse)</option>
          <option value="pet_bottles">PET Bottles (Recycle)</option>
          <option value="metal_scrap">Metal Scrap (Recycle)</option>
          <option value="source_reduction">Refill / Reduction (Reduce)</option>
          <option value="residual_waste">Residual Municipal Waste</option>
        </select>
        <select id="measureMode">
          <option value="quantity">By Quantity (units/bottles)</option>
          <option value="weight">By Weight (kg)</option>
        </select>
        <input type="number" id="measureValue" step="any" min="0.1" value="1" style="width:95px;" required />
        <select id="area">
          <option value="Surjani Town">Surjani Town</option>
          <option value="SITE Area">SITE Area</option>
          <option value="Korangi">Korangi</option>
        </select>
        <select id="sourceType">
          <option value="household">Household</option>
          <option value="boutique_cluster">Boutique Cluster</option>
          <option value="factory_unit">Factory Unit</option>
          <option value="community_hub">Community Hub</option>
        </select>
        <button type="submit" id="submitBtn">Classify & Route</button>
      </form>
      <div id="lastResult" class="muted" style="margin-top:8px;"></div>
    </div>

    <div class="card"><div class="kpis" id="kpis"></div></div>

    <div class="card">
      <div class="row" style="margin-bottom:10px;">
        <button class="secondary" onclick="loadBoard('all')">All</button>
        <button class="secondary" onclick="loadBoard('reduce')">Reduce</button>
        <button class="secondary" onclick="loadBoard('reuse')">Reuse</button>
        <button class="secondary" onclick="loadBoard('recycle')">Recycle</button>
        <button class="secondary" onclick="loadBoard('municipal')">Municipal</button>
      </div>
      <div id="tickets"></div>
    </div>
  </div>

  <script>
    let currentView = 'all';

    async function loadBoard(view = currentView) {
      currentView = view;
      const res = await fetch(`/dispatch-board?view=${encodeURIComponent(view)}`);
      const data = await res.json();
      document.getElementById('kpis').innerHTML = `
        <div class="kpi"><span class="muted">Est. Handled</span><b>${data.kpis.est_kg_diverted} kg</b></div>
        <div class="kpi"><span class="muted">Est. Value</span><b>Rs ${data.kpis.est_value_rs}</b></div>
        <div class="kpi"><span class="muted">Completed</span><b>${data.kpis.tickets_resolved} / ${data.kpis.total_tickets}</b></div>
      `;
      document.getElementById('tickets').innerHTML = data.tickets.map(t => {
        const pillarClass = (t.pillar || '').toLowerCase();
        const unitNote = t.unit_price_rs > 0 ? ` · ~Rs ${t.unit_price_rs}/${t.unit_label}` : '';
        return `
          <div class="ticket ${pillarClass}">
            <div class="row" style="justify-content:space-between;">
              <strong>#${t.id} · ${t.category_label} (Grade ${t.grade})</strong>
              <span class="tag">${t.pillar} · ${t.status}${t.is_seed ? ' · SEED' : ''}</span>
            </div>
            <div style="margin-top:6px;">
              Est. Value: <strong>Rs ${t.est_value_rs}</strong>
              (${t.est_kg} kg @ Rs ${t.rate_per_kg}/kg${unitNote})
              · Area: <strong>${t.area}</strong>
            </div>
            <div class="muted" style="margin-top:4px;">Route: ${t.route_target} -> ${t.recycler_name} · ${t.reason}</div>
            <div class="row" style="margin-top:8px;">
              <button class="secondary" onclick="setStatus(${t.id}, 'Assigned')">Assign</button>
              <button class="secondary" onclick="setStatus(${t.id}, 'Collected')">Mark Collected</button>
            </div>
          </div>
        `;
      }).join('');
    }

    async function setStatus(id, status) {
      const res = await fetch(`/tickets/${id}/status?status=${encodeURIComponent(status)}`, { method: 'PATCH' });
      if (res.ok) loadBoard();
    }

    document.getElementById('reportForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = document.getElementById('submitBtn');
      const out = document.getElementById('lastResult');
      const fileInput = document.getElementById('photo');
      if (!fileInput.files.length) {
        out.innerHTML = '<span class="err">Please choose an image file first.</span>';
        return;
      }

      btn.disabled = true;
      out.textContent = 'Classifying and routing...';
      try {
        const fd = new FormData();
        fd.append('file', fileInput.files[0]);
        fd.append('category_hint', document.getElementById('categoryHint').value);
        fd.append('measure_mode', document.getElementById('measureMode').value);
        fd.append('measure_value', document.getElementById('measureValue').value);
        fd.append('area', document.getElementById('area').value);
        fd.append('source_type', document.getElementById('sourceType').value);

        const res = await fetch('/report-waste', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) {
          out.innerHTML = `<span class="err">Error: ${data.detail || 'Request failed'}</span>`;
          return;
        }
        out.innerHTML = `<span class="ok">Mode: ${data.mode} -> Ticket #${data.ticket.id} (${data.ticket.category_label} · ${data.ticket.pillar}): Rs ${data.ticket.est_value_rs} -> ${data.ticket.recycler_name}</span>`;
        await loadBoard();
      } catch (err) {
        out.innerHTML = `<span class="err">Network error: ${err.message}</span>`;
      } finally {
        btn.disabled = false;
      }
    });

    loadBoard();
  </script>
</body>
</html>
"""

app = FastAPI(title="ScrapGrid — 3 Rs Dispatch")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    # Safe schema guard: if an older DB lacks category_label, archive/recreate cleanly
    existing_cols = [r["name"] for r in cur.execute("PRAGMA table_info(tickets)").fetchall()]
    if existing_cols and "category_label" not in existing_cols:
        conn.close()
        backup_path = DB_PATH.with_suffix(".bak.db")
        if backup_path.exists():
            backup_path.unlink()
        DB_PATH.replace(backup_path)
        conn = get_conn()
        cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS recyclers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            area TEXT NOT NULL,
            specialty TEXT NOT NULL,
            contact TEXT NOT NULL,
            is_seed INTEGER DEFAULT 1
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            area TEXT NOT NULL,
            source_type TEXT NOT NULL,
            category TEXT NOT NULL,
            category_label TEXT NOT NULL,
            pillar TEXT NOT NULL,
            grade TEXT NOT NULL,
            confidence REAL NOT NULL,
            est_kg REAL NOT NULL,
            rate_per_kg INTEGER NOT NULL,
            unit_label TEXT NOT NULL,
            unit_price_rs INTEGER NOT NULL,
            est_value_rs INTEGER NOT NULL,
            reason TEXT NOT NULL,
            route_target TEXT NOT NULL,
            recycler_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'New',
            is_seed INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    if cur.execute("SELECT COUNT(*) FROM recyclers").fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO recyclers (name, area, specialty, contact, is_seed) VALUES (?, ?, ?, ?, 1)",
            SEED_RECYCLERS,
        )
    if cur.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0:
        now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        seed_tickets = [
            ("Surjani Town", "community_hub", "source_reduction", "Refill & Source Reduction", "Reduce", "A", 0.95, 12.0, 0, "refill_pack", 0, 0, "Seeded reduction log", "Community Reduction", "Karachi Refill & Zero-Waste Desk", "Collected", 1, now),
            ("Surjani Town", "boutique_cluster", "textile_offcuts", "Textile Offcuts", "Reuse", "A", 0.94, 24.0, 140, "bundle", 280, 3360, "Seeded reuse ticket", "Recycler Dispatch", "Surjani Textile Aggregator", "Assigned", 1, now),
            ("Surjani Town", "household", "pet_bottles", "PET Bottles", "Recycle", "A", 0.91, 0.35, 85, "bottle", 3, 30, "Seeded recycle ticket (10 bottles)", "Recycler Dispatch", "North Karachi PET Buyers", "Assigned", 1, now),
            ("SITE Area", "factory_unit", "metal_scrap", "Metal Scrap", "Recycle", "A", 0.92, 15.0, 180, "piece", 90, 2700, "Seeded metal ticket", "Recycler Dispatch", "SITE Metal Recyclers", "New", 1, now),
            ("Surjani Town", "household", "residual_waste", "Residual Municipal Waste", "Municipal", "C", 0.90, 20.0, 0, "bag", 0, 0, "Seeded residual ticket", "Municipal Crew", "KMC Ward Dispatch Desk", "New", 1, now),
        ]
        cur.executemany(
            """
            INSERT INTO tickets (
                area, source_type, category, category_label, pillar, grade, confidence, est_kg,
                rate_per_kg, unit_label, unit_price_rs, est_value_rs, reason,
                route_target, recycler_name, status, is_seed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_tickets,
        )
    conn.commit()
    conn.close()


init_db()


def smart_fallback_category(filename: str, category_hint: str, image_bytes: bytes) -> tuple[str, str, str]:
    if category_hint in CATEGORY_META:
        grade = "C" if category_hint == "residual_waste" else "A"
        return category_hint, grade, "Selected item category."

    name = (filename or "").lower()
    if any(k in name for k in ["bottle", "pet", "plastic"]):
        return "pet_bottles", "A", "Filename matched PET bottles."
    if any(k in name for k in ["cloth", "fabric", "textile", "shirt", "kapra", "cotton", "chindi"]):
        return "textile_offcuts", "A", "Filename matched textile offcuts."
    if any(k in name for k in ["metal", "iron", "steel", "loha", "can", "aluminum"]):
        return "metal_scrap", "A", "Filename matched metal scrap."
    if any(k in name for k in ["refill", "reduce", "reusable", "bottle_swap"]):
        return "source_reduction", "A", "Filename matched refill/reduction."

    keys = ["textile_offcuts", "pet_bottles", "metal_scrap", "source_reduction", "residual_waste"]
    pick = keys[int(hashlib.md5(image_bytes).hexdigest(), 16) % len(keys)]
    return pick, ("C" if pick == "residual_waste" else "B"), "Fallback classification."


def classify_with_gemini_or_fallback(image_bytes: bytes, mime_type: str, filename: str, category_hint: str) -> tuple[dict, str]:
    fb_cat, fb_grade, fb_reason = smart_fallback_category(filename, category_hint, image_bytes)
    fallback = {"category": fb_cat, "grade": fb_grade, "confidence": 0.90, "reason": fb_reason}

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or category_hint in CATEGORY_META:
        return fallback, "fallback_or_selected"

    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        prompt = (
            "Return ONLY valid JSON with keys: category ('textile_offcuts'|'pet_bottles'|'metal_scrap'|'source_reduction'|'residual_waste'), "
            "grade ('A'|'B'|'C'), confidence (0-1 float), reason (short string)."
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[types.Part.from_bytes(data=image_bytes, mime_type=mime_type or "image/jpeg"), prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        parsed = json.loads(resp.text)
        category = parsed.get("category") if parsed.get("category") in CATEGORY_META else fb_cat
        grade = parsed.get("grade") if parsed.get("grade") in {"A", "B", "C"} else fb_grade
        confidence = round(min(max(float(parsed.get("confidence", 0.9)), 0.0), 1.0), 2)
        reason = str(parsed.get("reason") or fb_reason)
        return {"category": category, "grade": grade, "confidence": confidence, "reason": reason}, "gemini_live"
    except Exception as exc:
        fallback["reason"] = f"Fallback ({type(exc).__name__}): {fb_reason}"
        return fallback, "fallback_or_selected"


def pick_recycler(category: str, area: str) -> tuple[str, str]:
    meta = CATEGORY_META[category]
    route_target = meta["route"]
    conn = get_conn()
    row = conn.execute("SELECT name FROM recyclers WHERE specialty = ? AND area = ? LIMIT 1", (category, area)).fetchone()
    if not row:
        row = conn.execute("SELECT name FROM recyclers WHERE specialty = ? LIMIT 1", (category,)).fetchone()
    conn.close()
    default_name = {
        "Recycler Dispatch": "Surjani Textile Aggregator",
        "Community Reduction": "Karachi Refill & Zero-Waste Desk",
        "Municipal Crew": "KMC Ward Dispatch Desk",
    }[route_target]
    return route_target, (row["name"] if row else default_name)


@app.get("/", response_class=HTMLResponse)
def serve_ui():
    return HTML_PAGE


@app.post("/report-waste")
async def report_waste(
    file: UploadFile = File(...),
    area: str = Form("Surjani Town"),
    source_type: str = Form("household"),
    category_hint: str = Form("auto"),
    measure_mode: str = Form("quantity"),
    measure_value: float = Form(1.0),
):
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty image upload")

    ai_result, mode = classify_with_gemini_or_fallback(
        image_bytes, file.content_type or "image/jpeg", file.filename or "", category_hint
    )
    category = ai_result["category"]
    meta = CATEGORY_META[category]
    category_label = meta["label"]
    pillar = meta["pillar"]
    grade = "C" if category == "residual_waste" else ai_result["grade"]
    rate_per_kg = RATE_TABLE_RS_PER_KG.get((category, grade), 0)

    unit_info = UNIT_ESTIMATES[category]
    unit_label = unit_info["unit_label"]
    unit_price_rs = max(1, round(unit_info["kg_per_unit"] * rate_per_kg)) if rate_per_kg > 0 else 0

    safe_val = max(0.1, float(measure_value))
    if measure_mode == "quantity":
        est_kg = round(safe_val * unit_info["kg_per_unit"], 2)
    else:
        est_kg = round(safe_val, 2)

    est_value_rs = int(round(est_kg * rate_per_kg))
    if rate_per_kg > 0 and est_value_rs < 1:
        est_value_rs = 1

    route_target, recycler_name = pick_recycler(category, area)
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO tickets (
            area, source_type, category, category_label, pillar, grade, confidence, est_kg,
            rate_per_kg, unit_label, unit_price_rs, est_value_rs, reason,
            route_target, recycler_name, status, is_seed, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'New', 0, ?)
        """,
        (
            area, source_type, category, category_label, pillar, grade, ai_result["confidence"],
            est_kg, rate_per_kg, unit_label, unit_price_rs, est_value_rs,
            ai_result["reason"], route_target, recycler_name, now,
        ),
    )
    ticket_id = cur.lastrowid
    conn.commit()
    ticket = dict(conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone())
    conn.close()
    return JSONResponse({"mode": mode, "ticket": ticket})


@app.get("/dispatch-board")
def dispatch_board(view: str = "all"):
    conn = get_conn()
    view_map = {
        "reduce": "WHERE pillar = 'Reduce'",
        "reuse": "WHERE pillar = 'Reuse'",
        "recycle": "WHERE pillar = 'Recycle'",
        "municipal": "WHERE pillar = 'Municipal'",
    }
    where_sql = view_map.get(view, "")
    rows = conn.execute(f"SELECT * FROM tickets {where_sql} ORDER BY id DESC").fetchall()
    all_rows = conn.execute("SELECT * FROM tickets").fetchall()
    recyclers = [dict(r) for r in conn.execute("SELECT * FROM recyclers").fetchall()]
    conn.close()
    return {
        "kpis": {
            "est_kg_diverted": round(sum(r["est_kg"] for r in all_rows), 2),
            "est_value_rs": sum(r["est_value_rs"] for r in all_rows),
            "tickets_resolved": sum(1 for r in all_rows if r["status"] == "Collected"),
            "total_tickets": len(all_rows),
        },
        "tickets": [dict(r) for r in rows],
        "recyclers": recyclers,
    }


@app.patch("/tickets/{ticket_id}/status")
def update_status(ticket_id: int, status: str):
    if status not in {"New", "Assigned", "Collected"}:
        raise HTTPException(status_code=400, detail="Invalid status")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE tickets SET status = ? WHERE id = ?", (status, ticket_id))
    conn.commit()
    row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return dict(row)