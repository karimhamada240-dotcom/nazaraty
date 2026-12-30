"""رسم الفاتورة مباشرة بـ QPainter (بيحل مشاكل العربي واتجاه الكتابة والصفحة الفاضية)."""
from PySide6.QtCore import Qt, QRectF, QMarginsF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPicture, QPixmap, QPageSize, QPageLayout

from config import SHOP_NAME, CURRENCY, SHOP_PHONE, SHOP_FB, FOOTER_PHRASE
from ui_common import resource, money, sign

W, M = 800, 40                       # عرض الصفحة الافتراضي والهامش
INK, GOLD, GOLD_D = QColor("#141414"), QColor("#C9A227"), QColor("#8F7218")
GREY, LINE, SOFT = QColor("#6b6b6b"), QColor("#E2DDCB"), QColor("#F8F5EA")
FONT = "Segoe UI"


def T(p, x, y, w, h, text, al="r", size=16, bold=False, color=INK, ltr=False):
    """نص جوه مستطيل. al: r (يمين) / l (شمال) / c (وسط). المحاذاة فعلية (مش معكوسة)."""
    f = QFont(FONT)
    f.setPixelSize(size)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(color)
    p.setLayoutDirection(Qt.LeftToRight if ltr else Qt.RightToLeft)
    flag = {"r": Qt.AlignRight, "l": Qt.AlignLeft, "c": Qt.AlignHCenter}[al]
    p.drawText(QRectF(x, y, w, h), flag | Qt.AlignVCenter | Qt.AlignAbsolute, str(text))


def pair(p, right, y, h, label, value, label_w=100, value_w=300, size=18, value_size=None,
         value_ltr=False, label_color=None, gap=10, bold_value=False):
    """بيرسم (العنوان) على اليمين و(القيمة) جنبه على الشمال - كل واحد في مستطيل لوحده
    فمفيش خلط بين العربي والأرقام. right = الحد الأيمن للعنوان."""
    T(p, right - label_w, y, label_w, h, label, "r", size, True, label_color or GOLD_D)
    T(p, right - label_w - gap - value_w, y, value_w, h, value, "r", value_size or size,
      bold_value, INK, ltr=value_ltr)


def amount(p, x, y, w, h, value, size=19, bold=True, color=INK):
    """مبلغ: الرقم لوحده + «ج.م» لوحدها على شماله (x..x+w هو مكان الاتنين)."""
    cur_w = 56
    T(p, x, y, cur_w, h, CURRENCY, "r", size - 3, False, color)
    T(p, x + cur_w + 8, y, w - cur_w - 8, h, value, "l", size, bold, color, ltr=True)


def short(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1] + "…"


def section(p, y, title, date=None):
    T(p, M, y, W - 2 * M, 30, title, "r", 19, True, GOLD_D)
    if date:
        T(p, M, y, 200, 30, date, "l", 17, False, GREY, ltr=True)
    p.setPen(QPen(GOLD, 2))
    p.drawLine(M, int(y + 32), W - M, int(y + 32))
    return y + 42


