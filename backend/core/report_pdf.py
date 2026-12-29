"""
PDF report: a downloadable report of the business's dashboard, with
actions first, then key numbers, forecast chart and category charts, and
the disclaimer in every page footer.

Dependencies: reportlab + matplotlib (both in requirements.txt).
"""
import io
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

# Neutral slate / ink palette (no violet).
INK = colors.HexColor("#111827")
MUT = colors.HexColor("#6b7280")
SLATE = colors.HexColor("#334155")       # headings
HEAD_BG = colors.HexColor("#f1f5f9")     # table header fill
LINE = colors.HexColor("#e5e7eb")
GRN = colors.HexColor("#059669")
AMB = colors.HexColor("#b45309")
# Matplotlib equivalents
C_MAIN = "#334155"
C_SOFT = "#64748b"
C_GOOD = "#059669"
C_GREY = "#9ca3af"
C_WARN = "#b45309"

DEFAULT_NAME = "Your business"
PREPARED_BY = "Prepared by the One Tap Manager team"

DISCLAIMER = ("These insights and forecasts are suggestions generated from your data, meant to "
              "support your judgment, not replace it. Actual results depend on many real-world "
              "factors, and business decisions and their outcomes remain yours.")


def _name(business_name: str | None) -> str:
    n = (business_name or "").strip()
    return n or DEFAULT_NAME


# Text that reaches a PDF can come from insight templates or uploaded data.
# Helvetica has no rupee glyph (it prints as a black box) and the owner's
# rule is no em dashes anywhere a customer reads, so tidy both here.
_SWAPS = ((" \u2014 ", ", "), ("\u2014", ", "), ("\u2013", "-"),
          ("\u20b9", "Rs "), ("\u2248 ", "about "), ("\u2248", "about "))


def _clean(text) -> str:
    t = "" if text is None else str(text)
    for a, b in _SWAPS:
        t = t.replace(a, b)
    return t


def _P(text, style) -> Paragraph:
    return Paragraph(_clean(text), style)


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica-Oblique", 7)
    canvas.setFillColor(MUT)
    canvas.drawString(18 * mm, 12 * mm, PREPARED_BY)
    canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _chart_image(fig, width_mm=174, height_mm=62) -> Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=width_mm * mm, height=height_mm * mm)


def _fmt_inr(v) -> str:
    return f"Rs {v:,.0f}" if v is not None else "-"


