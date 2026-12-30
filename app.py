"""برنامج إدارة محل نظارات - نظاراتي  (PySide6 + SQLite)"""
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QCompleter, QDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QTabWidget,
    QTextEdit, QVBoxLayout, QWidget)

import db as dbm
from config import SHOP_NAME, CURRENCY
from db import DB, DRAFT, CONFIRMED, AT_LAB, READY, DELIVERED, CANCELLED, ALL_STATUSES
from invoice import preview_invoice
from ui_common import (
    Card, MoneyField, NumEdit, TINT_AMBER, TINT_GREEN, TINT_GREY, TINT_RED, apply_theme, btn,
    date_edit, fill_table, fmt_d, make_table, money, need_selection, norm_code, qdate, resource, sign,
    warn)

DATA_DIR = Path(os.environ.get("NAZARATY_DATA", Path.home() / "Nazaraty-Demo"))
DB_PATH = DATA_DIR / "nazaraty.db"
BACKUP_DIR = DATA_DIR / "backups"


def button_row(*buttons):
    row = QHBoxLayout()
    for b in buttons:
        row.addWidget(b)
    row.addStretch()
    return row


def section_label(text):
    l = QLabel(text)
    l.setObjectName("section")
    return l


# ===================== العملاء =====================
class CustomerDialog(QDialog):
    def __init__(self, db, cid=None, parent=None):
        super().__init__(parent)
        self.db, self.cid = db, cid
        self.setWindowTitle("بيانات العميل")
        self.setMinimumWidth(440)
        self.name, self.phone, self.address = QLineEdit(), QLineEdit(), QLineEdit()
        self.address.setPlaceholderText("اختياري")
        self.notes = QTextEdit()
        self.notes.setFixedHeight(70)
        form = QFormLayout()
        form.setSpacing(12)
        form.addRow("الاسم *", self.name)
        form.addRow("رقم التليفون", self.phone)
        form.addRow("العنوان", self.address)
        form.addRow("ملاحظات", self.notes)
        if cid:
            c = db.customer(cid)
            self.name.setText(c["name"])
            self.phone.setText(c["phone"] or "")
            self.address.setText(c["address"] or "")
            self.notes.setPlainText(c["notes"] or "")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.addLayout(form)
        lay.addLayout(button_row(btn("حفظ", self.save, "primary"), btn("إلغاء", self.reject)))

    def save(self):
        if not self.name.text().strip():
            return warn(self, "اكتب اسم العميل.")
        self.cid = self.db.save_customer(self.cid, self.name.text().strip(), self.phone.text().strip(),
                                         self.address.text().strip(), self.notes.toPlainText().strip())
        self.accept()


class ExamDialog(QDialog):
    def __init__(self, db, cid, eid=None, parent=None):
        super().__init__(parent)
        self.db, self.cid, self.eid = db, cid, eid
        self.setWindowTitle("كشف نظر")
        self.setMinimumWidth(560)
        self.date = date_edit()

        # الجدول بالإنجليزي ومن الشمال لليمين زي أي روشتة
        grid_w = QWidget()
        grid_w.setLayoutDirection(Qt.LeftToRight)
        grid = QGridLayout(grid_w)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for c, h in enumerate(["SPH", "CYL", "AXIS", "ADD"], start=1):
            lab = QLabel(h)
            lab.setObjectName("gridHead")
            lab.setAlignment(Qt.AlignCenter)
            grid.addWidget(lab, 0, c)
        self.eye = {}
        for r, (key, label) in enumerate([("r", "RIGHT (R)"), ("l", "LEFT (L)")], start=1):
            sph = NumEdit(2, True, 0.25, -30, 30, plus=True)
            cyl = NumEdit(2, True, 0.25, -15, 15, plus=True)
            ax = NumEdit(0, False, 1, 0, 180)
            add = NumEdit(2, True, 0.25, 0, 5, plus=True)
            self.eye[key] = (sph, cyl, ax, add)
            name = QLabel(label)
            name.setStyleSheet("font-weight:bold;")
            grid.addWidget(name, r, 0)
            for c, w in enumerate((sph, cyl, ax, add), start=1):
                grid.addWidget(w, r, c)

        self.pd = NumEdit(1, False, 0.5, 0, 90)
        self.pd.setFixedWidth(110)
        pd_row = QHBoxLayout()
        pd_row.addWidget(self.pd)
        pd_row.addWidget(QLabel("mm"))
        pd_row.addStretch()
        self.notes = QLineEdit()
        form = QFormLayout()
        form.setSpacing(12)
        form.addRow("تاريخ الكشف", self.date)
        form.addRow("PD", pd_row)
        form.addRow("ملاحظات", self.notes)

        if eid:
            e = db.exam(eid)
            self.date.setDate(qdate(e["exam_date"]))
            for k in "rl":
                sph, cyl, ax, add = self.eye[k]
                sph.setValue(e[f"{k}_sph"])
                cyl.setValue(e[f"{k}_cyl"])
                ax.setValue(e[f"{k}_axis"])
                add.setValue(e[f"{k}_add"])
            self.pd.setValue(e["pd"])
            self.notes.setText(e["notes"] or "")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(14)
        lay.addLayout(form)
        lay.addWidget(grid_w)
        lay.addLayout(button_row(btn("حفظ", self.save, "primary"), btn("إلغاء", self.reject)))

    def save(self):
        def eye(k):
            sph, cyl, ax, add = self.eye[k]
            a = ax.value()
            return (sph.value(), cyl.value(), None if a is None else int(a), add.value())
        self.eid = self.db.save_exam(self.eid, self.cid, self.date.date().toString("yyyy-MM-dd"),
                                     eye("r"), eye("l"), self.pd.value(), self.notes.text().strip())
        self.accept()


