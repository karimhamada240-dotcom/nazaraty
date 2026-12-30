"""طبقة الداتابيز لبرنامج نظاراتي (SQLite) - من غير أي اعتماد على واجهة الرسوم."""
import sqlite3
from datetime import date
from pathlib import Path

DRAFT, CONFIRMED, AT_LAB, READY, DELIVERED, CANCELLED = (
    "مسودة", "مؤكد", "في المعمل", "جاهز", "تم التسليم", "ملغي")
ALL_STATUSES = [DRAFT, CONFIRMED, AT_LAB, READY, DELIVERED, CANCELLED]

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, phone TEXT, address TEXT, notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS frames(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE, brand TEXT, color TEXT, size TEXT,
    cost_price REAL DEFAULT 0, sell_price REAL NOT NULL DEFAULT 0,
    qty INTEGER NOT NULL DEFAULT 0, min_qty INTEGER DEFAULT 1, notes TEXT);
CREATE TABLE IF NOT EXISTS exams(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    exam_date TEXT NOT NULL,
    r_sph REAL, r_cyl REAL, r_axis INTEGER, r_add REAL,
    l_sph REAL, l_cyl REAL, l_axis INTEGER, l_add REAL,
    pd REAL, notes TEXT);
CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    exam_id INTEGER REFERENCES exams(id) ON DELETE SET NULL,
    frame_id INTEGER REFERENCES frames(id),
    order_date TEXT NOT NULL, due_date TEXT, received_date TEXT,
    status TEXT NOT NULL DEFAULT 'مسودة',
    frame_price REAL DEFAULT 0, lens_desc TEXT, lab_name TEXT,
    lens_price REAL DEFAULT 0, lens_cost REAL DEFAULT 0,
    discount REAL DEFAULT 0, notes TEXT);
CREATE TABLE IF NOT EXISTS payments(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    pay_date TEXT NOT NULL, amount REAL NOT NULL, note TEXT);
"""

ORDER_SELECT = """
SELECT o.*, c.name AS customer_name, c.phone AS phone, f.code AS frame_code,
       f.brand AS frame_brand, f.cost_price AS frame_cost,
       (o.frame_price + o.lens_price - o.discount) AS total,
       COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.order_id = o.id), 0) AS paid
