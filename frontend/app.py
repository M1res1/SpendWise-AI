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

from api_client import get_client
from mock_data import CATEGORIES

st.set_page_config(page_title="SpendWise", page_icon="💸", layout="wide")

CAT_COLORS = {
    "food": "#2E86AB", "transport": "#F18F01", "bills": "#C73E1D", "shopping": "#8E44AD",
    "health": "#27AE60", "education": "#16A085", "entertainment": "#E84A9C",
    "transfer": "#7F8C8D", "other": "#B5A642",
}
PAGES = ["Overview", "Add transaction", "History", "Forecast", "Alerts"]


def uzs(x) -> str:
    return f"{x:,.0f} UZS".replace(",", " ")


# ------------------------------------------------------------------ data access (with error handling)
if "client" not in st.session_state:
    st.session_state.client = get_client()
client = st.session_state.client


def safe(fn, *args, default=None, **kwargs):
    try:
        return fn(*args, **kwargs)
    except requests.RequestException as e:
        st.error(f"Backend error: {e}. Check that the API is running and SPENDWISE_API_URL is correct.")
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
st.sidebar.caption("AI expense monitoring & forecasting")

users = safe(client.list_users, default=None)
if users:
    user = st.sidebar.selectbox("User", users, format_func=lambda u: f"{u['name']}  (#{u['id']})")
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

page = st.sidebar.radio("Menu", PAGES, label_visibility="collapsed")
st.sidebar.divider()
st.sidebar.caption(f"Data source: **{client.mode}**")

# "today" = the user's newest transaction date (the demo dataset ends on 2026-11-22),
# the same rule the backend uses for forecasts and alerts
today = safe(client.reference_date, uid, default=None) or date.today()
if today != date.today():
    st.sidebar.caption(f"Data up to: **{today}**")