class CustomerFile(QDialog):
    """ملف العميل: بياناته + كشوفاته + سجل طلباته"""

    def __init__(self, db, cid, parent=None):
        super().__init__(parent)
        self.db, self.cid = db, cid
        self.resize(1020, 680)
        self.header = QLabel()
        self.header.setStyleSheet("font-size:16px; padding:6px 2px;")
        self.exams_t = make_table(["التاريخ", "R SPH", "R CYL", "R AXIS", "R ADD",
                                   "L SPH", "L CYL", "L AXIS", "L ADD", "PD", "ملاحظات"])
        self.orders_t = make_table(["رقم", "تاريخ الطلب", "الاستلام المتوقع", "الاستلام الفعلي",
                                    "الحالة", "الإجمالي", "المدفوع", "المتبقي"])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.addWidget(self.header)
        lay.addWidget(section_label("كشوفات النظر"))
        lay.addWidget(self.exams_t)
        lay.addLayout(button_row(btn("كشف جديد", self.new_exam, "primary"), btn("تعديل الكشف", self.edit_exam),
                                 btn("حذف الكشف", self.del_exam, "danger")))
        lay.addWidget(section_label("سجل المعاملات"))
        lay.addWidget(self.orders_t)
        lay.addLayout(button_row(btn("طلب جديد للعميل", self.new_order, "primary")))
        self.reload()

    def reload(self):
        c = self.db.customer(self.cid)
        self.setWindowTitle(f"ملف العميل - {c['name']}")
        self.header.setText(f"<b style='color:#D9B44A; font-size:20px'>{c['name']}</b> &nbsp;&nbsp; "
                            f"ت: {c['phone'] or '-'} &nbsp;&nbsp; العنوان: {c['address'] or '-'}")
        ex = self.db.exams(self.cid)
        fill_table(self.exams_t, [e["id"] for e in ex], [
            (e["exam_date"], sign(e["r_sph"]), sign(e["r_cyl"]), e["r_axis"], sign(e["r_add"]),
             sign(e["l_sph"]), sign(e["l_cyl"]), e["l_axis"], sign(e["l_add"]), e["pd"], e["notes"])
            for e in ex])
        od = self.db.orders_of(self.cid)
        fill_table(self.orders_t, [o["id"] for o in od], [
            (o["id"], o["order_date"], fmt_d(o["due_date"]), fmt_d(o["received_date"]), o["status"],
             money(o["total"]), money(o["paid"]), money(o["total"] - o["paid"])) for o in od])

    def new_exam(self):
        if ExamDialog(self.db, self.cid, parent=self).exec():
            self.reload()

    def edit_exam(self):
        eid = need_selection(self, self.exams_t, "كشف")
        if eid and ExamDialog(self.db, self.cid, eid, self).exec():
            self.reload()

    def del_exam(self):
        eid = need_selection(self, self.exams_t, "كشف")
        if eid and QMessageBox.question(self, "تأكيد", "حذف الكشف؟") == QMessageBox.Yes:
            self.db.delete_exam(eid)
            self.reload()

    def new_order(self):
        if OrderDialog(self.db, customer_id=self.cid, parent=self).exec():
            self.reload()


