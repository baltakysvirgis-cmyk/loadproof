"""Full-screen PITCH MODE: four keynote-style screens. Open with ?pitch=1 (also the default for ?demo=1).

Navigation: big Back / Next buttons, or ?pitch=1&s=1..4. Numbers come from the live ledger/wallet code.
"""
import base64
import io
import json
from pathlib import Path

import streamlit as st

import ledger
import wallet

ROOT = Path(__file__).parent
N = 4
CSS = """<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], header, footer, #MainMenu,
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] {display:none !important;}
.stApp {background: radial-gradient(ellipse at top, #12301f 0%, #0a1a12 55%, #050c08 100%) !important; color:#eef5ef;}
.block-container {padding: 1.6rem 3rem 0.6rem 3rem !important; max-width: 1400px !important;}
.p-kicker {font-size:15px; letter-spacing:.25em; text-transform:uppercase; color:#7fbf8f; font-weight:600;}
.p-head {font-size:58px; font-weight:800; line-height:1.05; color:#ffffff; margin:6px 0 4px 0;}
.p-sub {font-size:22px; color:#b9d3bf; margin:4px 0;}
.p-big {font-size:120px; font-weight:900; line-height:1; color:#ff4d4d; text-shadow:0 0 40px rgba(255,77,77,.35);}
.p-stat {font-size:34px; font-weight:800; color:#ffffff;}
.p-foot {font-size:13px; color:#6f8f78; text-align:center; margin-top:10px;}
.p-badge {display:inline-block; font-size:34px; font-weight:800; padding:14px 28px; border-radius:16px;}
.p-ok {background:#1f7a4a; color:#fff;} .p-bad {background:#c62828; color:#fff; box-shadow:0 0 40px rgba(198,40,40,.5);}
.p-bar {height:46px; border-radius:10px; display:flex; align-items:center; padding-left:16px; font-size:22px; font-weight:700; color:#fff; margin:10px 0;}
.p-phone {width:330px; margin:0 auto; background:#111; border:10px solid #2a2a2a; border-radius:42px; padding:18px 16px 22px 16px; box-shadow:0 20px 60px rgba(0,0,0,.6);}
.p-node {background:rgba(255,255,255,.06); border:1px solid rgba(127,191,143,.35); border-radius:20px; padding:22px 10px; text-align:center;}
.p-node .i {font-size:72px;} .p-node .t {font-size:32px; font-weight:800; color:#fff;} .p-node .d {font-size:20px; color:#b9d3bf;}
.st-key-pitch_forge label:not(:has(input:checked)) > div:nth-of-type(1) {background-color:#4c6b57 !important;}
.st-key-pitch_forge label > div:nth-of-type(1) {transform:scale(1.5); margin-right:14px;}
.p-arrow {font-size:54px; color:#7fbf8f; text-align:center; padding-top:52px;}
div.stButton > button p {font-size:24px !important; font-weight:700 !important;}
.st-key-p_nav {position:fixed; bottom:14px; left:3rem; width:calc(100% - 6rem) !important; max-width:1300px; z-index:10;}
.p-gap {height:34px;}
.p-brand {position:fixed; top:18px; right:3rem; font-size:18px; font-weight:800; color:#7fbf8f; z-index:10;}
div.stButton > button {padding:12px 0 !important; border-radius:14px !important;
  background:#1f7a4a !important; color:#fff !important; border:none !important;}
div.stButton > button:disabled {background:#1c2a22 !important; color:#4b5d51 !important;}
.stCheckbox label p, [data-testid="stWidgetLabel"] p, label p {font-size:24px !important; color:#eef5ef !important;}
.p-foot {font-size:15px !important;}
</style>"""


def _data():
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    lt1 = next(p for p in plots if p["id"] == "LT1")
    entries = wallet.build_wallet(lt1, wb)
    return lt1, wb, entries, ledger.judge_plot(lt1, wb)


