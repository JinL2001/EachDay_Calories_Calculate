# Calorie Cam MVP (食物照片热量估算 + 自动记录)

一个本地可跑的 PoC：上传食物照片 → LLM 估算食物/克数/热量（中文）→ 写入 SQLite → 当天汇总。  
**强调：估算即可，不追求准确。**

## 运行（Windows / macOS / Linux）
1) 安装依赖（建议 venv）
```bash
python -m venv .venv
# Windows PowerShell 激活可能被策略禁用：可跳过激活，直接用 .venv\Scripts\python.exe 运行
python -m pip install -r requirements.txt
```

2) 配置 API Key  
复制 `.env.example` 为 `.env`，填入：
```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
PORT=8888
```

3) 启动
```bash
python app.py
```
打开： http://127.0.0.1:8888

## API
- `POST /api/upload` (multipart/form-data: image=文件, meal_tag=可选)
- `GET /api/summary?date=YYYY-MM-DD`（不传 date 默认今天）
- `GET /api/health`

## SQLite 表结构
数据库文件：`data/app.db`  
表：`entries`
- id (INTEGER, PK)
- ts (TEXT, ISO 时间)
- date (TEXT, YYYY-MM-DD)
- meal_tag (TEXT)
- image_path (TEXT)
- items_json (TEXT)  # JSON string
- total_kcal (INTEGER)
- notes (TEXT)
- model (TEXT)

### 用 Python 读数据库
```python
import sqlite3, json
conn = sqlite3.connect("data/app.db")
cur = conn.cursor()
cur.execute("SELECT date, total_kcal, items_json FROM entries ORDER BY id DESC LIMIT 5")
for date, total, items_json in cur.fetchall():
    items = json.loads(items_json)
    print(date, total, items)
conn.close()
```

### 直接 SQL 汇总（每日总热量）
```sql
SELECT date, SUM(total_kcal) AS day_total_kcal
FROM entries
GROUP BY date
ORDER BY date DESC;
```