class CustomersTab(QWidget):
    def __init__(self, db, on_change):
        super().__init__()
        self.db, self.on_change = db, on_change
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو التليفون...")
        self.search.textChanged.connect(self.reload)
        self.t = make_table(["الاسم", "التليفون", "العنوان", "عدد الطلبات", "المتبقي عليه"])
        self.t.doubleClicked.connect(lambda _: self.open_file())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.addWidget(self.search)
        lay.addWidget(self.t)
        lay.addLayout(button_row(btn("عميل جديد", self.add, "primary"), btn("تعديل", self.edit),
                                 btn("ملف العميل / الكشوفات", self.open_file),
                                 btn("حذف", self.delete, "danger")))
        self.reload()

    def reload(self):
        rows = self.db.customers(self.search.text().strip())
        fill_table(self.t, [r["id"] for r in rows],
                   [(r["name"], r["phone"], r["address"], r["orders_count"], money(r["due"])) for r in rows],
                   [TINT_RED if r["due"] > 0.005 else None for r in rows])

    def add(self):
        if CustomerDialog(self.db, parent=self).exec():
            self.on_change()

    def edit(self):
        cid = need_selection(self, self.t, "عميل")
        if cid and CustomerDialog(self.db, cid, self).exec():
            self.on_change()

    def open_file(self):
        cid = need_selection(self, self.t, "عميل")
        if cid:
            CustomerFile(self.db, cid, self).exec()
            self.on_change()

    def delete(self):
        cid = need_selection(self, self.t, "عميل")
        if not cid or QMessageBox.question(self, "تأكيد", "حذف العميل وكل كشوفاته؟") != QMessageBox.Yes:
            return
        try:
            self.db.delete_customer(cid)
            self.on_change()
        except Exception:
            warn(self, "العميل ده عليه طلبات، مينفعش يتحذف.")


# ===================== المخزون (الفريمات) =====================
class FrameDialog(QDialog):
    def __init__(self, db, fid=None, parent=None):
        super().__init__(parent)
        self.db, self.fid = db, fid
        self.setWindowTitle("فريم")
        self.setMinimumWidth(430)
        self.code, self.brand, self.color, self.size = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.cost, self.sell = MoneyField(), MoneyField()
        self.qty = NumEdit(0, False, 1, 0, 100000)
        self.min_qty = NumEdit(0, False, 1, 0, 1000)
        self.min_qty.setValue(1)
        self.notes = QLineEdit()
        form = QFormLayout()
        form.setSpacing(12)
        form.addRow("كود الشنبر *", self.code)
        form.addRow("الماركة", self.brand)
        form.addRow("اللون", self.color)
        form.addRow("المقاس", self.size)
        form.addRow("سعر الشراء", self.cost)
        form.addRow("سعر البيع *", self.sell)
        form.addRow("الكمية", self.qty)
        form.addRow("حد التنبيه (أقل كمية)", self.min_qty)
        form.addRow("ملاحظات", self.notes)
        if fid:
            f = db.frame(fid)
            self.code.setText(f["code"])
            self.brand.setText(f["brand"] or "")
            self.color.setText(f["color"] or "")
            self.size.setText(f["size"] or "")
            self.cost.setValue(f["cost_price"])
            self.sell.setValue(f["sell_price"])
            self.qty.setValue(f["qty"])
            self.min_qty.setValue(f["min_qty"])
            self.notes.setText(f["notes"] or "")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.addLayout(form)
        lay.addLayout(button_row(btn("حفظ", self.save, "primary"), btn("إلغاء", self.reject)))

    def save(self):
        if not self.code.text().strip():
            return warn(self, "اكتب كود الشنبر.")
        try:
            self.fid = self.db.save_frame(
                self.fid, norm_code(self.code.text()), self.brand.text().strip(), self.color.text().strip(),
                self.size.text().strip(), self.cost.value(), self.sell.value(),
                int(self.qty.number()), int(self.min_qty.number()), self.notes.text().strip())
        except Exception:
            return warn(self, "الكود ده موجود قبل كده.")
        self.accept()