@st.cache_data
def _before_after_pair():
    """True-colour BEFORE / AFTER panels cropped from the cached Sentinel-2 figure (satellite.py output)."""
    from PIL import Image
    img = ROOT / "cache" / "LT1_before_after.png"
    if not img.exists():
        return None
    im = Image.open(img).convert("RGB")
    out = []
    for box, lab, col in (((117, 97, 431, 515), "BEFORE · Sep 2025", "#7fbf8f"),
                          ((559, 97, 873, 515), "AFTER · Sep 2026", "#ff6b6b")):
        buf = io.BytesIO()
        im.crop(box).save(buf, format="PNG")
        out.append((base64.b64encode(buf.getvalue()).decode(), lab, col))
    return out


def _img_b64(path):
    return base64.b64encode(Path(path).read_bytes()).decode()


def _head(kicker, head, *subs):
    st.markdown(f"<div class='p-kicker'>{kicker}</div><div class='p-head'>{head}</div>"
                + "".join(f"<div class='p-sub'>{s}</div>" for s in subs), unsafe_allow_html=True)


def screen1(lt1, wb, entries, r):
    claimed = float(wb[wb["plot_id"] == "LT1"]["volume_m3"].sum())
    dep = entries[0]["m3"]
    radar = lt1.get("radar", {})
    _head("1 · The lie", f"Paper says {claimed:,.0f} m³. Space says {dep:,.0f}.")
    left, right = st.columns([3, 2], vertical_alignment="center")
    with left:
        pair = _before_after_pair()
        if pair:
            st.markdown(
                "<div style='display:flex;gap:18px;justify-content:center'>" + "".join(
                    f"<div style='text-align:center'><img src='data:image/png;base64,{b}' style='height:400px;"
                    f"border-radius:14px;border:3px solid {c}'><div class='p-sub' style='font-weight:700;color:{c}'>"
                    f"{lab}</div></div>" for b, lab, c in pair) + "</div>", unsafe_allow_html=True)
    with right:
        when = (f"{radar['last_radar_before'][8:10]}–{radar['first_radar_after'][8:10]} Dec 2025"
                if radar.get("last_radar_before") else lt1["satellite"].get("cut_date"))
        st.markdown(f"<div class='p-stat' style='font-size:64px'>{lt1['satellite']['cut_ha']} ha cut</div>"
                    f"<div class='p-sub' style='font-size:28px'>cut between {when} (Sentinel-1 radar)</div>"
                    f"<div class='p-sub'>A {lt1['satellite']['cut_ha']} ha cut yields at most {dep:,.0f} m³. "
                    f"Waybills claim {claimed / dep:.1f}× that.</div>", unsafe_allow_html=True)


def screen2(lt1, wb, entries, r):
    dep, bal = entries[0]["m3"], entries[-1]["balance"]
    withdrawn = sum(e["m3"] for e in entries[1:])
    _head("2 · The proof", "The forest's bank account is overdrawn.")
    left, right = st.columns([3, 2], vertical_alignment="center")
    with left:
        bal_txt = f"{bal:+,.0f}".replace("-", "−")
        st.markdown(f"<div class='p-gap'></div><div class='p-big'>{bal_txt} m³</div>"
                    f"<div class='p-bar' style='background:#1f7a4a;width:{100 * dep / withdrawn:.0f}%'>"
                    f"Satellite deposit {dep:,.0f} m³</div>"
                    f"<div class='p-bar' style='background:#c62828;width:100%'>Waybill withdrawals {withdrawn:,.0f} m³</div>",
                    unsafe_allow_html=True)
    with right:
        st.markdown("<div class='p-gap'></div>", unsafe_allow_html=True)
        forged = st.toggle("🧪 Tamper with the paperwork", key="pitch_forge")
        ok = wallet.verify_anchor("LT1", entries)[0]
        if forged and len(entries) > 5:
            fe = [dict(e) for e in entries]
            fe[5]["m3"] = round(fe[5]["m3"] - 10, 1)
            ok = wallet.verify(fe) is None
        badge = ("<span class='p-badge p-ok'>✅ LEDGER INTACT</span>" if ok else
                 "<span class='p-badge p-bad'>❌ LEDGER BROKEN</span>")
        st.markdown(f"<div style='margin-top:26px'>{badge}</div><div class='p-sub' style='margin-top:14px'>"
                    "Every waybill is hash-chained. Change one number and the chain breaks.</div>",
                    unsafe_allow_html=True)