def build_sales_report(analytics: dict, insights_rendered: list[dict],
                       business_name: str | None = None, cafe_label: str | None = None) -> bytes:
    """analytics = output of analytics.sales_analytics(); insights_rendered =
    i18n.render_all(...) so each has text+action. business_name is the
    client's name shown on the report (cafe_label is the old name, still
    accepted). Returns PDF bytes."""
    label = _name(business_name or cafe_label)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=22 * mm,
                            title=f"Sales and Growth Report: {label}")
    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Title"], fontSize=20, textColor=INK, spaceAfter=2)
    SUB = ParagraphStyle("SUB", parent=ss["Normal"], fontSize=9.5, textColor=MUT, spaceAfter=10)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=13, textColor=SLATE, spaceBefore=10, spaceAfter=6)
    BODY = ParagraphStyle("BODY", parent=ss["Normal"], fontSize=9.5, textColor=INK, leading=13)
    WHY = ParagraphStyle("WHY", parent=BODY, fontSize=8.5, textColor=MUT)

    kpis = analytics.get("kpis", {})
    story = [
        _P("Sales and Growth Report", H1),
        _P(f"{label} · {kpis.get('date_from','')} to {kpis.get('date_to','')} · "
                  f"generated {datetime.now().strftime('%d %b %Y, %H:%M')}", SUB),
    ]

    # ---- 1. DO THIS NEXT (prescriptive actions first, like everywhere in the product)
    story.append(_P("Do this next", H2))
    actions = [i for i in insights_rendered if i.get("action")]
    if actions:
        rows = []
        for i, ins in enumerate(actions[:6], 1):
            mark = "▲" if ins.get("type") == "positive" else ("●" if ins.get("type") == "neutral" else "▼")
            col = GRN if ins.get("type") == "positive" else (AMB if ins.get("type") == "warning" else MUT)
            rows.append([_P(f'<font color="{col.hexval()}">{mark}</font> <b>{i}.</b>', BODY),
                         [_P(f"<b>{ins['action']}</b>", BODY),
                          _P(f"Why: {ins['text']}", WHY)]])
        t = Table(rows, colWidths=[14 * mm, 160 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story.append(t)
    else:
        story.append(_P("Not enough data for actions yet. Upload more history.", BODY))

    # ---- 2. KPIs
    story.append(_P("Key numbers", H2))
    kpi_rows = [["Revenue", "Orders", "Customers", "Avg order value"],
                [_fmt_inr(kpis.get("revenue")), f"{kpis.get('orders') or 0:,}",
                 f"{kpis.get('customers') or 0:,}", _fmt_inr(kpis.get("avg_order_value"))]]
    t = Table(kpi_rows, colWidths=[43.5 * mm] * 4)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), SLATE), ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTSIZE", (0, 1), (-1, 1), 12), ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
    ]))
    story.append(t)

    # ---- 3. Forecast chart (history + next 30 days)
    fc = analytics.get("forecast")
    if fc:
        story.append(_P("Next 30 days: forecast", H2))
        story.append(_P(
            f"Projected revenue, about <b>{_fmt_inr(fc['next_30_total'])}</b> "
            f"({fc['vs_last_30_pct']:+.1f}% vs your last 30 days).", BODY))
        if fc.get("model"):
            story.append(_P(
                f"Method: {len(fc.get('models_tried', {})) or 4} forecasting methods were tested on a "
                f"held-out stretch of your history; the most accurate one, <b>{fc['model']}</b> "
                f"(test error about {fc.get('backtest_mape_pct','?')}%), was then refit on your full history.", WHY))
        fig, ax = plt.subplots(figsize=(8.6, 2.9))
        ax.plot(range(len(fc["hist_y"])), fc["hist_y"], color=C_MAIN, lw=1.4, label="Actual (last 60 days)")
        x0 = len(fc["hist_y"]) - 1
        ax.plot([x0 + i for i in range(1, len(fc["fcst_y"]) + 1)], fc["fcst_y"],
                color=C_GOOD, lw=1.6, ls="--", label="Forecast (next 30 days)")
        ax.legend(fontsize=7, frameon=False)
        ax.set_ylabel("Daily revenue (Rs)", fontsize=7)
        ax.tick_params(labelsize=6.5)
        ax.spines[["top", "right"]].set_visible(False)
        story.append(_chart_image(fig))

    # ---- 4. Monthly trend + category + top products
    mt = analytics.get("monthly_trend")
    if mt and mt.get("x"):
        story.append(_P("Monthly revenue", H2))
        fig, ax = plt.subplots(figsize=(8.6, 2.6))
        ax.bar(mt["x"], mt["y"], color=C_MAIN)
        ax.tick_params(labelsize=6.5, rotation=45)
        ax.spines[["top", "right"]].set_visible(False)
        story.append(_chart_image(fig, height_mm=54))

    cat = analytics.get("by_category")
    if cat and cat.get("x"):
        story.append(_P("Revenue by category", H2))
        fig, ax = plt.subplots(figsize=(8.6, 2.4))
        ax.bar(cat["x"], cat["y"], color=C_SOFT)
        ax.tick_params(labelsize=6.5, rotation=30)
        ax.spines[["top", "right"]].set_visible(False)
        story.append(_chart_image(fig, height_mm=50))

    # Same as the screen: the typical take of each weekday (zero days count),
    # the best one picked out, instead of the old all-time product ranking.
    bd = analytics.get("best_days")
    if bd and bd.get("y"):
        story.append(_P(
            f"Best day to sell: {bd['best']} (+{bd['best_lift_pct']}% on a typical day)", H2))
        fig, ax = plt.subplots(figsize=(8.6, 2.4))
        ax.bar([d[:3] for d in bd["x"]], bd["y"],
               color=[C_GOOD if d == bd["best"] else C_GREY for d in bd["x"]])
        ax.tick_params(labelsize=7)
        ax.spines[["top", "right"]].set_visible(False)
        story.append(_chart_image(fig, height_mm=50))

    # ---- Menu engineering: slow-item beverage bundles
    me = analytics.get("menu_engineering")
    if me and me.get("bundles"):
        story.append(_P("Move your slow items: bundle them with a popular one", H2))
        story.append(_P(
            "Your slowest items, each paired with the item customers most often buy alongside it. "
            "Offer these as combos, priced just below buying the two separately.", BODY))
        rows = [["Slow item", "Sell it with", "Why this pairing"]]
        for b in me["bundles"][:6]:
            rows.append([_P(f"<b>{b['item']}</b> ({b['quadrant']}, {b['units']} units)", WHY),
                         _P(f"<b>{b['pair_with']}</b>", WHY),
                         _P(b["reason"], WHY)])
        t = Table(rows, colWidths=[52 * mm, 42 * mm, 80 * mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), SLATE), ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
        ]))
        story.append(t)

    story.append(Spacer(1, 6))
    story.append(_P(f"<i>{DISCLAIMER}</i>", WHY))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def _doc(buf, title):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                             topMargin=16 * mm, bottomMargin=22 * mm, title=title)