class FramesTab(QWidget):
    def __init__(self, db, on_change):
        super().__init__()
        self.db, self.on_change = db, on_change
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالكود أو الماركة أو اللون...")
        self.search.textChanged.connect(self.reload)
        self.t = make_table(["الكود", "الماركة", "اللون", "المقاس", "سعر الشراء", "سعر البيع", "الكمية", "حد التنبيه"])
        self.t.doubleClicked.connect(lambda _: self.edit())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.addWidget(self.search)
        lay.addWidget(self.t)
        lay.addLayout(button_row(btn("فريم جديد", self.add, "primary"), btn("تعديل", self.edit),
                                 btn("إضافة كمية", self.add_qty), btn("حذف", self.delete, "danger")))
        self.reload()

    def reload(self):
        rows = self.db.frames(self.search.text().strip())
        fill_table(self.t, [r["id"] for r in rows],
                   [(r["code"], r["brand"], r["color"], r["size"], money(r["cost_price"]),
                     money(r["sell_price"]), r["qty"], r["min_qty"]) for r in rows],
                   [TINT_RED if r["qty"] <= (r["min_qty"] or 0) else None for r in rows])

    def add(self):
        if FrameDialog(self.db, parent=self).exec():
            self.on_change()

    def edit(self):
        fid = need_selection(self, self.t, "فريم")
        if fid and FrameDialog(self.db, fid, self).exec():
            self.on_change()

    def add_qty(self):
        fid = need_selection(self, self.t, "فريم")
        if not fid:
            return
        n, ok = QInputDialog.getInt(self, "إضافة كمية", "الكمية الجديدة اللي وصلت:", 1, 1, 100000)
        if ok:
            self.db.add_stock(fid, n)
            self.on_change()

    def delete(self):
        fid = need_selection(self, self.t, "فريم")
        if not fid or QMessageBox.question(self, "تأكيد", "حذف الفريم؟") != QMessageBox.Yes:
            return
        try:
            self.db.delete_frame(fid)
            self.on_change()
        except Exception:
            warn(self, "الفريم ده اتباع في طلبات قبل كده، مينفعش يتحذف. خلّي الكمية صفر بدل الحذف.")