def _qr_b64(url):
    import qrcode
    buf = io.BytesIO()
    qrcode.make(url, border=1).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def screen3(lt1, wb, entries, r, phone_url):
    _head("3 · At the gate", "Every truck gets a verdict in 2 seconds.")
    reasons = [r["reasons"][0].split(" (")[0].replace("m3", "m³"),
               "Load dated before the forest was cut", "Paperwork reused from an earlier load"]
    url = phone_url("W-1001")
    left, mid, right = st.columns([1, 3, 3], vertical_alignment="center")
    with mid:
        st.markdown(
            "<div class='p-phone'><div style='font-size:14px;color:#aaa;text-align:center'>Waybill W-1001 · plot LT1</div>"
            "<div style='background:#d62828;border-radius:16px;text-align:center;padding:18px;margin:10px 0'>"
            "<div style='font-size:64px;font-weight:900;color:#fff;line-height:1'>RED</div>"
            "<div style='color:#ffe;font-size:15px'>do not accept this load</div></div>"
            + "".join(f"<div style='font-size:16px;color:#eee;margin:8px 2px'>• {x}</div>" for x in reasons)
            + "</div>", unsafe_allow_html=True)
    with right:
        st.markdown(f"<div style='text-align:center'><img src='data:image/png;base64,{_qr_b64(url)}' "
                    "style='width:230px;border-radius:12px;background:#fff;padding:8px'>"
                    "<div class='p-sub'>Scan it: try it on your phone</div></div>", unsafe_allow_html=True)


def screen4(*_):
    _head("4 · The witness", "A satellite witness on every log pile.")
    nodes = [("🛰️", "Space", "Sentinel-1/2 measure every cut"), ("🪵", "Stump / Truck", "Kinéis tag signs each load"),
             ("🏦", "Market", "Wallet + EUDR check at the gate")]
    st.markdown("<div class='p-gap'></div><div class='p-gap'></div>", unsafe_allow_html=True)
    cols = st.columns([4, 1, 4, 1, 4])
    for i, (icon, t, d) in enumerate(nodes):
        cols[2 * i].markdown(f"<div class='p-node'><div class='i'>{icon}</div><div class='t'>{t}</div>"
                             f"<div class='d'>{d}</div></div>", unsafe_allow_html=True)
        if i < 2:
            cols[2 * i + 1].markdown("<div class='p-arrow'>→</div>", unsafe_allow_html=True)
    st.markdown("<div class='p-sub' style='text-align:center;margin-top:28px;font-size:26px'>"
                "Prototype sends via Kinéis satellite IoT.</div>", unsafe_allow_html=True)


def render(phone_url):
    st.markdown(CSS, unsafe_allow_html=True)
    try:
        s = int(st.query_params.get("s", 1))
    except ValueError:
        s = 1
    s = min(max(s, 1), N)
    lt1, wb, entries, r = _data()
    if s == 1:
        screen1(lt1, wb, entries, r)
    elif s == 2:
        screen2(lt1, wb, entries, r)
    elif s == 3:
        screen3(lt1, wb, entries, r, phone_url)
    else:
        screen4()
    st.markdown("<div class='p-brand'>🌲 LoadProof</div>", unsafe_allow_html=True)
    nav = st.container(key="p_nav")
    b, mid, n = nav.columns([1, 3, 1], vertical_alignment="center")
    if b.button("◀  Back", disabled=s == 1, width="stretch", key="p_back"):
        st.query_params["s"] = str(s - 1)
        st.rerun()
    mid.markdown(f"<div class='p-foot'>{'●' * s}{'○' * (N - s)}<br>Real Sentinel data · synthetic waybills</div>",
                 unsafe_allow_html=True)
    if n.button("Next  ▶", disabled=s == N, width="stretch", key="p_next"):
        st.query_params["s"] = str(s + 1)
        st.rerun()