def _styles():
    ss = getSampleStyleSheet()
    return {
        "H1": ParagraphStyle("H1", parent=ss["Title"], fontSize=20, textColor=INK, spaceAfter=2),
        "SUB": ParagraphStyle("SUB", parent=ss["Normal"], fontSize=9.5, textColor=MUT, spaceAfter=10),
        "H2": ParagraphStyle("H2", parent=ss["Heading2"], fontSize=13, textColor=SLATE, spaceBefore=10, spaceAfter=6),
        "BODY": ParagraphStyle("BODY", parent=ss["Normal"], fontSize=9.5, textColor=INK, leading=13),
        "WHY": ParagraphStyle("WHY", parent=ss["Normal"], fontSize=8.5, textColor=MUT, leading=11),
    }


def build_complaints_report(data: dict, business_name: str | None = None,
                            cafe_label: str | None = None) -> bytes:
    """PDF for the Complaint Trends page: focus list first, monthly volume,
    then the full table. Mirrors what the screen shows."""
    label = _name(business_name or cafe_label)
    buf = io.BytesIO()
    doc = _doc(buf, f"Complaint Report: {label}")
    s = _styles()
    det = data.get("detected", {})
    story = [
        _P("Complaint Report", s["H1"]),
        _P(f"{label} · {det.get('n_reviews', 0)} reviews · {det.get('n_complaints', 0)} complaints "
                  f"({det.get('complaint_rate', 0)}% rate) · generated {datetime.now().strftime('%d %b %Y')}", s["SUB"]),
    ]

    focus = data.get("focus")
    if focus and focus.get("focus_now"):
        story.append(_P("Focus here first, don't fix everything at once", s["H2"]))
        story.append(_P(focus.get("principle", ""), s["BODY"]))
        for i, x in enumerate(focus["focus_now"], 1):
            rising = x.get("growth_pct") is not None and x["growth_pct"] > 20
            story.append(_P(
                f"<b>{i}. {x['theme']}</b> ({x['severity']}{', rising' if rising else ''}): "
                f"{x['count']} complaints, {x['share_pct']}% of all.", s["BODY"]))
            story.append(_P(f"What to do: {x['action']}", s["WHY"]))
        if focus.get("watch"):
            story.append(_P("Watch (only after the above): "
                                   + ", ".join(f"{w['theme']} ({w['count']})" for w in focus["watch"]), s["WHY"]))

    m = data.get("monthly")
    if m:
        story.append(_P("Complaints per month", s["H2"]))
        story.append(_P(
            f"Averaging <b>{m['avg_per_month']}/month</b>; latest ({m['latest_month']}): "
            f"<b>{m['latest_count']}</b>, {'up' if m['mom_change_pct'] >= 0 else 'down'} "
            f"{abs(m['mom_change_pct'])}% vs the earlier period.", s["BODY"]))
        fig, ax = plt.subplots(figsize=(8.6, 2.5))
        ax.bar(m["months"], m["counts"], color=C_WARN)
        ax.set_ylabel("Complaints", fontsize=7); ax.tick_params(labelsize=6.5, rotation=45)
        ax.spines[["top", "right"]].set_visible(False)
        story.append(_chart_image(fig, height_mm=52))

    deep = data.get("deep", [])
    if deep:
        story.append(_P("All complaint themes (one-off gripes left out)", s["H2"]))
        rows = [["Theme", "Count", "Share", "Severity", "Trend"]]
        for r in deep:
            g = "-" if r["growth_pct"] is None else f"{'+' if r['growth_pct'] >= 0 else ''}{r['growth_pct']}%"
            rows.append([_clean(r["theme"]), str(r["count"]), f"{r['share_pct']}%", _clean(r["severity"]), g])
        t = Table(rows, colWidths=[54 * mm, 24 * mm, 26 * mm, 44 * mm, 26 * mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), SLATE), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
        ]))
        story.append(t)

    ig = data.get("ignored")
    if ig and ig.get("themes"):
        story.append(_P(
            f"Set aside {ig['complaints']} one-off complaints across {ig['themes']} minor "
            f"theme(s) ({', '.join(ig['examples'])}), too few to be a pattern.", s["WHY"]))

    story.append(Spacer(1, 6))
    story.append(_P(f"<i>{DISCLAIMER}</i>", s["WHY"]))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def build_positioning_report(data: dict, business_name: str | None = None,
                             cafe_label: str | None = None) -> bytes:
    """PDF for the Positioning page: actions first, then what your customers talk about."""
    label = _name(business_name or cafe_label)
    buf = io.BytesIO()
    doc = _doc(buf, f"Brand Positioning Report: {label}")
    s = _styles()
    quad = (data.get("position") or {}).get("quadrant")
    story = [
        _P("Brand Positioning Report", s["H1"]),
        _P(f"{label} · {data.get('n_reviews', 0)} reviews analysed"
                  + (f" · position: {quad}" if quad else "")
                  + f" · generated {datetime.now().strftime('%d %b %Y')}", s["SUB"]),
    ]
    story.append(_P("What to do", s["H2"]))
    for i, ins in enumerate([x for x in data.get("insights", []) if x.get("action")][:6], 1):
        story.append(_P(f"<b>{i}.</b> {ins['action']}", s["BODY"]))
        if ins.get("text"):
            story.append(_P(f"Why: {ins['text']}", s["WHY"]))

    sc = data.get("share_chart")
    if sc and sc.get("themes"):
        story.append(_P("What your customers talk about (% of reviews)", s["H2"]))
        fig, ax = plt.subplots(figsize=(8.6, 3.2))
        y = range(len(sc["themes"]))
        ax.barh(list(y), sc["yours"], height=0.55, color=C_MAIN, label="You")
        ax.set_yticks(list(y)); ax.set_yticklabels(sc["themes"], fontsize=6.5)
        ax.tick_params(labelsize=6.5)
        ax.spines[["top", "right"]].set_visible(False)
        story.append(_chart_image(fig, height_mm=68))

    if data.get("methodology_note"):
        story.append(_P(data["methodology_note"], s["WHY"]))
    story.append(Spacer(1, 6))
    story.append(_P(f"<i>{DISCLAIMER}</i>", s["WHY"]))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