# ===================== الطلبات =====================
class OrderDialog(QDialog):
    def __init__(self, db, order_id=None, customer_id=None, parent=None):
        super().__init__(parent)
        self.db, self.order_id = db, order_id
        self.order = db.order(order_id) if order_id else None
        self.locked = bool(self.order and self.order["status"] != DRAFT)
        self.frame_id = None
        self.setWindowTitle(f"طلب رقم {order_id}" if order_id else "طلب جديد")
        self.setMinimumWidth(560)

        # العميل
        self.cust = QComboBox()
        self.cust.setEditable(True)
        self.cust.setInsertPolicy(QComboBox.NoInsert)
        for c in db.customers():
            self.cust.addItem(f"{c['name']} — {c['phone'] or 'بدون رقم'}", c["id"])
        comp = self.cust.completer()
        comp.setFilterMode(Qt.MatchContains)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setCompletionMode(QCompleter.PopupCompletion)
        new_c = btn("+ عميل جديد", self.new_customer)
        crow = QHBoxLayout()
        crow.addWidget(self.cust, 1)
        crow.addWidget(new_c)

        # الكشف + زرار تسجيل كشف جديد من نفس الشاشة
        self.exam = QComboBox()
        self.cust.currentIndexChanged.connect(self.load_exams)
        erow = QHBoxLayout()
        erow.addWidget(self.exam, 1)
        erow.addWidget(btn("+ كشف نظر جديد", self.new_exam))

        # الفريم: بالكود، والسعر بيتجاب تلقائي
        self.frame_code = QLineEdit()
        self.frame_code.setPlaceholderText("اكتب كود الشنبر")
        self.frame_code.setFixedWidth(180)
        self.frame_name = QLabel("")
        self.frame_info = QLabel("")
        frow = QHBoxLayout()
        frow.addWidget(self.frame_code)
        frow.addSpacing(8)
        frow.addWidget(self.frame_name)
        frow.addSpacing(8)
        frow.addWidget(self.frame_info)
        frow.addStretch()

        self.frame_price, self.lens_price = MoneyField(), MoneyField()
        self.lens_cost = MoneyField()   # سعر العدسة من المعمل للمحل (داخلي - بيتحسب في الربح)
        self.discount, self.paid_in = MoneyField(), MoneyField()
        self.lens_desc = QLineEdit()
        self.lens_desc.setPlaceholderText("مثال: بلو كت 1.56 / فوتوكروميك ...")
        self.total_lbl, self.rem_lbl, self.paid_lbl = QLabel(), QLabel(), QLabel()
        for l in (self.total_lbl, self.rem_lbl):
            l.setStyleSheet("font-weight:bold; font-size:18px; color:#D9B44A;")
        self.paid_lbl.setStyleSheet("font-weight:bold; font-size:16px;")
        trow = QHBoxLayout()
        trow.addWidget(QLabel("الإجمالي"))
        trow.addWidget(self.total_lbl)
        trow.addSpacing(30)
        trow.addWidget(QLabel("المتبقي"))
        trow.addWidget(self.rem_lbl)
        trow.addStretch()
        self.order_date = date_edit()
        self.due_date = date_edit(QDate.currentDate().addDays(7))
        drow = QHBoxLayout()
        drow.addWidget(self.order_date, 1)
        drow.addWidget(QLabel("الاستلام المتوقع"))
        drow.addWidget(self.due_date, 1)
        self.notes = QLineEdit()

        form = QFormLayout()
        form.setSpacing(9)
        form.addRow("العميل *", crow)
        form.addRow("الكشف", erow)
        form.addRow("كود الفريم", frow)
        form.addRow("سعر الفريم", self.frame_price)
        form.addRow("نوع العدسة", self.lens_desc)
        form.addRow("سعر العدسة", self.lens_price)
        form.addRow("المعمل", self.lens_cost)
        form.addRow("الخصم", self.discount)
        if self.order:
            form.addRow("المدفوع", self.paid_lbl)
        else:
            form.addRow("المدفوع مقدمًا", self.paid_in)
        form.addRow(trow)
        form.addRow("تاريخ الطلب", drow)
        form.addRow("ملاحظات", self.notes)

        buttons = []
        if not self.order or self.order["status"] == DRAFT:
            buttons.append(btn("حفظ وتأكيد الطلب", lambda: self.save(True), "primary"))
            buttons.append(btn("حفظ كمسودة", lambda: self.save(False)))
        else:
            buttons.append(btn("حفظ", lambda: self.save(False), "primary"))
        buttons.append(btn("إلغاء", self.reject))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addLayout(form)
        lay.addLayout(button_row(*buttons))

        if customer_id:
            self.select_customer(customer_id)
            self.cust.setEnabled(False)
            new_c.setEnabled(False)
        self.load_exams()
        if self.order:
            o = self.order
            self.select_customer(o["customer_id"])
            self.cust.setEnabled(False)
            new_c.setEnabled(False)
            self.load_exams()
            self.exam.setCurrentIndex(max(self.exam.findData(o["exam_id"]), 0))
            if o["frame_id"]:
                self.frame_code.setText(o["frame_code"] or "")
            self.frame_code.setEnabled(not self.locked)
            self.frame_price.setValue(o["frame_price"])
            self.lens_desc.setText(o["lens_desc"] or "")
            self.lens_price.setValue(o["lens_price"])
            self.lens_cost.setValue(o["lens_cost"])
            self.discount.setValue(o["discount"])
            self.order_date.setDate(qdate(o["order_date"]))
            self.due_date.setDate(qdate(o["due_date"]))
            self.notes.setText(o["notes"] or "")
            self.paid_lbl.setText(f"{money(o['paid'])} {CURRENCY}")
        self.frame_code.textChanged.connect(self.on_code)
        for s in (self.frame_price, self.lens_price, self.discount, self.paid_in):
            s.valueChanged.connect(self.recalc)
        self.on_code(init=True)
        self.recalc()
        self.adjustSize()

    # --- العميل والكشف ---
    def select_customer(self, cid):
        self.cust.setCurrentIndex(max(self.cust.findData(cid), 0))

    def new_customer(self):
        d = CustomerDialog(self.db, parent=self)
        if d.exec():
            c = self.db.customer(d.cid)
            self.cust.addItem(f"{c['name']} — {c['phone'] or 'بدون رقم'}", c["id"])
            self.select_customer(c["id"])

    def current_customer(self):
        i = self.cust.currentIndex()
        if i < 0 or self.cust.currentText() != self.cust.itemText(i):
            return None
        return self.cust.itemData(i)

    def load_exams(self):
        self.exam.clear()
        self.exam.addItem("— بدون —", None)
        cid = self.current_customer()
        if cid:
            for e in self.db.exams(cid):
                self.exam.addItem(f"كشف {e['exam_date']}", e["id"])
            if self.exam.count() > 1 and not self.order:
                self.exam.setCurrentIndex(1)

    def new_exam(self):
        cid = self.current_customer()
        if not cid:
            return warn(self, "اختار العميل الأول عشان تسجل له كشف.")
        d = ExamDialog(self.db, cid, parent=self)
        if d.exec():
            self.load_exams()
            self.exam.setCurrentIndex(max(self.exam.findData(d.eid), 0))

    # --- الفريم بالكود ---
    def on_code(self, *_, init=False):
        code = norm_code(self.frame_code.text())
        self.frame_id = None
        self.frame_name.setText("")
        if not code:
            self.frame_info.setText("")
            if not init:
                self.frame_price.setValue(0)
        else:
            f = self.db.frame_by_code(code)
            if not f:
                self.frame_info.setText("الكود مش موجود")
                self.frame_info.setStyleSheet("color:#ff9b9b; font-weight:bold;")
                if not init:
                    self.frame_price.setValue(0)
            else:
                self.frame_id = f["id"]
                self.frame_name.setText(f"{f['brand'] or ''} {f['color'] or ''}".strip())
                if f["qty"] <= 0 and not self.locked:
                    self.frame_info.setText("الكمية خلصت")
                    self.frame_info.setStyleSheet("color:#ff9b9b; font-weight:bold;")
                else:
                    self.frame_info.setText(f"متاح {f['qty']}")
                    self.frame_info.setStyleSheet("color:#D9B44A; font-weight:bold;")
                if not init:
                    self.frame_price.setValue(f["sell_price"])
        self.recalc()

    def total(self):
        return self.frame_price.value() + self.lens_price.value() - self.discount.value()

    def recalc(self, *_):
        t = self.total()
        paid = self.order["paid"] if self.order else self.paid_in.value()
        self.total_lbl.setText(f"{money(t)} {CURRENCY}")
        self.rem_lbl.setText(f"{money(t - paid)} {CURRENCY}")

    def save(self, confirm):
        cid = self.current_customer()
        if not cid:
            return warn(self, "اختار العميل من القائمة (أو اضغط + عميل جديد).")
        if norm_code(self.frame_code.text()) and not self.frame_id:
            return warn(self, "كود الفريم مش موجود في المخزون. صحّحه، أو امسحه لو العميل جاب فريمه.")
        if self.total() < 0:
            return warn(self, "الخصم أكبر من إجمالي الفريم والعدسة.")
        if not self.order and self.paid_in.value() > self.total() + 0.005:
            return warn(self, "المدفوع أكبر من الإجمالي.")
        if self.order and self.order["paid"] > self.total() + 0.005:
            return warn(self, "الإجمالي بقى أقل من المبلغ المدفوع بالفعل.")
        old = self.order
        fields = dict(
            customer_id=cid, exam_id=self.exam.currentData(), frame_id=self.frame_id,
            order_date=self.order_date.date().toString("yyyy-MM-dd"),
            due_date=self.due_date.date().toString("yyyy-MM-dd"),
            frame_price=self.frame_price.value(), lens_desc=self.lens_desc.text().strip(),
            lab_name=(old["lab_name"] if old else ""), lens_price=self.lens_price.value(),
            lens_cost=self.lens_cost.value(), discount=self.discount.value(),
            notes=self.notes.text().strip())
        new = not self.order_id
        self.order_id = self.db.save_order(self.order_id, **fields)
        if new and self.paid_in.value() > 0:
            self.db.add_payment(self.order_id, self.paid_in.value(), note="دفعة مقدمة")
        if confirm:
            try:
                self.db.confirm_order(self.order_id)
            except ValueError as e:
                warn(self, f"{e}\nالطلب اتحفظ كمسودة ومتأكدش.")
        self.accept()