FROM orders o
JOIN customers c ON c.id = o.customer_id
LEFT JOIN frames f ON f.id = o.frame_id
"""


def today():
    return date.today().isoformat()


class DB:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- أدوات عامة ----------
    def q(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.conn.execute(sql, args).fetchone()

    def run(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid

    def backup(self, folder, keep=30):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / f"nazaraty-{today()}.db"
        out = sqlite3.connect(dst)
        try:
            self.conn.backup(out)
        finally:
            out.close()
        for old in sorted(folder.glob("nazaraty-*.db"))[:-keep]:
            old.unlink()
        return dst

    # ---------- العملاء ----------
    def customers(self, search=""):
        like = f"%{search}%"
        return self.q("""
            SELECT c.*, 
              (SELECT COUNT(*) FROM orders o WHERE o.customer_id=c.id AND o.status!=?) AS orders_count,
              COALESCE((SELECT SUM(o.frame_price+o.lens_price-o.discount)
                        FROM orders o WHERE o.customer_id=c.id AND o.status NOT IN (?,?)),0)
              - COALESCE((SELECT SUM(p.amount) FROM payments p JOIN orders o ON o.id=p.order_id
                        WHERE o.customer_id=c.id AND o.status NOT IN (?,?)),0) AS due
            FROM customers c
            WHERE c.name LIKE ? OR c.phone LIKE ?
            ORDER BY c.name""", (CANCELLED, DRAFT, CANCELLED, DRAFT, CANCELLED, like, like))

    def customer(self, cid):
        return self.one("SELECT * FROM customers WHERE id=?", (cid,))

    def save_customer(self, cid, name, phone, address, notes):
        if cid:
            self.run("UPDATE customers SET name=?, phone=?, address=?, notes=? WHERE id=?",
                     (name, phone, address, notes, cid))
            return cid
        return self.run("INSERT INTO customers(name,phone,address,notes) VALUES(?,?,?,?)",
                        (name, phone, address, notes))

    def delete_customer(self, cid):
        self.run("DELETE FROM customers WHERE id=?", (cid,))

    # ---------- الفريمات (المخزون) ----------
    def frames(self, search=""):
        like = f"%{search}%"
        return self.q("""SELECT * FROM frames
                         WHERE code LIKE ? OR brand LIKE ? OR color LIKE ?
                         ORDER BY code""", (like, like, like))

    def frame(self, fid):
        return self.one("SELECT * FROM frames WHERE id=?", (fid,))

    def frame_by_code(self, code):
        return self.one("SELECT * FROM frames WHERE lower(code)=lower(?)", ((code or "").strip(),))

    def save_frame(self, fid, code, brand, color, size, cost, sell, qty, min_qty, notes):
        if fid:
            self.run("""UPDATE frames SET code=?, brand=?, color=?, size=?, cost_price=?,
                        sell_price=?, qty=?, min_qty=?, notes=? WHERE id=?""",
                     (code, brand, color, size, cost, sell, qty, min_qty, notes, fid))
            return fid
        return self.run("""INSERT INTO frames(code,brand,color,size,cost_price,sell_price,qty,min_qty,notes)
                           VALUES(?,?,?,?,?,?,?,?,?)""",
                        (code, brand, color, size, cost, sell, qty, min_qty, notes))

    def add_stock(self, fid, n):
        self.run("UPDATE frames SET qty = qty + ? WHERE id=?", (n, fid))

    def delete_frame(self, fid):
        self.run("DELETE FROM frames WHERE id=?", (fid,))

    def low_stock(self):
        return self.q("SELECT * FROM frames WHERE qty <= COALESCE(min_qty,0) ORDER BY qty, code")

    # ---------- الكشوفات ----------
    def exams(self, cid):
        return self.q("SELECT * FROM exams WHERE customer_id=? ORDER BY exam_date DESC, id DESC", (cid,))

    def exam(self, eid):
        return self.one("SELECT * FROM exams WHERE id=?", (eid,))

    def save_exam(self, eid, cid, d, r, l, pd, notes):
        """r و l: (sph, cyl, axis, add)"""
        vals = (d, *r, *l, pd, notes)
        if eid:
            self.run("""UPDATE exams SET exam_date=?, r_sph=?, r_cyl=?, r_axis=?, r_add=?,
                        l_sph=?, l_cyl=?, l_axis=?, l_add=?, pd=?, notes=? WHERE id=?""", (*vals, eid))
            return eid
        return self.run("""INSERT INTO exams(exam_date,r_sph,r_cyl,r_axis,r_add,l_sph,l_cyl,l_axis,l_add,pd,notes,customer_id)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (*vals, cid))

    def delete_exam(self, eid):
        self.run("DELETE FROM exams WHERE id=?", (eid,))

    # ---------- الطلبات ----------
    def orders(self, search="", status=None):
        sql, args = ORDER_SELECT + " WHERE 1=1", []
        if search:
            sql += " AND (c.name LIKE ? OR c.phone LIKE ? OR CAST(o.id AS TEXT)=?)"
            args += [f"%{search}%", f"%{search}%", search.strip()]
        if status:
            sql += " AND o.status=?"
            args.append(status)
        return self.q(sql + " ORDER BY o.id DESC", args)

    def orders_of(self, cid):
        return self.q(ORDER_SELECT + " WHERE o.customer_id=? ORDER BY o.id DESC", (cid,))

    def order(self, oid):
        return self.one(ORDER_SELECT + " WHERE o.id=?", (oid,))

    def save_order(self, oid, **f):
        """f: customer_id, exam_id, frame_id, order_date, due_date, frame_price, lens_desc,
        lab_name, lens_price, lens_cost, discount, notes"""
        cols = ["customer_id", "exam_id", "frame_id", "order_date", "due_date", "frame_price",
                "lens_desc", "lab_name", "lens_price", "lens_cost", "discount", "notes"]
        if oid:
            old = self.order(oid)
            if old["status"] != DRAFT:      # الفريم بيتقفل بعد التأكيد عشان المخزون
                f["frame_id"] = old["frame_id"]
            sets = ", ".join(f"{c}=?" for c in cols)
            self.run(f"UPDATE orders SET {sets} WHERE id=?", [f.get(c) for c in cols] + [oid])
            return oid
        names = ", ".join(cols)
        marks = ", ".join("?" for _ in cols)
        return self.run(f"INSERT INTO orders({names}) VALUES({marks})", [f.get(c) for c in cols])

    def confirm_order(self, oid):
        o = self.order(oid)
        if o["status"] != DRAFT:
            raise ValueError("الطلب ده مؤكد بالفعل أو ملغي.")
        if o["frame_id"]:
            fr = self.frame(o["frame_id"])
            if fr["qty"] <= 0:
                raise ValueError(f"الفريم {fr['code']} الكمية بتاعته صفر في المخزون.")
            self.conn.execute("UPDATE frames SET qty = qty - 1 WHERE id=?", (o["frame_id"],))
        self.conn.execute("UPDATE orders SET status=? WHERE id=?", (CONFIRMED, oid))
        self.conn.commit()

    def set_status(self, oid, status):
        o = self.order(oid)
        if status not in (CONFIRMED, AT_LAB, READY, DELIVERED):
            raise ValueError("استخدم إجراءات التأكيد أو الإلغاء للحفاظ على المخزون.")
        if o["status"] in (DRAFT, CANCELLED):
            raise ValueError("لازم تأكد الطلب الأول (والطلب الملغي مينفعش يتغير).")
        received = today() if status == DELIVERED else None
        self.run("UPDATE orders SET status=?, received_date=? WHERE id=?", (status, received, oid))

    def cancel_order(self, oid):
        o = self.order(oid)
        if o["status"] in (CANCELLED, DELIVERED):
            raise ValueError("مينفعش تلغي طلب ملغي أو تم تسليمه.")
        if o["status"] != DRAFT and o["frame_id"]:
            self.conn.execute("UPDATE frames SET qty = qty + 1 WHERE id=?", (o["frame_id"],))
        self.conn.execute("UPDATE orders SET status=? WHERE id=?", (CANCELLED, oid))
        self.conn.commit()

    def delete_order(self, oid):
        if self.order(oid)["status"] not in (DRAFT, CANCELLED):
            raise ValueError("المسموح تحذف المسودات والطلبات الملغية بس.")
        self.run("DELETE FROM orders WHERE id=?", (oid,))

    # ---------- الدفعات ----------
    def payments(self, oid):
        return self.q("SELECT * FROM payments WHERE order_id=? ORDER BY pay_date, id", (oid,))

    def add_payment(self, oid, amount, d=None, note=""):
        o = self.order(oid)
        if o is None or o["status"] == CANCELLED:
            raise ValueError("لا يمكن تسجيل دفعة لطلب ملغي أو غير موجود.")
        if amount <= 0:
            raise ValueError("المبلغ لازم يكون أكبر من صفر.")
        if amount > o["total"] - o["paid"] + 0.005:
            raise ValueError("المبلغ أكبر من المتبقي على الطلب.")
        self.run("INSERT INTO payments(order_id,pay_date,amount,note) VALUES(?,?,?,?)",
                 (oid, d or today(), amount, note))

    # ---------- التقارير ----------
    def report(self, d1, d2):
        live = (DRAFT, CANCELLED)
        s = self.one("""
            SELECT COUNT(*) AS n,
                   COALESCE(SUM(frame_price+lens_price-discount),0) AS sales,
                   COALESCE(SUM(lens_cost),0) AS lens_cost,
                   COALESCE(SUM(CASE WHEN o.frame_id IS NOT NULL THEN
                        (SELECT cost_price FROM frames f WHERE f.id=o.frame_id) ELSE 0 END),0) AS frame_cost
            FROM orders o WHERE status NOT IN (?,?) AND order_date BETWEEN ? AND ?""", (*live, d1, d2))
        collected = self.one("""SELECT COALESCE(SUM(p.amount),0) AS v FROM payments p
                                JOIN orders o ON o.id=p.order_id
                                WHERE o.status!=? AND p.pay_date BETWEEN ? AND ?""",
                             (CANCELLED, d1, d2))["v"]
        outstanding = self.one("""
            SELECT COALESCE(SUM(o.frame_price+o.lens_price-o.discount),0)
                 - COALESCE((SELECT SUM(p.amount) FROM payments p JOIN orders x ON x.id=p.order_id
                             WHERE x.status NOT IN (?,?)),0) AS v
            FROM orders o WHERE o.status NOT IN (?,?)""", (*live, *live))["v"]
        return {"count": s["n"], "sales": s["sales"], "collected": collected,
                "lens_cost": s["lens_cost"], "frame_cost": s["frame_cost"],
                "profit": s["sales"] - s["lens_cost"] - s["frame_cost"],
                "outstanding": outstanding}

    # ---------- ملخص سريع للوحة ----------
    def summary(self):
        t = today()
        cnt = lambda sql, a=(): self.one(sql, a)["c"]
        return {
            "ready": cnt("SELECT COUNT(*) c FROM orders WHERE status=?", (READY,)),
            "in_progress": cnt("SELECT COUNT(*) c FROM orders WHERE status IN (?,?)", (CONFIRMED, AT_LAB)),
            "late": cnt("""SELECT COUNT(*) c FROM orders WHERE status IN (?,?)
                           AND due_date IS NOT NULL AND due_date < ?""", (CONFIRMED, AT_LAB, t)),
            "outstanding": self.report(t, t)["outstanding"],
        }
