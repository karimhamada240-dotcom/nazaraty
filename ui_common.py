"""عناصر واجهة مشتركة: حقول الأرقام، الجداول، الثيم."""
import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QDate, QRegularExpression, QTimer
from PySide6.QtGui import QBrush, QColor, QPalette, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QAbstractItemView, QDateEdit, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from config import CURRENCY

GOLD = "#C9A227"
GOLD_LIGHT = "#D9B44A"

# ألوان تظليل الصفوف (مناسبة للثيم الغامق)
TINT_RED = "#41222a"
TINT_GREEN = "#1d3b2b"
TINT_AMBER = "#4a3b18"
TINT_GREY = "#2a2a2f"


def resource(rel):
    """مسار ملف داخل البرنامج (يشتغل من الكود ومن الـ exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


# ---------------- تنسيقات ----------------
def money(v):
    return f"{(v or 0):,.2f}"


def fmt_d(v):
    return v if v else ""


def sign(v):
    return "" if v is None else f"{v:+.2f}"


def qdate(s):
    d = QDate.fromString(s or "", "yyyy-MM-dd")
    return d if d.isValid() else QDate.currentDate()


def date_edit(value=None):
    w = QDateEdit(value if isinstance(value, QDate) else qdate(value))
    w.setCalendarPopup(True)
    w.setDisplayFormat("yyyy-MM-dd")
    return w


# ---------------- حقول الأرقام (فاضية بدل الأصفار) ----------------
_AR = {ord(a): str(i) for i, a in enumerate("٠١٢٣٤٥٦٧٨٩")}
_AR[ord("٫")] = "."
_AR[ord("٬")] = None
_AR[ord("\u2212")] = "-"


def parse_num(text):
    t = (text or "").strip().translate(_AR).replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def norm_code(text):
    """بيظبط كود الفريم: بيشيل المسافات وبيحوّل الأرقام العربي لإنجليزي."""
    return (text or "").strip().translate(_AR)


class NumEdit(QLineEdit):
    """حقل رقم: فاضي لو مفيش قيمة، بيقبل أرقام عربي/إنجليزي، والأسهم بتزوّد/تنقّص."""
    valueChanged = Signal()

    def __init__(self, decimals=2, signed=False, step=1.0, lo=None, hi=None, plus=False,
                 align=Qt.AlignCenter, max_len=12):
        super().__init__()
        self.decimals, self.step, self.lo, self.hi, self.plus = decimals, step, lo, hi, plus
        d = "0-9٠-٩"
        pat = ("[+\\-]?" if signed else "") + f"[{d}]*"
        if decimals:
            pat += f"([.,٫][{d}]{{0,{decimals}}})?"
        self.setValidator(QRegularExpressionValidator(QRegularExpression("^" + pat + "$")))
        self.setMaxLength(max_len)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setAlignment(align | Qt.AlignVCenter)
        self.textChanged.connect(lambda _t: self.valueChanged.emit())

    def _fmt(self, v):
        if self.plus:
            return f"{v:+.{self.decimals}f}"
        if self.decimals == 0:
            return str(int(round(v)))
        return str(int(v)) if float(v).is_integer() else f"{v:.{self.decimals}f}".rstrip("0").rstrip(".")

    def _clamp(self, v):
        if self.lo is not None:
            v = max(self.lo, v)
        if self.hi is not None:
            v = min(self.hi, v)
        return v

    def value(self):
        return parse_num(self.text())

    def number(self):
        v = self.value()
        return 0.0 if v is None else v

    def setValue(self, v):
        self.setText("" if v is None else self._fmt(v))

    def _bump(self, direction):
        v = self._clamp((self.value() or 0) + direction * self.step)
        self.setText(self._fmt(v))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Up:
            self._bump(1)
        elif e.key() == Qt.Key_Down:
            self._bump(-1)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, e):
        v = self.value()
        if v is not None:
            self.setText(self._fmt(self._clamp(v)))
        super().focusOutEvent(e)


class MoneyField(QWidget):
    """حقل مبلغ: فاضي في الأول، و«ج.م» ثابتة جنبه."""
    valueChanged = Signal()

    def __init__(self):
        super().__init__()
        self.edit = NumEdit(decimals=2, lo=0, hi=10_000_000, align=Qt.AlignLeft)
        lbl = QLabel(CURRENCY)
        lbl.setStyleSheet(f"color:{GOLD_LIGHT}; font-weight:bold;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self.edit, 1)
        lay.addWidget(lbl)
        self.edit.valueChanged.connect(lambda: self.valueChanged.emit())

    def value(self):
        return self.edit.number()

    def setValue(self, v):
        self.edit.setValue(v if v else None)


# ---------------- جداول وأزرار ----------------
def make_table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(38)
    h = t.horizontalHeader()
    h.setSectionResizeMode(QHeaderView.Stretch)
    h.setMinimumSectionSize(80)
    return t


def fill_table(t, ids, rows, colors=None):
    t.setRowCount(0)
    for i, (rid, row) in enumerate(zip(ids, rows)):
        t.insertRow(i)
        for c, val in enumerate(row):
            it = QTableWidgetItem("" if val is None else str(val))
            it.setTextAlignment(Qt.AlignCenter)
            if c == 0:
                it.setData(Qt.UserRole, rid)
            if colors and colors[i]:
                it.setBackground(QBrush(QColor(colors[i])))
            t.setItem(i, c, it)


def selected_id(t):
    r = t.currentRow()
    if r < 0 or t.item(r, 0) is None:
        return None
    return t.item(r, 0).data(Qt.UserRole)


def need_selection(parent, t, what="صف"):
    sid = selected_id(t)
    if sid is None:
        QMessageBox.information(parent, "تنبيه", f"اختار {what} الأول.")
    return sid


def btn(text, slot, kind=""):
    """kind: primary (ذهبي) / danger (أحمر) / فاضي (عادي)"""
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    if kind:
        b.setProperty("kind", kind)
    b.clicked.connect(lambda _=False: slot())
    return b


def warn(parent, msg):
    QMessageBox.warning(parent, "تنبيه", msg)


class Card(QFrame):
    """كارت صغير لعرض رقم مهم."""

    def __init__(self, title):
        super().__init__()
        self.setObjectName("card")
        t = QLabel(title)
        t.setObjectName("cardTitle")
        self.val = QLabel("—")
        self.val.setObjectName("cardValue")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        lay.addWidget(t)
        lay.addWidget(self.val)

    def set(self, text):
        self.val.setText(str(text))


# ---------------- الثيم ----------------
def apply_theme(app):
    app.setStyle("Fusion")
    p = QPalette()
    c = QColor
    p.setColor(QPalette.Window, c("#17171a"))
    p.setColor(QPalette.WindowText, c("#ECE7DA"))
    p.setColor(QPalette.Base, c("#1f1f23"))
    p.setColor(QPalette.AlternateBase, c("#25252a"))
    p.setColor(QPalette.Text, c("#ECE7DA"))
    p.setColor(QPalette.Button, c("#2a2a30"))
    p.setColor(QPalette.ButtonText, c("#ECE7DA"))
    p.setColor(QPalette.BrightText, c("#ffffff"))
    p.setColor(QPalette.Highlight, c(GOLD))
    p.setColor(QPalette.HighlightedText, c("#111111"))
    p.setColor(QPalette.PlaceholderText, c("#7d786b"))
    p.setColor(QPalette.ToolTipBase, c("#2a2a30"))
    p.setColor(QPalette.ToolTipText, c("#ECE7DA"))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        p.setColor(QPalette.Disabled, role, c("#6f6b61"))
    app.setPalette(p)
    app.setStyleSheet(f"""
    QDialog, QMessageBox {{ background:#17171a; }}
    QTabWidget::pane {{ border:1px solid #2c2c33; border-radius:10px; top:-1px; background:#17171a; }}
    QTabBar::tab {{ background:transparent; color:#9d978a; padding:11px 26px; margin-left:4px;
                    border-bottom:3px solid transparent; font-weight:600; }}
    QTabBar::tab:selected {{ color:{GOLD_LIGHT}; border-bottom:3px solid {GOLD}; }}
    QTabBar::tab:hover:!selected {{ color:#ECE7DA; }}
    QLineEdit, QTextEdit {{ background:#1f1f23; border:1px solid #3a3a42; border-radius:8px; padding:7px 10px; }}
    QLineEdit:focus, QTextEdit:focus {{ border:1px solid {GOLD}; }}
    QPushButton {{ background:#2a2a30; border:1px solid #3d3d46; border-radius:8px; padding:8px 16px; }}
    QPushButton:hover {{ background:#34343c; border-color:{GOLD}; }}
    QPushButton:pressed {{ background:#3d3d46; }}
    QPushButton[kind="primary"] {{ background:{GOLD}; color:#111; border:none; font-weight:700; }}
    QPushButton[kind="primary"]:hover {{ background:#DDB834; }}
    QPushButton[kind="danger"] {{ color:#ff9b9b; border-color:#6b2f2f; }}
    QPushButton[kind="danger"]:hover {{ background:#3a1f21; border-color:#c0504d; }}
    QPushButton::menu-indicator {{ width:0px; }}
    QMenu {{ background:#222226; border:1px solid #3a3a42; padding:6px; }}
    QMenu::item {{ padding:8px 28px; border-radius:6px; }}
    QMenu::item:selected {{ background:#5a4a16; }}
    QTableWidget {{ background:#1b1b1f; alternate-background-color:#212126; border:1px solid #2c2c33;
                    border-radius:10px; selection-background-color:#6b5619; selection-color:#ffffff; }}
    QTableWidget::item {{ padding:4px 8px; }}
    QHeaderView::section {{ background:#101012; color:{GOLD_LIGHT}; padding:9px 8px; border:none;
                            border-bottom:2px solid {GOLD}; font-weight:700; }}
    QFrame#header {{ background:#0d0d0f; border-bottom:2px solid {GOLD}; }}
    QLabel#appTitle {{ color:{GOLD_LIGHT}; font-size:26px; font-weight:800; }}
    QLabel#appSub {{ color:#8d8878; font-size:13px; }}
    QFrame#card {{ background:#1f1f23; border:1px solid #2f2f36; border-radius:12px; }}
    QLabel#cardTitle {{ color:#9d978a; font-size:12px; }}
    QLabel#cardValue {{ color:{GOLD_LIGHT}; font-size:22px; font-weight:800; }}
    QLabel#gridHead {{ color:{GOLD_LIGHT}; font-weight:800; letter-spacing:1px; }}
    QLabel#section {{ color:{GOLD_LIGHT}; font-size:15px; font-weight:700; padding-top:6px; }}
    QScrollBar:vertical {{ background:transparent; width:12px; }}
    QScrollBar::handle:vertical {{ background:#3a3a42; border-radius:5px; min-height:30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height:0; width:0; }}
    """)