class PaymentDialog(QDialog):
    def __init__(self, db, oid, parent=None):
        super().__init__(parent)
        self.db, self.oid = db, oid
        o = db.order(oid)
        self.setWindowTitle(f"تسجيل دفعة - طلب {oid}")
        self.setMinimumWidth(380)
        self.amount = MoneyField()
        self.amount.setValue(max(o["total"] - o["paid"], 0))
        self.date = date_edit()
        self.note = QLineEdit()
        rem = QLabel(f"{money(o['total'] - o['paid'])} {CURRENCY}")
        rem.setStyleSheet("font-weight:bold; color:#D9B44A; font-size:16px;")
        form = QFormLayout()
        form.setSpacing(12)
        form.addRow("المتبقي", rem)
        form.addRow("المبلغ", self.amount)
        form.addRow("التاريخ", self.date)
        form.addRow("ملاحظة", self.note)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.addLayout(form)
        lay.addLayout(button_row(btn("تسجيل", self.save, "primary"), btn("إلغاء", self.reject)))

    def save(self):
        try:
            self.db.add_payment(self.oid, self.amount.value(), self.date.date().toString("yyyy-MM-dd"),
                                self.note.text().strip())
        except ValueError as e:
            return warn(self, str(e))
        self.accept()


class OrdersTab(QWidget):
    def __init__(self, db, on_change):
        super().__init__()
        self.db, self.on_change = db, on_change
        self.c_ready, self.c_prog = Card("جاهزة للتسليم"), Card("تحت التنفيذ")
        self.c_late, self.c_due = Card("متأخرة عن الموعد"), Card("المتبقي عند العملاء")
        cards = QHBoxLayout()
        for c in (self.c_ready, self.c_prog, self.c_late, self.c_due):
            cards.addWidget(c)

        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث باسم العميل أو التليفون أو رقم الطلب...")
        self.search.textChanged.connect(self.reload)
        self.status = QComboBox()
        self.status.addItem("كل الحالات", None)
        for s in ALL_STATUSES:
            self.status.addItem(s, s)
        self.status.currentIndexChanged.connect(self.reload)
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.status)
        self.t = make_table(["رقم", "العميل", "التليفون", "تاريخ الطلب", "الاستلام المتوقع", "الاستلام الفعلي",
                             "الحالة", "الإجمالي", "المدفوع", "المتبقي"])
        self.t.doubleClicked.connect(lambda _: self.edit())

        status_btn = QPushButton("تغيير الحالة ▾")
        status_btn.setCursor(Qt.PointingHandCursor)
        menu = QMenu(status_btn)
        for s in (AT_LAB, READY, DELIVERED):
            menu.addAction(s, lambda s=s: self.set_status(s))
        status_btn.setMenu(menu)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.addLayout(cards)
        lay.addLayout(top)
        lay.addWidget(self.t)
        lay.addLayout(button_row(
            btn("طلب جديد", self.add, "primary"), btn("تعديل", self.edit), btn("تأكيد الطلب", self.confirm),
            status_btn, btn("تسجيل دفعة", self.pay), btn("طباعة فاتورة", self.print_invoice),
            btn("إلغاء الطلب", self.cancel, "danger"), btn("حذف", self.delete, "danger")))
        self.reload()

    def reload(self):
        s = self.db.summary()
        self.c_ready.set(s["ready"])
        self.c_prog.set(s["in_progress"])
        self.c_late.set(s["late"])
        self.c_due.set(f"{money(s['outstanding'])} {CURRENCY}")
        rows = self.db.orders(self.search.text().strip(), self.status.currentData())
        t = dbm.today()
        colors = []
        for o in rows:
            if o["status"] == READY:
                colors.append(TINT_GREEN)
            elif o["status"] in (CONFIRMED, AT_LAB) and o["due_date"] and o["due_date"] < t:
                colors.append(TINT_AMBER)
            elif o["status"] == CANCELLED:
                colors.append(TINT_GREY)
            else:
                colors.append(None)
        fill_table(self.t, [o["id"] for o in rows], [
            (o["id"], o["customer_name"], o["phone"], o["order_date"], fmt_d(o["due_date"]),
             fmt_d(o["received_date"]), o["status"], money(o["total"]), money(o["paid"]),
             money(o["total"] - o["paid"])) for o in rows], colors)

    def add(self):
        if OrderDialog(self.db, parent=self).exec():
            self.on_change()

    def edit(self):
        oid = need_selection(self, self.t, "طلب")
        if oid and OrderDialog(self.db, order_id=oid, parent=self).exec():
            self.on_change()

    def _act(self, fn, *args):
        try:
            fn(*args)
        except ValueError as e:
            return warn(self, str(e))
        self.on_change()

    def confirm(self):
        oid = need_selection(self, self.t, "طلب")
        if oid:
            self._act(self.db.confirm_order, oid)

    def set_status(self, s):
        oid = need_selection(self, self.t, "طلب")
        if oid:
            self._act(self.db.set_status, oid, s)

    def cancel(self):
        oid = need_selection(self, self.t, "طلب")
        if oid and QMessageBox.question(self, "تأكيد", "إلغاء الطلب؟ (الفريم هيرجع للمخزون)") == QMessageBox.Yes:
            self._act(self.db.cancel_order, oid)

    def delete(self):
        oid = need_selection(self, self.t, "طلب")
        if oid and QMessageBox.question(self, "تأكيد", "حذف الطلب نهائيًا؟") == QMessageBox.Yes:
            self._act(self.db.delete_order, oid)

    def pay(self):
        oid = need_selection(self, self.t, "طلب")
        if oid and PaymentDialog(self.db, oid, self).exec():
            self.on_change()

    def print_invoice(self):
        oid = need_selection(self, self.t, "طلب")
        if oid:
            preview_invoice(self, self.db, oid)


