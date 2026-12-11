# language: Python, file: db.py
# SQLite через Railway volume (путь /data/vo1d.db)
import aiosqlite, os, secrets, time, json

DB_PATH = os.environ.get("DB_PATH", "/data/vo1d.db")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "6658790377"))
PRICE = {"month": 200, "half": 500, "year": 1200}

async def init():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as d:
        await d.executescript("""
        CREATE TABLE IF NOT EXISTS codes(
            code TEXT PRIMARY KEY, created REAL, used REAL,
            user_id INTEGER, plan TEXT, expires REAL
        );
        CREATE TABLE IF NOT EXISTS drained(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL,
            ip TEXT, ua TEXT, path TEXT, tdata TEXT, sig TEXT
        );
        CREATE TABLE IF NOT EXISTS pending(
            user_id INTEGER PRIMARY KEY, plan TEXT, ts REAL
        );
        """)
        await d.commit()

async def gen_codes(n: int = 100) -> list[str]:
    out = []
    async with aiosqlite.connect(DB_PATH) as d:
        for _ in range(n):
            while True:
                code = f"{secrets.randbelow(10000):04d}"
                cur = await d.execute("SELECT 1 FROM codes WHERE code=?", (code,))
                if not await cur.fetchone():
                    break
            await d.execute("INSERT INTO codes VALUES(?,?,?,?,?,?)",
                            (code, time.time(), None, None, None, None))
            out.append(code)
        await d.commit()
    return out

async def redeem(code: str, user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as d:
        cur = await d.execute("SELECT * FROM codes WHERE code=? AND used IS NULL", (code,))
        row = await cur.fetchone()
        if not row:
            return None
        await d.execute("UPDATE codes SET used=?, user_id=? WHERE code=?",
                        (time.time(), user_id, code))
        await d.commit()
    return {"ok": True, "code": code}

async def set_plan(code: str, plan: str):
    dur = {"month": 30, "half": 180, "year": 365}[plan]
    async with aiosqlite.connect(DB_PATH) as d:
        await d.execute("UPDATE codes SET plan=?, expires=? WHERE code=?",
                        (plan, time.time() + dur * 86400, code))
        await d.commit()

async def get_user(code: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as d:
        cur = await d.execute("SELECT * FROM codes WHERE code=?", (code,))
        row = await cur.fetchone()
    if not row:
        return None
    return {"code": row[0], "user_id": row[3], "plan": row[4], "expires": row[5]}

async def add_drained(rec: dict):
    async with aiosqlite.connect(DB_PATH) as d:
        await d.execute(
            "INSERT INTO drained(ts,ip,ua,path,tdata,sig) VALUES(?,?,?,?,?,?)",
            (rec["ts"], rec["ip"], rec["ua"], rec["path"],
             json.dumps(rec.get("tdata"), ensure_ascii=False), rec["sig"]))
        await d.commit()

async def list_drained(limit: int = 200) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as d:
        cur = await d.execute(
            "SELECT id,ts,ip,ua,path,tdata FROM drained ORDER BY id DESC LIMIT ?",
            (limit,))
        rows = await cur.fetchall()
    return [{"id": r[0], "ts": r[1], "ip": r[2], "ua": r[3],
             "path": r[4], "tdata": r[5]} for r in rows]

async def pending_add(user_id: int, plan: str):
    async with aiosqlite.connect(DB_PATH) as d:
        await d.execute("INSERT OR REPLACE INTO pending VALUES(?,?,?)",
                        (user_id, plan, time.time()))
        await d.commit()

async def pending_pop(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as d:
        cur = await d.execute("SELECT * FROM pending WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if row:
            await d.execute("DELETE FROM pending WHERE user_id=?", (user_id,))
            await d.commit()
    return {"user_id": row[0], "plan": row[1]} if row else None