# ------------------------------------------------------------------ pages
def page_overview():
    st.title("Overview")
    month_start = today.replace(day=1)
    df = tx_frame(uid, month_start, today)
    spent = df.loc[df["type"] == "expense", "amount"].sum() if not df.empty else 0
    fc = safe(client.forecast, uid, "month", default=None)
    income = user["monthly_income"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Spent this month", uzs(spent))
    c2.metric("Monthly income", uzs(income))
    c3.metric("Left this month", uzs(income - spent))
    if fc:
        pm = fc["predicted_month_total"]
        c4.metric("Predicted 30-day spending", uzs(pm),
                  delta=f"{pm / income:.0%} of income", delta_color="inverse")

    alerts = safe(client.alerts, uid, default=[]) or []
    for a in [a for a in alerts if a["level"] in ("danger", "warning")][:2]:
        (st.error if a["level"] == "danger" else st.warning)(f"**{a['title']}** — {a['message']}")

    left, right = st.columns([1, 1.25])
    with left:
        st.subheader("Spending by category (last 30 days)")
        stats = safe(client.stats_by_category, uid, today - timedelta(days=29), today, default=[]) or []
        if stats:
            s = pd.DataFrame(stats)
            fig = px.pie(s, names="category", values="total", hole=0.45,
                         color="category", color_discrete_map=CAT_COLORS)
            fig.update_traces(textinfo="percent", textposition="inside", sort=True,
                              hovertemplate="%{label}: %{value:,.0f} UZS<extra></extra>")
            fig.update_layout(uniformtext_minsize=11, uniformtext_mode="hide",
                              legend=dict(orientation="v", x=1.0, y=0.5),
                              margin=dict(t=10, b=10, l=10, r=10), height=360)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No expenses in the last 30 days.")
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
            fig.add_bar(x=m["month"], y=m["expense"], name="Spending", marker_color="#C73E1D")
            fig.add_scatter(x=m["month"], y=m["income"], name="Income", mode="lines+markers",
                            line=dict(color="#27AE60", width=3))
            fig.update_layout(height=360, margin=dict(t=10, b=10, l=10, r=10),
                              legend=dict(orientation="h", y=1.1), yaxis_title="UZS")
            st.plotly_chart(fig, width="stretch")

    st.subheader("Recent transactions")
    recent = tx_frame(uid, today - timedelta(days=14), today)
    if not recent.empty:
        st.dataframe(_pretty(recent.sort_values("date", ascending=False).head(8)),
                     hide_index=True, width="stretch")


def page_add():
    st.title("Add transaction")
    st.caption("Leave the category on **Auto** and the AI model picks it from the description.")
    with st.form("add_tx", clear_on_submit=True):
        c1, c2 = st.columns(2)
        type_ = c1.radio("Type", ["expense", "income"], horizontal=True)
        # default = last data day, so a demo entry does not leave empty days in the charts
        d = c2.date_input("Date", value=today, max_value=max(today, date.today()))
        amount = c1.number_input("Amount (UZS)", min_value=0, step=1000, value=0)
        category = c2.selectbox("Category", ["Auto (AI)"] + CATEGORIES)
        desc = st.text_input("Description", placeholder="e.g. Korzinka supermarket, Yandex Go taksi, Payme o'tkazma")
        ok = st.form_submit_button("Save transaction", type="primary")
    if ok:
        if amount <= 0 or not desc.strip():
            st.error("Enter an amount greater than 0 and a description.")
            return
        row = safe(client.add_transaction, uid, int(amount), type_, desc.strip(), d,
                   None if category.startswith("Auto") else category)
        if row:
            auto = " (chosen by AI)" if category.startswith("Auto") else ""
            st.success(f"Saved: **{row['description']}** — {uzs(row['amount'])} → category "
                       f"**{row['category']}**{auto}")


def page_history():
    st.title("History")
    c1, c2, c3, c4 = st.columns([1.3, 1.4, 0.9, 1.4])
    rng = c1.date_input("Period", value=(today - timedelta(days=30), today), max_value=today)
    cats = c2.multiselect("Categories", CATEGORIES)
    typ = c3.selectbox("Type", ["all", "expense", "income"])
    q = c4.text_input("Search description")
    d_from, d_to = (rng if isinstance(rng, (list, tuple)) and len(rng) == 2 else (rng, rng))
    df = tx_frame(uid, d_from, d_to)
    if df.empty:
        st.info("No transactions in this period.")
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
    st.download_button("Download CSV", df.to_csv(index=False).encode("utf-8"),
                       file_name=f"spendwise_user{uid}_{d_from}_{d_to}.csv", mime="text/csv")


def page_forecast():
    st.title("Forecast")
    period = st.radio("Forecast period", ["day", "week", "month"], index=1, horizontal=True,
                      format_func=lambda p: {"day": "Next day", "week": "Next 7 days", "month": "Next 30 days"}[p])
    fc = safe(client.forecast, uid, period, default=None)
    if not fc:
        return
    income = fc.get("monthly_income", user["monthly_income"])
    pm = fc.get("predicted_month_total", 0)

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Predicted spending ({period})", uzs(fc["total"]))
    c2.metric("Predicted 30-day spending", uzs(pm))
    c3.metric("Monthly income", uzs(income))
    st.progress(min(pm / income, 1.0) if income else 0.0,
                text=f"Predicted 30-day spending = {pm / income:.0%} of income" if income else None)
    if income and pm > income:
        st.error(f"⚠️ Overspending warning: predicted spending exceeds income by {uzs(pm - income)}.")

    hist = tx_frame(uid, today - timedelta(days=44), today)
    hist = hist[hist["type"] == "expense"] if not hist.empty else hist
    days = pd.date_range(today - timedelta(days=44), today)
    daily = (hist.groupby("date")["amount"].sum() if not hist.empty else pd.Series(dtype=float)) \
        .reindex(days, fill_value=0)
    pred = pd.DataFrame(fc["predictions"])
    pred["date"] = pd.to_datetime(pred["date"])

    fig = go.Figure()
    fig.add_scatter(x=daily.index, y=daily.values, name="Actual daily spending", mode="lines",
                    line=dict(color="#2E86AB", width=2))
    fig.add_scatter(x=daily.index, y=daily.rolling(7, min_periods=1).mean(), name="7-day average",
                    mode="lines", line=dict(color="#7F8C8D", width=1, dash="dot"))
    # connect the last actual point to the forecast
    px_ = pd.concat([pd.Series([daily.index[-1]]), pred["date"]])
    py_ = pd.concat([pd.Series([daily.values[-1]]), pred["amount"]])
    fig.add_scatter(x=px_, y=py_, name="Forecast", mode="lines+markers",
                    line=dict(color="#F18F01", width=3, dash="dash"))
    fig.add_vline(x=pd.Timestamp(today).timestamp() * 1000, line_dash="dot", line_color="gray",
                  annotation_text="today" if today == date.today() else f"last data: {today}")
    fig.update_layout(height=430, margin=dict(t=30, b=10, l=10, r=10), yaxis_title="UZS per day",
                      legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Model: {fc.get('model', 'forecast()')}")
    with st.expander("Forecast values"):
        st.dataframe(pred.assign(date=pred["date"].dt.date, amount=pred["amount"].map(uzs)),
                     hide_index=True, width="stretch")


def page_alerts():
    st.title("Alerts")
    alerts = safe(client.alerts, uid, default=[]) or []
    show = {"danger": st.error, "warning": st.warning, "info": st.info, "success": st.success}
    icons = {"danger": "🚨", "warning": "⚠️", "info": "ℹ️", "success": "✅"}
    for a in alerts:
        lvl = a.get("level", "info")
        show.get(lvl, st.info)(f"{icons.get(lvl, '')} **{a.get('title', 'Alert')}** — {a.get('message', '')}")


def _pretty(df: pd.DataFrame) -> pd.DataFrame:
    out = df[["date", "description", "category", "type", "amount"]].copy()
    out["date"] = out["date"].dt.date
    out["amount"] = out["amount"].map(uzs)
    out.columns = ["Date", "Description", "Category", "Type", "Amount"]
    return out


{"Overview": page_overview, "Add transaction": page_add, "History": page_history,
 "Forecast": page_forecast, "Alerts": page_alerts}[page]()