# ===================== التقارير =====================
class ReportsTab(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        first = QDate.currentDate().addDays(1 - QDate.currentDate().day())
        self.d1, self.d2 = date_edit(first), date_edit(QDate.currentDate())
        top = QHBoxLayout()
        top.addWidget(QLabel("من"))
        top.addWidget(self.d1)
        top.addWidget(QLabel("إلى"))
        top.addWidget(self.d2)
        top.addWidget(btn("عرض", self.reload, "primary"))
        top.addStretch()
        self.cards = {k: Card(t) for k, t in [
            ("count", "الطلبات المؤكدة"), ("sales", "إجمالي المبيعات"), ("collected", "المحصّل فعليًا"),
            ("profit", "الربح التقديري"), ("outstanding", "المتبقي عند العملاء (الكل)")]}
        cards = QHBoxLayout()
        for c in self.cards.values():
            cards.addWidget(c)
        self.cost_lbl = QLabel()
        self.cost_lbl.setStyleSheet("color:#9d978a;")
        self.low_t = make_table(["الكود", "الماركة", "اللون", "الكمية", "حد التنبيه"])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.addLayout(top)
        lay.addLayout(cards)
        lay.addWidget(self.cost_lbl)
        lay.addWidget(section_label("فريمات وصلت للحد الأدنى / خلصت"))
        lay.addWidget(self.low_t)
        self.reload()

    def reload(self):
        r = self.db.report(self.d1.date().toString("yyyy-MM-dd"), self.d2.date().toString("yyyy-MM-dd"))
        cur = f" {CURRENCY}"
        self.cards["count"].set(r["count"])
        self.cards["sales"].set(money(r["sales"]) + cur)
        self.cards["collected"].set(money(r["collected"]) + cur)
        self.cards["profit"].set(money(r["profit"]) + cur)
        self.cards["outstanding"].set(money(r["outstanding"]) + cur)
        self.cost_lbl.setText(f"تكلفة الفريمات: {money(r['frame_cost'])}   |   تكلفة العدسات: {money(r['lens_cost'])}")
        low = self.db.low_stock()
        fill_table(self.low_t, [f["id"] for f in low],
                   [(f["code"], f["brand"], f["color"], f["qty"], f["min_qty"]) for f in low])


# ===================== النافذة الرئيسية =====================
class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle(f"{SHOP_NAME} - إدارة المحل")
        self.orders = OrdersTab(db, self.refresh)
        self.customers = CustomersTab(db, self.refresh)
        self.frames = FramesTab(db, self.refresh)
        self.reports = ReportsTab(db)

        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 8, 20, 8)
        logo = QLabel()
        pm = QPixmap(str(resource("assets/logo_gold.png")))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToHeight(64, Qt.SmoothTransformation))
        title = QLabel(SHOP_NAME)
        title.setObjectName("appTitle")
        sub = QLabel("نظام إدارة المحل")
        sub.setObjectName("appSub")
        tl = QVBoxLayout()
        tl.setSpacing(0)
        tl.addWidget(title)
        tl.addWidget(sub)
        hl.addWidget(logo)
        hl.addSpacing(12)
        hl.addLayout(tl)
        hl.addStretch()
        hl.addWidget(btn("نسخة احتياطية", self.backup_now))

        tabs = QTabWidget()
        tabs.addTab(self.orders, "الطلبات")
        tabs.addTab(self.customers, "العملاء والكشوفات")
        tabs.addTab(self.frames, "المخزون (الفريمات)")
        tabs.addTab(self.reports, "التقارير")
        tabs.currentChanged.connect(lambda _: self.refresh())
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(14, 12, 14, 14)
        bl.addWidget(tabs)
        root = QWidget()
        rl = QVBoxLayout(root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addWidget(header)
        rl.addWidget(body, 1)
        self.setCentralWidget(root)

    def refresh(self):
        for w in (self.orders, self.customers, self.frames, self.reports):
            w.reload()

    def backup_now(self):
        p = self.db.backup(BACKUP_DIR)
        QMessageBox.information(self, "نسخة احتياطية", f"تم حفظ النسخة في:\n{p}")

    def closeEvent(self, e):
        try:
            self.db.backup(BACKUP_DIR)
        except Exception:
            pass
        super().closeEvent(e)


def main():
    if os.name == "nt":
        try:   # عشان أيقونة البرنامج تظهر صح في شريط المهام
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("nazaraty.shop.app")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setFont(QFont("Segoe UI", 11))
    app.setWindowIcon(QIcon(str(resource("assets/icon.png"))))
    apply_theme(app)
    db = DB(DB_PATH)
    w = MainWindow(db)
    w.showMaximized()
    QTimer.singleShot(1500, lambda: db.backup(BACKUP_DIR))    # النسخة الاحتياطية بعد ما البرنامج يفتح
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
