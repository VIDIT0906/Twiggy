"""Streamlit front end for Genie. It only talks to the Twiggy API (set API_URL)."""
import html
import json
import os

import httpx
import streamlit as st

st.set_page_config(page_title="Twiggy Genie", page_icon="🍛", layout="centered")


def api_url() -> str:
    try:
        return st.secrets["API_URL"].rstrip("/")
    except Exception:
        return os.getenv("API_URL", "http://localhost:8000").rstrip("/")


st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@600;800&display=swap');
h1,h2,h3{font-family:'Bricolage Grotesque',sans-serif!important;letter-spacing:-.01em}
.hero{background:#3B1F4A;color:#FFF6DC;border-radius:20px 20px 4px 20px;padding:22px 26px;margin-bottom:14px}
.hero h1{color:#FFC233;margin:0;padding:0;font-size:2.3rem}.hero p{margin:6px 0 0}
.ticket{background:#fff;color:#2B1730;border:1px solid #e8d9a8;border-bottom:3px dashed #C8321B;padding:14px}
.ticket div{display:flex;justify-content:space-between;gap:10px;margin:5px 0}
.ticket .total{border-top:1px solid #2B1730;padding-top:8px;font-weight:700;font-size:1.15rem}
</style>""", unsafe_allow_html=True)
st.markdown('<div class="hero"><h1>Twiggy Genie</h1><p>Say what you feel like eating. '
            'Nothing is ordered until you say yes.</p></div>', unsafe_allow_html=True)

ss = st.session_state
ss.setdefault("token", None)
ss.setdefault("log", [])
ss.setdefault("awaiting", False)
ss.setdefault("order_id", None)


def call(method: str, path: str, **kw) -> httpx.Response:
    headers = {"Authorization": f"Bearer {ss.token}"} if ss.token else {}
    try:
        # The free backend can take about a minute to wake up.
        return httpx.request(method, f"{api_url()}/api{path}", headers=headers, timeout=90, **kw)
    except httpx.HTTPError:
        st.error("Can't reach Twiggy. Wait a minute and try again.")
        st.stop()


def sign_in(path: str, body: dict) -> None:
    res = call("POST", path, json=body)
    if res.is_success:
        ss.token = res.json()["token"]
        st.rerun()
    st.error(res.json().get("message") or "Check the email, and use a password of 8 characters or more.")


if not ss.token:
    login, signup = st.tabs(["Log in", "Create account"])
    with login.form("login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in", type="primary"):
            sign_in("/auth/login", {"email": email, "password": password})
    with signup.form("signup"):
        email = st.text_input("Email", key="s_email")
        password = st.text_input("Password (8+ characters)", type="password", key="s_pw")
        a, b = st.columns(2)
        city = a.selectbox("City", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"])
        diet = b.selectbox("Diet", ["nonveg", "veg", "jain", "eggetarian"])
        allergens = st.multiselect("Allergies", ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"])
        budget = st.number_input("Usual budget (₹)", 50, 10000, 500, 50)
        line = st.text_input("Address (optional)")
        c, d = st.columns(2)
        lat = c.number_input("Latitude", value=None, format="%.5f")
        lng = d.number_input("Longitude", value=None, format="%.5f")
        if st.form_submit_button("Create account", type="primary"):
            body = {"email": email, "password": password, "city": city, "diet": diet,
                    "allergens": allergens, "budget": budget}
            if line and lat is not None and lng is not None:
                body["address"] = {"line": line, "lat": lat, "lng": lng}
            sign_in("/auth/signup", body)
    st.stop()


def send(text: str) -> None:
    ss.log.append(("user", text))
    with st.chat_message("user"):
        st.write(text)
    ss.awaiting = False
    with st.chat_message("assistant"):
        status = st.status("Genie is looking…", expanded=True)
        reply = "Something went wrong. Please try again."
        try:
            with httpx.stream("POST", f"{api_url()}/api/chat", json={"message": text},
                              headers={"Authorization": f"Bearer {ss.token}"}, timeout=200) as res:
                res.raise_for_status()
                for raw in res.iter_lines():
                    if not raw.startswith("data: "):
                        continue
                    ev = json.loads(raw[6:])
                    if ev["type"] == "tool":
                        status.write(f"{'✅' if ev['ok'] else '⚠️'} `{ev['name']}` {ev['error'] or ''}")
                    elif ev["type"] in ("reply", "error"):
                        reply = ev["text"]
                    elif ev["type"] == "preview":
                        ss.awaiting = True
                    elif ev["type"] == "order":
                        ss.order_id = ev["order"]["id"]
        except httpx.HTTPError:
            reply = "Connection problem. Please try again."
        status.update(label="What Genie did", state="complete", expanded=False)
    ss.log.append(("assistant", reply))
    st.rerun()


for role, text in ss.log:
    with st.chat_message(role):
        st.markdown(text.replace("\n", "  \n"))

picked = None
if not ss.log:
    ideas = ["Spicy veg under ₹300, no peanuts", "Chicken biryani for two", "A dessert under 150"]
    for col, idea in zip(st.columns(3), ideas):
        if col.button(idea, use_container_width=True):
            picked = idea
if ss.awaiting and st.button("Yes, place this order", type="primary"):
    picked = "yes"
typed = st.chat_input("What would you like to eat?")

with st.sidebar:
    st.header("Your cart")
    res = call("GET", "/cart")
    if res.status_code == 401:
        ss.token = None
        st.rerun()
    cart = res.json()
    if cart["items"]:
        rows = "".join(f"<div><span>{i['quantity']} × {html.escape(i['name'])}</span><span>₹{i['line_total']}"
                       "</span></div>" for i in cart["items"])
        st.markdown(f'<div class="ticket"><b>{html.escape(cart["restaurant_name"])}</b>{rows}'
                    f'<div class="total"><span>Total</span><span>₹{cart["total"]}</span></div>'
                    f'<small>Arrives in about {cart["eta_minutes"]} min</small></div>', unsafe_allow_html=True)
    else:
        st.caption("Empty. Ask Genie for a dish.")

    @st.fragment(run_every=10)
    def tracker():
        if ss.order_id:
            res = call("GET", f"/orders/{ss.order_id}")
            if res.is_success:
                steps = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
                status = res.json()["status"]
                st.subheader("Latest order")
                if status in steps:
                    st.progress((steps.index(status) + 1) / 5, status.replace("_", " ").capitalize())
                else:
                    st.write("Cancelled")

    tracker()
    if st.button("New chat"):
        call("DELETE", "/chat")
        ss.log, ss.awaiting = [], False
        st.rerun()
    if st.button("Log out"):
        ss.clear()
        st.rerun()

if picked or typed:
    send(picked or typed)
