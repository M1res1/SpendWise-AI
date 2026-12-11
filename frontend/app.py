"""SpendWise — AI expense monitoring and forecasting (Team 39 Kafka).

Streamlit dashboard. Run:  streamlit run app.py
Mock data by default; set SPENDWISE_API_URL=http://localhost:8000 to use the FastAPI backend.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

import auth
from api_client import get_client
from mock_data import CATEGORIES

st.set_page_config(page_title="SpendWise", page_icon="💸", layout="wide")

CAT_COLORS = {
    "food": "#2E86AB", "transport": "#F18F01", "bills": "#C73E1D", "shopping": "#8E44AD",
    "health": "#27AE60", "education": "#16A085", "entertainment": "#E84A9C",
    "transfer": "#7F8C8D", "other": "#B5A642",
}
CAT_LABELS = {
    "food": "🍽️ Food", "transport": "🚕 Transport", "bills": "🧾 Bills",
    "shopping": "🛍️ Shopping", "health": "💊 Health", "education": "📚 Education",
    "entertainment": "🎉 Entertainment", "transfer": "🤝 Transfer", "other": "📦 Other",
}
PAGES = ["Overview", "Add transaction", "History", "Forecast", "Alerts"]
PAGE_ICONS = {"Overview": "🏠", "Add transaction": "➕", "History": "📜",
              "Forecast": "📈", "Alerts": "🔔"}
EXPENSE_COLOR, INCOME_COLOR, FORECAST_COLOR = "#E4572E", "#0F766E", "#F18F01"

# Small touches on top of the theme in .streamlit/config.toml: metric cards, spacing.
st.markdown("""
<style>
  .block-container {padding-top: 2rem; padding-bottom: 2rem; max-width: 1200px;}
  [data-testid="stMetric"] {
      background: #FFFFFF; border: 1px solid #E3E8E6; border-radius: 12px;
      padding: 14px 18px; box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
  }
  [data-testid="stMetricLabel"] p {color: #5F6B76; font-size: 0.85rem;}
  h1 {font-weight: 700; letter-spacing: -0.02em;}
  .sw-subtitle {color: #5F6B76; margin-top: -0.6rem; margin-bottom: 1.2rem;}
  .sw-footer {color: #8A949C; font-size: 0.8rem; text-align: center; margin-top: 2.5rem;}
</style>
""", unsafe_allow_html=True)


def uzs(x) -> str:
    return f"{x:,.0f} UZS".replace(",", " ")


def cat_label(c) -> str:
    return CAT_LABELS.get(c, str(c).capitalize())


def header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(f"<p class='sw-subtitle'>{subtitle}</p>", unsafe_allow_html=True)


# ------------------------------------------------------------------ data access (with error handling)
if "client" not in st.session_state:
    st.session_state.client = get_client()
client = st.session_state.client


def safe(fn, *args, default=None, **kwargs):
    try:
        return fn(*args, **kwargs)
    except requests.RequestException as e:
        st.error("We couldn't reach the SpendWise server. Please try again in a moment.  \n"
                 f"Details: {e}")
        return default


def tx_frame(user_id, date_from=None, date_to=None) -> pd.DataFrame:
    rows = safe(client.list_transactions, user_id, date_from, date_to, default=[]) or []
    df = pd.DataFrame(rows, columns=["id", "user_id", "date", "amount", "type", "description", "category"])
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df["amount"] = df["amount"].astype(float)
    return df


# ------------------------------------------------------------------ sidebar
st.sidebar.title("💸 SpendWise")
st.sidebar.caption("Your personal spending assistant")

# Which user (see auth.py): a signed link from the Telegram bot locks the dashboard to one
# user; on this computer the team can pick any demo user; anyone else sees nothing.
locked = auth.signed_user(st.query_params.get("u"), st.query_params.get("k"))
if locked is None and not auth.is_local(st.context.headers):
    header("💸 SpendWise", "Track, understand and plan your spending.")
    st.info("To see your dashboard, open it from the SpendWise Telegram bot: send **/dashboard**.")
    st.stop()
users = None if locked else safe(client.list_users, default=None)
if locked:
    user = safe(client.get_user, locked, default=None)
    if not user:
        st.error("This account no longer exists. Send /user or /new to the bot.")
        st.stop()
    st.sidebar.markdown(f"**{user['name']}**")
elif users:
    user = st.sidebar.selectbox("Account", users, format_func=lambda u: u["name"])
else:
    # the backend has no "list users" endpoint: pick a user by id (demo dataset: 1-50)
    uid_in = st.sidebar.number_input("User ID", min_value=1, value=1, step=1)
    user = safe(client.get_user, int(uid_in), default=None)
    if not user:
        st.sidebar.warning(f"User #{uid_in} not found.")
        st.stop()
    st.sidebar.caption(f"**{user['name']}**")
uid = user["id"]
st.sidebar.metric("Monthly income", uzs(user["monthly_income"]))

st.sidebar.divider()
page = st.sidebar.radio("Menu", PAGES, label_visibility="collapsed",
                        format_func=lambda p: f"{PAGE_ICONS[p]}  {p}")
st.sidebar.divider()
if not locked:
    st.sidebar.caption(f"Data source: **{client.mode}**")

# "today" = the user's newest transaction date (the demo dataset ends on 2026-11-22),
# the same rule the backend uses for forecasts and alerts
today = safe(client.reference_date, uid, default=None) or date.today()
if today != date.today():
    st.sidebar.caption(f"Data up to: **{today:%d %b %Y}**")


# ------------------------------------------------------------------ pages
def page_overview():
    first_name = (user.get("name") or "there").split()[0]
    header(f"Hello, {first_name} 👋", f"Here is your spending summary for {today:%B %Y}.")
    month_start = today.replace(day=1)
    df = tx_frame(uid, month_start, today)
    spent = df.loc[df["type"] == "expense", "amount"].sum() if not df.empty else 0
    fc = safe(client.forecast, uid, "month", default=None)
    # stated monthly income + bonuses and other income recorded this month (backend rule)
    income = (fc or {}).get("income_this_month") or user["monthly_income"]
    extra = (fc or {}).get("extra_income") or 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Spent this month", uzs(spent), help="All expenses since the 1st of the month.")
    c2.metric("Income this month", uzs(income),
              delta=f"+{uzs(extra)} extra" if extra else None,
              help="Your monthly income plus bonuses, transfers and other money you "
                   "recorded this month.")
    c3.metric("Left this month", uzs(income - spent),
              help="Income this month minus this month's spending.")
    if fc:
        pm = fc["predicted_month_total"]
        c4.metric("Predicted 30-day spending", uzs(pm),
                  delta=f"{pm / income:.0%} of income" if income else None,
                  delta_color="inverse", help="What the forecast model expects you to spend "
                                              "in the next 30 days.")

    alerts = safe(client.alerts, uid, default=[]) or []
    for a in [a for a in alerts if a["level"] in ("danger", "warning")][:2]:
        (st.error if a["level"] == "danger" else st.warning)(
            f"**{a['title']}** — {a['message']}", icon="🚨" if a["level"] == "danger" else "⚠️")

    left, right = st.columns([1, 1.25])
    with left:
        st.subheader("Spending by category (last 30 days)")
        stats = safe(client.stats_by_category, uid, today - timedelta(days=29), today, default=[]) or []
        if stats:
            s = pd.DataFrame(stats)
            s["label"] = s["category"].map(cat_label)
            fig = px.pie(s, names="label", values="total", hole=0.55, color="label",
                         color_discrete_map={cat_label(c): v for c, v in CAT_COLORS.items()})
            fig.update_traces(textinfo="percent", textposition="inside", sort=True,
                              hovertemplate="%{label}: %{value:,.0f} UZS<extra></extra>")
            fig.update_layout(uniformtext_minsize=11, uniformtext_mode="hide",
                              legend=dict(orientation="v", x=1.0, y=0.5),
                              margin=dict(t=10, b=10, l=10, r=10), height=360,
                              annotations=[dict(text=f"<b>{s['total'].sum() / 1e6:.1f}M</b>"
                                                     "<br>UZS", showarrow=False,
                                                font=dict(size=16))])
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No expenses in the last 30 days yet. Add one on the **Add transaction** page.")
    with right:
        st.subheader("Monthly spending vs income")
        # last 6 calendar months, starting on the 1st so the first month is complete
        start6 = (pd.Timestamp(today).to_period("M") - 5).to_timestamp().date()
        dfa = tx_frame(uid, start6, today)
        if not dfa.empty:
            m = dfa.assign(month=dfa["date"].dt.to_period("M").astype(str))
            m = m.pivot_table(index="month", columns="type", values="amount", aggfunc="sum", fill_value=0)
            m = m.reindex(columns=["expense", "income"], fill_value=0).reset_index()
            fig = go.Figure()
            fig.add_bar(x=m["month"], y=m["expense"], name="Spending",
                        marker_color=EXPENSE_COLOR, marker_cornerradius=6)
            fig.add_scatter(x=m["month"], y=m["income"], name="Income", mode="lines+markers",
                            line=dict(color=INCOME_COLOR, width=3))
            fig.update_layout(height=360, margin=dict(t=10, b=10, l=10, r=10),
                              template="plotly_white", legend=dict(orientation="h", y=1.1),
                              yaxis_title="UZS")
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No transactions in the last 6 months.")

    st.subheader("Recent transactions")
    recent = tx_frame(uid, today - timedelta(days=14), today)
    if not recent.empty:
        st.dataframe(_pretty(recent.sort_values("date", ascending=False).head(8)),
                     hide_index=True, width="stretch")
    else:
        st.caption("Nothing in the last two weeks.")


def _read_draft(text: str) -> None:
    """Send the sentence to the parser; keep the draft (or a notice) for the next run.
    draft_n changes every time, which gives a refilled form."""
    st.session_state.draft_n = st.session_state.get("draft_n", 0) + 1
    st.session_state.pop("notice", None)
    try:
        st.session_state.draft = client.parse_text(text, uid)
    except requests.HTTPError as e:
        try:
            detail = e.response.json().get("detail")
        except Exception:
            detail = None
        st.session_state.notice = ("error", f"Sorry, we couldn't read that: {detail or e}")
    except requests.RequestException as e:
        st.session_state.notice = ("error", f"We couldn't reach the SpendWise server: {e}")


def _save_many(draft, items):
    """One message with several transactions: show them all, save them with one click."""
    good = [d for d in items if d.get("ok")]
    st.success(f"We found **{len(good)} transactions** in «{draft['text']}». "
               "Please check them and save.", icon="✨")
    for d in items:
        if not d.get("ok"):
            st.warning(f"«{d['text']}» is skipped: {d.get('message')}")
    if not good:
        return
    st.dataframe(pd.DataFrame([{"Date": d["date"], "Type": d["type"].capitalize(),
                                "Amount": uzs(d["amount"]), "Category": cat_label(d["category"]),
                                "Description": d["description"]}
                               for d in good]), hide_index=True, width="stretch")
    if st.button(f"Save all {len(good)}", type="primary"):
        rows = [safe(client.add_transaction, uid, int(d["amount"]), d["type"], d["description"],
                     date.fromisoformat(d["date"]), d.get("category")) for d in good]
        st.session_state.pop("draft", None)
        saved = [r for r in rows if r]
        st.session_state.notice = ("success", f"Saved {len(saved)} transactions: " + ", ".join(
            f"{r['description']} — {uzs(r['amount'])} ({r['category']})" for r in saved))
        st.rerun()


def page_add():
    header("Add transaction", "Write it the way you would say it. We fill in the details, "
                              "you check them and save.")

    # ---- 1. one sentence -> draft ----
    with st.container(border=True):
        st.markdown("**⚡ Quick entry**")
        with st.form("sentence", clear_on_submit=True, border=False):
            c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
            sentence = c1.text_input("Type one sentence",
                                     placeholder="kecha 40 ming so'mga dorixonadan dori oldim")
            if c2.form_submit_button("Read it", type="primary", width="stretch") \
                    and sentence.strip():
                with st.spinner("Reading your sentence..."):
                    _read_draft(sentence.strip())
        st.caption("Examples: «Tushlikka 45 ming» · «Maosh oldim 5 million» · "
                   "«Taksiga 40 ming va kofega 25 ming»")

    notice = st.session_state.pop("notice", None)  # shown once
    if notice:
        getattr(st, notice[0])(notice[1])
    draft = st.session_state.get("draft")
    items = (draft.get("items") or [draft]) if draft else []
    if len(items) > 1:  # "taksiga 40 ming va tushlikka 60 ming": several transactions
        _save_many(draft, items)
        draft = None  # the form below stays for a manual entry
    elif draft and draft.get("ok"):
        st.success(f"«{draft['text']}» → **{uzs(draft['amount'])}**, {draft['type']}, "
                   f"{draft['date']}, {cat_label(draft['category'])}. "
                   "The form below is filled in: check it and save.", icon="✨")
    elif draft:
        st.warning(f"«{draft.get('text', '')}»  \n{draft.get('message')}")

    # ---- 2. the form (pre-filled from the draft) ----
    st.subheader("✍️ Check and save")
    use = draft if draft and draft.get("ok") else {}
    with st.form(f"add_tx_{st.session_state.get('draft_n', 0)}", clear_on_submit=True):
        c1, c2 = st.columns(2)
        types = ["expense", "income"]
        type_ = c1.radio("Type", types, horizontal=True, format_func=str.capitalize,
                         index=types.index(use.get("type", "expense")))
        # default = last data day, so a demo entry does not leave empty days in the charts
        d_default = date.fromisoformat(use["date"]) if use else today
        d = c2.date_input("Date", value=d_default, max_value=max(today, date.today(), d_default))
        amount = c1.number_input("Amount (UZS)", min_value=0, step=1000,
                                 value=int(use.get("amount") or 0))
        cat_options = ["Auto (AI)"] + CATEGORIES
        cat_index = cat_options.index(use["category"]) if use.get("category") in CATEGORIES else 0
        category = c2.selectbox("Category", cat_options, index=cat_index,
                                format_func=lambda c: c if c.startswith("Auto") else cat_label(c),
                                help="Leave it on Auto and our AI model picks the category.")
        desc = st.text_input("Description", value=use.get("description", ""),
                             placeholder="e.g. Korzinka supermarket, Yandex Go taksi, Payme o'tkazma")
        ok = st.form_submit_button("Save transaction", type="primary")
    if ok:
        if amount <= 0 or not desc.strip():
            st.error("Please enter an amount above 0 and a short description.")
            return
        row = safe(client.add_transaction, uid, int(amount), type_, desc.strip(), d,
                   None if category.startswith("Auto") else category)
        if row:
            st.session_state.pop("draft", None)
            auto = " (chosen by AI)" if category.startswith("Auto") else ""
            st.success(f"Saved: **{row['description']}** — {uzs(row['amount'])} → category "
                       f"**{row['category']}**{auto}", icon="✅")


def page_history():
    header("History", "Search and filter everything you have recorded.")
    c1, c2, c3, c4 = st.columns([1.3, 1.4, 0.9, 1.4])
    rng = c1.date_input("Period", value=(today - timedelta(days=30), today), max_value=today)
    cats = c2.multiselect("Categories", CATEGORIES, format_func=cat_label,
                          placeholder="All categories")
    typ = c3.selectbox("Type", ["all", "expense", "income"], format_func=str.capitalize)
    q = c4.text_input("Search description", placeholder="e.g. Korzinka")
    d_from, d_to = (rng if isinstance(rng, (list, tuple)) and len(rng) == 2 else (rng, rng))
    df = tx_frame(uid, d_from, d_to)
    if df.empty:
        st.info("No transactions in this period. Try a wider date range.")
        return
    if cats:
        df = df[df["category"].isin(cats)]
    if typ != "all":
        df = df[df["type"] == typ]
    if q:
        df = df[df["description"].str.contains(q, case=False, na=False)]
    df = df.sort_values("date", ascending=False)
    exp, inc = df.loc[df["type"] == "expense", "amount"].sum(), df.loc[df["type"] == "income", "amount"].sum()
    m1, m2, m3 = st.columns(3)
    m1.metric("Transactions", len(df))
    m2.metric("Spent", uzs(exp))
    m3.metric("Income", uzs(inc))
    st.dataframe(_pretty(df), hide_index=True, width="stretch", height=440)
    st.download_button("⬇️ Download CSV", df.to_csv(index=False).encode("utf-8"),
                       file_name=f"spendwise_user{uid}_{d_from}_{d_to}.csv", mime="text/csv")


def page_forecast():
    header("Forecast", "What our model expects you to spend, based on your recent habits.")
    period = st.radio("Forecast period", ["day", "week", "month"], index=1, horizontal=True,
                      format_func=lambda p: {"day": "Next day", "week": "Next 7 days", "month": "Next 30 days"}[p])
    fc = safe(client.forecast, uid, period, default=None)
    if not fc:
        return
    income = fc.get("income_this_month") or fc.get("monthly_income") or user["monthly_income"]
    pm = fc.get("predicted_month_total", 0)

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Predicted spending ({period})", uzs(fc["total"]))
    c2.metric("Predicted 30-day spending", uzs(pm))
    c3.metric("Income this month", uzs(income))
    st.progress(min(pm / income, 1.0) if income else 0.0,
                text=f"Predicted 30-day spending = {pm / income:.0%} of income" if income else None)
    if income and pm > income:
        st.error(f"Heads up: the next 30 days may cost {uzs(pm - income)} more than your income.",
                 icon="⚠️")
    elif income:
        st.success(f"On track: you are expected to keep {uzs(income - pm)} of your income.",
                   icon="👍")

    hist = tx_frame(uid, today - timedelta(days=44), today)
    hist = hist[hist["type"] == "expense"] if not hist.empty else hist
    days = pd.date_range(today - timedelta(days=44), today)
    daily = (hist.groupby("date")["amount"].sum() if not hist.empty else pd.Series(dtype=float)) \
        .reindex(days, fill_value=0)
    pred = pd.DataFrame(fc["predictions"])
    pred["date"] = pd.to_datetime(pred["date"])

    fig = go.Figure()
    fig.add_scatter(x=daily.index, y=daily.values, name="Actual daily spending", mode="lines",
                    line=dict(color=INCOME_COLOR, width=2))
    fig.add_scatter(x=daily.index, y=daily.rolling(7, min_periods=1).mean(), name="7-day average",
                    mode="lines", line=dict(color="#7F8C8D", width=1, dash="dot"))
    # connect the last actual point to the forecast
    px_ = pd.concat([pd.Series([daily.index[-1]]), pred["date"]])
    py_ = pd.concat([pd.Series([daily.values[-1]]), pred["amount"]])
    fig.add_scatter(x=px_, y=py_, name="Forecast", mode="lines+markers",
                    line=dict(color=FORECAST_COLOR, width=3, dash="dash"))
    fig.add_vline(x=pd.Timestamp(today).timestamp() * 1000, line_dash="dot", line_color="gray",
                  annotation_text="today" if today == date.today() else f"last data: {today}")
    fig.update_layout(height=430, margin=dict(t=30, b=10, l=10, r=10), yaxis_title="UZS per day",
                      template="plotly_white", legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Forecast model: {fc.get('model', 'forecast()')}")
    with st.expander("Forecast values"):
        st.dataframe(pred.assign(date=pred["date"].dt.date, amount=pred["amount"].map(uzs)),
                     hide_index=True, width="stretch")


def page_alerts():
    header("Alerts", "Early warnings when your spending gets ahead of your income.")
    alerts = safe(client.alerts, uid, default=[]) or []
    if not alerts:
        st.success("**All good** — nothing needs your attention right now.", icon="✅")
        return
    show = {"danger": st.error, "warning": st.warning, "info": st.info, "success": st.success}
    icons = {"danger": "🚨", "warning": "⚠️", "info": "ℹ️", "success": "✅"}
    for a in alerts:
        lvl = a.get("level", "info")
        show.get(lvl, st.info)(f"**{a.get('title', 'Alert')}** — {a.get('message', '')}",
                               icon=icons.get(lvl, "ℹ️"))


def _pretty(df: pd.DataFrame) -> pd.DataFrame:
    out = df[["date", "description", "category", "type", "amount"]].copy()
    out["date"] = out["date"].dt.date
    out["category"] = out["category"].map(cat_label)
    out["type"] = out["type"].str.capitalize()
    out["amount"] = out["amount"].map(uzs)
    out.columns = ["Date", "Description", "Category", "Type", "Amount"]
    return out


{"Overview": page_overview, "Add transaction": page_add, "History": page_history,
 "Forecast": page_forecast, "Alerts": page_alerts}[page]()

st.markdown("<p class='sw-footer'>SpendWise · AI expense tracking for Uzbekistan · "
            "all amounts in UZS</p>", unsafe_allow_html=True)
