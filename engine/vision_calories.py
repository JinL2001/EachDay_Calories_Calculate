\
from __future__ import annotations

import base64
import json
import os
import re
from typing import Any, Dict, List

from openai import OpenAI


def _client() -> OpenAI:
    return OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))


def _data_url(image_bytes: bytes, mime: str) -> str:
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def _extract_json(text: str) -> Dict[str, Any]:
    if not text:
        raise ValueError("empty response")

    # Strip code fences
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*```$", "", t).strip()

    try:
        return json.loads(t)
    except Exception:
        pass

    start = t.find("{")
    end = t.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("no json object found")
    return json.loads(t[start:end + 1])


def _coerce_int(x: Any, default: int = 0) -> int:
    try:
        if isinstance(x, bool):
            return default
        if isinstance(x, (int, float)):
            return int(round(x))
        s = str(x).strip()
        s = re.sub(r"[^\d\.\-]", "", s)
        if s in ("", "-", "."):
            return default
        return int(round(float(s)))
    except Exception:
        return default


def _clamp(n: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, n))


def analyze_image_calories(image_bytes: bytes, mime: str = "image/jpeg", model: str | None = None) -> Dict[str, Any]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return {"items": [], "total_kcal": 0, "notes": "未配置 OPENAI_API_KEY：无法调用模型分析。", "model": ""}

    model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    system = (
        "你是一个营养估算助手。根据食物照片估算食物名称、份量(克)和热量(kcal)。\n"
        "要求：\n"
        "1) 全程中文；2) 只输出严格 JSON（不要解释、不要 markdown、不要代码块）；\n"
        "3) 允许粗略估算，克数误差 100g 左右也可以；\n"
        "4) 看不清时给最可能猜测，并降低 confidence。\n"
    )

    prompt = (
        "请分析这张食物照片，输出 JSON：\n"
        "{\n"
        '  "items": [\n'
        '    {"name": "食物名称", "estimated_grams": 200, "kcal": 350, "kcal_low": 280, "kcal_high": 450, "confidence": 0.65}\n'
        "  ],\n"
        '  "total_kcal": 350,\n'
        '  "notes": "一句简短中文备注（可空）"\n'
        "}\n"
        "字段说明：items 可以有多项；total_kcal 是 kcal 合计；confidence 0~1。\n"
    )

    client = _client()
    data_url = _data_url(image_bytes, mime)

    resp = client.chat.completions.create(
        model=model,
        temperature=0.2,
        max_tokens=650,
        messages=[
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
    )

    text = (resp.choices[0].message.content or "").strip()
    parsed = _extract_json(text)

    items_in = parsed.get("items", []) if isinstance(parsed, dict) else []
    items_out: List[Dict[str, Any]] = []
    total = 0

    if isinstance(items_in, list):
        for it in items_in:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name", "")).strip() or "未知食物"
            grams = _clamp(_coerce_int(it.get("estimated_grams", 0), 0), 0, 3000)
            kcal = _clamp(_coerce_int(it.get("kcal", 0), 0), 0, 5000)
            low = _clamp(_coerce_int(it.get("kcal_low", kcal), kcal), 0, 5000)
            high = _clamp(_coerce_int(it.get("kcal_high", kcal), kcal), 0, 5000)
            if low > high:
                low, high = high, low
            conf = it.get("confidence", 0.5)
            try:
                conf = float(conf)
            except Exception:
                conf = 0.5
            conf = max(0.0, min(1.0, conf))

            items_out.append(
                {
                    "name": name,
                    "estimated_grams": grams,
                    "kcal": kcal,
                    "kcal_low": low,
                    "kcal_high": high,
                    "confidence": round(conf, 2),
                }
            )
            total += kcal

    total_kcal = _coerce_int(parsed.get("total_kcal", total), total)
    if total_kcal <= 0 and total > 0:
        total_kcal = total

    notes = str(parsed.get("notes", "") or "").strip()

    return {"items": items_out, "total_kcal": total_kcal, "notes": notes, "model": model}
