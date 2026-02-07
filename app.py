from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_from_directory

from engine.vision_calories import analyze_image_calories

load_dotenv()

APP_ROOT = Path(__file__).parent.resolve()
DATA_DIR = APP_ROOT / "data"
UPLOADS_DIR = APP_ROOT / "uploads"
DB_PATH = DATA_DIR / "app.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

PORT = int(os.environ.get("PORT", "8888"))

app = Flask(__name__, static_folder="static", template_folder="templates")


def db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def db_init() -> None:
    conn = db_connect()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            date TEXT NOT NULL,
            meal_tag TEXT,
            image_path TEXT,
            items_json TEXT NOT NULL,
            total_kcal INTEGER NOT NULL,
            notes TEXT,
            model TEXT
        )
        """
    )
    conn.commit()
    conn.close()


db_init()


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify(
        {
            "ok": True,
            "time": datetime.now().isoformat(timespec="seconds"),
            "has_key": bool(os.environ.get("OPENAI_API_KEY")),
            "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        }
    )


def _today_date() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _guess_mime(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".webp"):
        return "image/webp"
    return "image/jpeg"


@app.post("/api/upload")
def api_upload():
    if "image" not in request.files:
        return jsonify({"error": "未找到上传字段 image（multipart/form-data）"}), 400

    f = request.files["image"]
    if not f or not f.filename:
        return jsonify({"error": "文件为空"}), 400

    meal_tag = (request.form.get("meal_tag") or "").strip()

    date_str = _today_date()
    ts = datetime.now().isoformat(timespec="seconds")

    day_dir = UPLOADS_DIR / date_str
    day_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(f.filename).suffix.lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
        ext = ".jpg"

    file_id = str(uuid.uuid4())
    save_path = day_dir / f"{file_id}{ext}"
    image_bytes = f.read()
    if not image_bytes:
        return jsonify({"error": "读取图片失败"}), 400

    save_path.write_bytes(image_bytes)
    mime = _guess_mime(save_path.name)

    try:
        result = analyze_image_calories(image_bytes=image_bytes, mime=mime)
    except Exception as e:
        return jsonify({"error": f"分析失败：{e}"}), 500

    items = result.get("items", [])
    total_kcal = int(result.get("total_kcal", 0) or 0)
    notes = str(result.get("notes", "") or "").strip()
    model = str(result.get("model", "") or "")

    conn = db_connect()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO entries (ts, date, meal_tag, image_path, items_json, total_kcal, notes, model)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ts,
            date_str,
            meal_tag,
            str(save_path.relative_to(APP_ROOT)).replace("\\", "/"),
            json.dumps(items, ensure_ascii=False),
            total_kcal,
            notes,
            model,
        ),
    )
    entry_id = cur.lastrowid
    conn.commit()
    conn.close()

    return jsonify(
        {
            "id": entry_id,
            "ts": ts,
            "date": date_str,
            "meal_tag": meal_tag,
            "image_path": str(save_path.relative_to(APP_ROOT)).replace("\\", "/"),
            "items": items,
            "total_kcal": total_kcal,
            "notes": notes,
            "model": model,
        }
    )


@app.get("/api/summary")
def api_summary():
    date_str = (request.args.get("date") or "").strip() or _today_date()

    conn = db_connect()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, ts, date, meal_tag, image_path, items_json, total_kcal, notes, model
        FROM entries
        WHERE date = ?
        ORDER BY id DESC
        """,
        (date_str,),
    )
    rows = cur.fetchall()
    conn.close()

    entries: List[Dict[str, Any]] = []
    total = 0
    for r in rows:
        try:
            items = json.loads(r["items_json"])
        except Exception:
            items = []
        entries.append(
            {
                "id": r["id"],
                "ts": r["ts"],
                "date": r["date"],
                "meal_tag": r["meal_tag"] or "",
                "image_path": r["image_path"] or "",
                "items": items,
                "total_kcal": int(r["total_kcal"] or 0),
                "notes": r["notes"] or "",
                "model": r["model"] or "",
            }
        )
        total += int(r["total_kcal"] or 0)

    return jsonify({"date": date_str, "total_kcal": total, "entries": entries})


@app.get("/uploads/<path:filename>")
def uploaded_file(filename: str):
    return send_from_directory(str(UPLOADS_DIR), filename)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, debug=True)