def render(p, db, oid):
    """بيرسم الفاتورة ويرجّع الارتفاع المستخدم."""
    o = db.order(oid)
    c = db.customer(o["customer_id"])
    pays = db.payments(oid)
    exam = db.exam(o["exam_id"]) if o["exam_id"] else None
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)

    # ---- الهيدر: اللوجو + اسم المحل ----
    logo = QPixmap(str(resource("assets/logo_print.png")))
    y = 10
    if not logo.isNull():
        h = 120
        w = h * logo.width() / logo.height()
        p.drawPixmap(QRectF((W - w) / 2, y, w, h), logo, QRectF(logo.rect()))
    y += 128
    p.setPen(QPen(GOLD, 3))
    p.drawLine(M, y, W - M, y)
    y += 14

    pair(p, W - M, y, 38, "التاريخ", o["order_date"], label_w=90, value_w=200, size=18,
         value_ltr=True, label_color=GREY)
    y += 54

    # ---- العميل ----
    p.setPen(QPen(LINE, 1.5))
    p.setBrush(SOFT)
    p.drawRoundedRect(QRectF(M, y, W - 2 * M, 62), 10, 10)
    pair(p, W - M - 16, y, 62, "العميل", short(c["name"], 26), label_w=90, value_w=330, size=21,
         label_color=GREY, bold_value=True)
    pair(p, 300, y, 62, "تليفون", c["phone"] or "-", label_w=80, value_w=190, size=18,
         value_ltr=True, label_color=GREY)
    y += 82

    # ---- جدول البنود ----
    col_item, col_desc, col_amt = (610, 150), (230, 380), (M, 190)

    def cell(col, yy, hh, text, al, size=17, bold=False, color=INK):
        T(p, col[0] + 8, yy, col[1] - 16, hh, text, al, size, bold, color)

    p.setPen(Qt.NoPen)
    p.setBrush(INK)
    p.drawRoundedRect(QRectF(M, y, W - 2 * M, 40), 8, 8)
    for col, txt in ((col_item, "البند"), (col_desc, "التفاصيل"), (col_amt, "المبلغ")):
        cell(col, y, 40, txt, "r" if col != col_amt else "c", 16, True, QColor("#E3C766"))
    y += 40
    frame = (f"{o['frame_code']}  {o['frame_brand'] or ''}".strip() if o["frame_id"] else "فريم العميل")
    rows = [("الفريم", short(frame, 36), money(o["frame_price"])),
            ("العدسة", short(o["lens_desc"] or "-", 36), money(o["lens_price"]))]
    if o["discount"]:
        rows.append(("الخصم", "", money(o["discount"])))
    for i, (a, b, amt) in enumerate(rows):
        p.setPen(Qt.NoPen)
        p.setBrush(SOFT if i % 2 == 0 else Qt.white)
        p.drawRect(QRectF(M, y, W - 2 * M, 44))
        cell(col_item, y, 44, a, "r", 17, True)
        cell(col_desc, y, 44, b, "r", 16, False, GREY)
        cell(col_amt, y, 44, amt, "c", 18)
        y += 44
    p.setPen(QPen(LINE, 1.5))
    p.drawLine(M, y, W - M, y)
    y += 22

    # ---- الإجماليات (شمال) + الاستلام (يمين) ----
    remaining = o["total"] - o["paid"]
    bx, bw = M, 330
    tot = [("الإجمالي", money(o["total"]), False),
           ("المدفوع", money(o["paid"]), False),
           ("المتبقي", money(remaining), True)]
    for i, (lab, val, strong) in enumerate(tot):
        yy = y + i * 42
        p.setPen(Qt.NoPen)
        p.setBrush(INK if strong else (SOFT if i % 2 == 0 else Qt.white))
        p.drawRect(QRectF(bx, yy, bw, 42))
        col = QColor("#E3C766") if strong else INK
        T(p, bx + 12, yy, bw - 24, 42, lab, "r", 18, True, col)
        amount(p, bx + 12, yy, 210, 42, val, 19, True, col)
    p.setPen(QPen(LINE, 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(bx, y, bw, 126))

    y += 150

    # ---- قياسات النظر (إنجليزي، من الشمال لليمين) ----
    if exam:
        y = section(p, y, "قياسات النظر", exam["exam_date"])
        cols = [(M, 160), (M + 160, 140), (M + 300, 140), (M + 440, 140), (M + 580, 140)]
        p.setPen(Qt.NoPen)
        p.setBrush(INK)
        p.drawRoundedRect(QRectF(M, y, W - 2 * M, 36), 8, 8)
        for (x, w), h in zip(cols, ["", "SPH", "CYL", "AXIS", "ADD"]):
            T(p, x, y, w, 36, h, "c", 16, True, QColor("#E3C766"), ltr=True)
        y += 36
        for i, (lab, k) in enumerate((("RIGHT (R)", "r"), ("LEFT (L)", "l"))):
            p.setPen(Qt.NoPen)
            p.setBrush(SOFT if i == 0 else Qt.white)
            p.drawRect(QRectF(M, y, W - 2 * M, 40))
            vals = [lab, sign(exam[f"{k}_sph"]), sign(exam[f"{k}_cyl"]),
                    "" if exam[f"{k}_axis"] is None else str(exam[f"{k}_axis"]), sign(exam[f"{k}_add"])]
            for j, ((x, w), v) in enumerate(zip(cols, vals)):
                T(p, x + (12 if j == 0 else 0), y, w - (12 if j == 0 else 0), 40, v,
                  "l" if j == 0 else "c", 17, j == 0, ltr=True)
            y += 40
        pd = exam["pd"]
        if pd:
            T(p, M, y + 4, 300, 34, f"PD:  {pd:g} mm", "l", 17, True, GREY, ltr=True)
            y += 46
        else:
            y += 14

    # ---- الفوتر ----
    y += 6
    p.setPen(QPen(GOLD, 3))
    p.drawLine(M, int(y), W - M, int(y))
    y += 10
    T(p, M, y, W - 2 * M, 54, FOOTER_PHRASE, "c", 32, True, GOLD_D)
    y += 56
    T(p, M, y, W - 2 * M, 28, "برجاء إحضار هذه الفاتورة عند الاستلام", "c", 15, False, GREY)
    y += 36
    T(p, W / 2 + 8, y, W / 2 - M - 8, 30, "للتواصل والاستفسار", "l", 20, True)
    T(p, M, y, W / 2 - M - 8, 30, SHOP_PHONE, "r", 20, True, ltr=True)
    y += 34
    T(p, M, y, W - 2 * M, 26, "صفحتنا على فيسبوك", "c", 15, False, GREY)
    y += 26
    T(p, M, y, W - 2 * M, 26, SHOP_FB, "c", 14, False, GOLD_D, ltr=True)
    y += 40
    return y


def paint_invoice(p, db, oid):
    """بيرسم على أي Painter (طابعة / معاينة / صورة) ويظبط المقاس تلقائيًا."""
    pic = QPicture()
    mp = QPainter(pic)
    height = render(mp, db, oid)
    mp.end()
    vp = p.viewport()
    s = min(vp.width() / W, vp.height() / height)
    p.save()
    p.scale(s, s)
    render(p, db, oid)
    p.restore()


def preview_invoice(parent, db, oid):
    from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog   # استيراد متأخر عشان البرنامج يفتح أسرع
    printer = QPrinter(QPrinter.HighResolution)
    printer.setPageSize(QPageSize(QPageSize.A4))
    printer.setPageMargins(QMarginsF(8, 8, 8, 8), QPageLayout.Millimeter)
    dlg = QPrintPreviewDialog(printer, parent)
    dlg.setWindowTitle(f"{SHOP_NAME} - فاتورة {oid}")
    dlg.resize(980, 760)

    def paint(pr):
        p = QPainter(pr)
        paint_invoice(p, db, oid)
        p.end()
    dlg.paintRequested.connect(paint)
    dlg.exec()
