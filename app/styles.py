"""CraftMyCareer visual system and reusable UI components."""
import html

import streamlit as st


PALETTE = {
    "profile": "#D96C91",
    "opportunity": "#6B5CE7",
    "skill": "#279B83",
    "resume": "#D88B42",
    "interview": "#438CC5",
    "crafty": "#7957D5",
    "tracker": "#438F70",
}


def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        :root {
            --cmc-ink: #28263A;
            --cmc-muted: #77758A;
            --cmc-line: #E9E6F0;
            --cmc-paper: #F8F7FB;
            --cmc-purple: #6B5CE7;
            --cmc-purple-dark: #5143C6;
            --cmc-shadow: 0 8px 24px rgba(42, 35, 76, .055);
        }
        .stApp { background: var(--cmc-paper); color: var(--cmc-ink); }
        .block-container {
            max-width: 1370px;
            padding-top: 1.8rem !important;
            padding-bottom: 3.2rem !important;
        }
        #MainMenu, footer { visibility: hidden; }
        header[data-testid="stHeader"] { background: transparent; }
        h1, h2, h3, h4 { color: var(--cmc-ink); letter-spacing: -.025em; }
        p, li, label { color: #48465A; }

        /* Branded page header */
        .cmc-hero {
            animation:cmcFadeUp .42s ease both;
            --hero-a: #6B5CE7;
            --hero-b: #9B83F1;
            position: relative;
            overflow: hidden;
            padding: 1.65rem 1.9rem;
            border-radius: 22px;
            color: white;
            margin: .1rem 0 1.45rem 0;
            background: linear-gradient(118deg, var(--hero-a), var(--hero-b));
            box-shadow: 0 12px 28px color-mix(in srgb, var(--hero-a) 20%, transparent);
        }
        .cmc-hero:after {
            content: "";
            position: absolute;
            width: 220px; height: 220px;
            right: -54px; top: -110px;
            border: 1px solid rgba(255,255,255,.22);
            border-radius: 50%;
            box-shadow: 0 0 0 28px rgba(255,255,255,.055), 0 0 0 58px rgba(255,255,255,.04);
            pointer-events: none;
        }
        .cmc-hero--profile { --hero-a:#C65D85; --hero-b:#E69AB2; }
        .cmc-hero--opportunity { --hero-a:#5748CB; --hero-b:#8A79ED; }
        .cmc-hero--skill { --hero-a:#16866F; --hero-b:#54B7A0; }
        .cmc-hero--resume { --hero-a:#B96C2D; --hero-b:#E5A65E; }
        .cmc-hero--interview { --hero-a:#3476AD; --hero-b:#71B1D7; }
        .cmc-hero--crafty { --hero-a:#654BC2; --hero-b:#A17FE8; }
        .cmc-hero--tracker { --hero-a:#367C61; --hero-b:#76B99A; }
        .cmc-hero h1 { color:#fff !important; font-size:clamp(1.55rem, 3vw, 2rem); font-weight:760; margin:0; }
        .cmc-hero p { color:rgba(255,255,255,.9) !important; font-size:.98rem; margin:.42rem 0 0; max-width:760px; }
        .cmc-badge {
            display:inline-flex; align-items:center;
            background:rgba(255,255,255,.17); border:1px solid rgba(255,255,255,.2);
            padding:.26rem .72rem; border-radius:999px; font-size:.69rem;
            font-weight:750; letter-spacing:.09em; margin-bottom:.72rem;
        }

        /* Crafty insight strip */
        .crafty-tip {
            display:flex; gap:.7rem; align-items:flex-start;
            background:linear-gradient(110deg,#F0ECFF,#F4F0FF 55%,#EAF7F3);
            border:1px solid #E4DDFB; border-left:4px solid #7957D5;
            padding:.9rem 1.05rem; border-radius:13px;
            margin:.25rem 0 1.1rem; color:#494064; font-size:.91rem;
        }
        .crafty-tip strong { color:#5B43B4; }

        /* Streamlit cards and surfaces */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background:#FFFFFF !important; border:1px solid var(--cmc-line) !important;
            border-radius:17px !important; box-shadow:var(--cmc-shadow) !important;
        }
        div[data-testid="stExpander"] {
            border:1px solid var(--cmc-line) !important; border-radius:13px !important;
            background:#fff !important;
        }
        div[data-testid="stExpander"] details summary { padding:.55rem .8rem; }
        div[data-testid="stMetric"] {
            background:linear-gradient(145deg,#fff,#FBFAFF); border:1px solid var(--cmc-line);
            border-radius:15px; padding:.85rem 1rem; box-shadow:0 3px 12px rgba(40,35,70,.035);
        }
        div[data-testid="stMetric"] label { color:var(--cmc-muted) !important; font-size:.8rem; }
        div[data-testid="stMetricValue"] { color:var(--cmc-ink) !important; font-weight:750; }

        /* Inputs */
        .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"],
        .stDateInput input, .stNumberInput input {
            border-radius:10px !important; border-color:#DDD9E8 !important; background:#fff !important;
        }
        div[data-baseweb="select"] > div:focus-within,
        .stTextInput input:focus, .stTextArea textarea:focus { border-color:#8B7BEA !important; }

        /* Buttons: explicit foreground/background for every Streamlit button kind.
           Streamlit's theme can otherwise leave inherited text low-contrast. */
        .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button,
        [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] {
            border-radius:11px !important; font-weight:700 !important; min-height:2.65rem;
            transition:transform .16s ease, box-shadow .16s ease, background .16s ease;
            border:1px solid #DCD7EB !important;
            background:#FFFFFF !important; color:#29263C !important;
        }
        .stButton > button *, .stFormSubmitButton > button *, .stDownloadButton > button *,
        [data-testid="stBaseButton-secondary"] *, [data-testid="stBaseButton-primary"] * {
            color:inherit !important; opacity:1 !important;
        }
        .stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {
            transform:translateY(-1px); box-shadow:0 5px 14px rgba(50,42,95,.1);
            border-color:#A99DEB !important; background:#F7F5FF !important;
        }
        .stButton > button:focus-visible, .stFormSubmitButton > button:focus-visible,
        .stDownloadButton > button:focus-visible {
            outline:3px solid rgba(107,92,231,.28) !important; outline-offset:2px !important;
        }
        .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
        [data-testid="stBaseButton-primary"] {
            background:#6554D8 !important; color:#FFFFFF !important; border:1px solid #6554D8 !important;
            box-shadow:0 5px 13px rgba(107,92,231,.2);
        }
        .stButton > button[kind="primary"] *, .stFormSubmitButton > button[kind="primary"] *,
        [data-testid="stBaseButton-primary"] * { color:#FFFFFF !important; }
        .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover,
        [data-testid="stBaseButton-primary"]:hover {
            background:#5142C4 !important; border-color:#5142C4 !important;
        }
        .stButton > button:disabled, .stFormSubmitButton > button:disabled,
        .stDownloadButton > button:disabled {
            color:#77758A !important; background:#EEEAF5 !important; border-color:#E2DEEA !important;
            opacity:1 !important; cursor:not-allowed !important;
        }

        /* Sidebar / workspace navigation */
        section[data-testid="stSidebar"] {
            background:#FFFFFF !important; border-right:1px solid #EAE7F0;
        }
        section[data-testid="stSidebar"] > div { padding-top:1.15rem; }
        section[data-testid="stSidebar"] div[data-testid="stRadio"] label {
            border-radius:11px; padding:.48rem .62rem; margin:.12rem 0;
            transition:background .15s ease;
        }
        section[data-testid="stSidebar"] div[data-testid="stRadio"] label:hover { background:#F3F0FF; }
        section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has(input:checked) {
            background:#EEEAFE; border:1px solid #E2DCFF;
        }
        section[data-testid="stSidebar"] div[data-testid="stRadio"] label:has(input:checked) p {
            color:#5545C2 !important; font-weight:700;
        }
        .cmc-brand { display:flex; align-items:center; gap:.7rem; padding:.2rem .1rem .35rem; }
        .cmc-brand-mark {
            width:42px; height:42px; display:flex; align-items:center; justify-content:center;
            border-radius:14px; color:#fff; font-size:1.25rem;
            background:linear-gradient(135deg,#6552D2,#9A7EEB);
            box-shadow:0 5px 12px rgba(101,82,210,.22);
        }
        .cmc-brand-name { color:#29263C; font-size:1.05rem; font-weight:800; letter-spacing:-.03em; }
        .cmc-brand-tag { color:#858197; font-size:.72rem; margin-top:-2px; }
        section[data-testid="stSidebar"] [data-testid="stAlert"] { border-radius:12px; }

        /* Tables and compact dashboard surfaces */
        div[data-testid="stDataFrame"] { border:1px solid #E9E6F0; border-radius:14px; overflow:hidden; }
        .cmc-section-kicker { color:#77758A; font-size:.72rem; font-weight:800; letter-spacing:.09em; text-transform:uppercase; }

        /* Tabs and separators */
        .stTabs [data-baseweb="tab-list"] { gap:.35rem; }
        .stTabs [data-baseweb="tab"] { border-radius:9px 9px 0 0; padding:.55rem .85rem; }
        hr { border-color:#EAE7F0 !important; }

        /* CraftMyCareer motion and semantic color system */
        :root {
            --cmc-purple:#6547D9; --cmc-green:#17A889; --cmc-amber:#E9A23B;
            --cmc-blue:#4389D8; --cmc-coral:#E56D83; --cmc-soft:#F3F0FA;
        }
        @keyframes cmcFadeUp {
            from { opacity:0; transform:translateY(12px); }
            to { opacity:1; transform:translateY(0); }
        }
        @keyframes cmcLetterIn {
            from { opacity:0; transform:translateY(8px); }
            to { opacity:1; transform:translateY(0); }
        }
        @keyframes cmcNumberReveal {
            from { opacity:0; transform:translateY(7px) scale(.94); }
            to { opacity:1; transform:translateY(0) scale(1); }
        }
        @keyframes cmcProgressIn { from { width:0; } }
        .cmc-animate-in { animation:cmcFadeUp .48s ease both; }
        .cmc-crafty-greeting { font-size:1.35rem; line-height:1.45; font-weight:800; color:#30264F; margin:.15rem 0 .6rem; }
        .cmc-typing-char { display:inline-block; opacity:0; animation:cmcLetterIn .28s ease forwards; }
        .cmc-home-welcome {
            position:relative; overflow:hidden; border-radius:22px; padding:1.65rem 1.9rem;
            color:#fff; margin:.15rem 0 1.4rem;
            background:radial-gradient(circle at 88% 12%,rgba(255,255,255,.22),transparent 28%),
                       linear-gradient(115deg,#5140B5 0%,#765FDC 58%,#A18BEA 100%);
            box-shadow:0 13px 30px rgba(80,65,170,.16); animation:cmcFadeUp .5s ease both;
        }
        .cmc-home-welcome:after { content:""; position:absolute; width:230px;height:230px;right:-90px;bottom:-145px;
            border:1px solid rgba(255,255,255,.25);border-radius:50%;box-shadow:0 0 0 25px rgba(255,255,255,.05),0 0 0 55px rgba(255,255,255,.035); }
        .cmc-home-eyebrow { color:rgba(255,255,255,.78);font-size:.68rem;font-weight:800;letter-spacing:.12em; }
        .cmc-home-welcome h1 { color:#fff!important;font-size:clamp(1.65rem,3vw,2.35rem);margin:.45rem 0 .25rem;letter-spacing:-.045em; }
        .cmc-home-welcome h1 span { color:#FFE6A8; }
        .cmc-home-welcome p { color:rgba(255,255,255,.9)!important;margin:.25rem 0 .65rem;font-size:.98rem; }
        .cmc-home-crafty { color:#fff;background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.18);
            display:inline-block;padding:.45rem .72rem;border-radius:11px;font-size:.8rem; }
        .cmc-home-metric,.cmc-tracker-metric { background:linear-gradient(145deg,var(--metric-bg),#fff 125%);
            border:1px solid color-mix(in srgb,var(--metric-color) 17%,#fff);border-radius:16px;
            padding:1rem 1.05rem;min-height:126px;box-shadow:0 5px 16px rgba(42,35,76,.045);
            transition:transform .2s ease,box-shadow .2s ease; }
        .cmc-home-metric:hover,.cmc-tracker-metric:hover { transform:translateY(-3px);box-shadow:0 10px 22px rgba(42,35,76,.09); }
        .cmc-home-metric-icon { color:var(--metric-color);font-size:1.05rem;font-weight:900; }
        .cmc-home-metric-value,.cmc-tracker-metric-value { color:var(--metric-color);font-size:2rem;font-weight:850;line-height:1.2;margin:.35rem 0 .1rem;animation:cmcNumberReveal .55s cubic-bezier(.2,.8,.2,1) both; }
        .cmc-home-metric-label,.cmc-tracker-metric-top small { color:#77758A;font-size:.78rem;font-weight:700; }
        .cmc-tracker-metric { min-height:112px;padding:.85rem 1rem; }
        .cmc-tracker-metric-top { display:flex;align-items:center;justify-content:space-between;color:var(--metric-color);font-size:1.1rem;font-weight:800; }
        .cmc-tracker-metric-value { font-size:1.85rem;margin-top:.35rem; }
        .cmc-progress-heading { display:flex;justify-content:space-between;align-items:center;color:#77758A;font-size:.8rem;margin:.3rem 0 .45rem; }
        .cmc-progress-heading strong { color:#5B43B4;font-size:1rem; }
        .cmc-progress-track { width:100%;height:9px;border-radius:99px;background:#EEEAF7;overflow:hidden;margin-bottom:.85rem; }
        .cmc-progress-fill { height:100%;border-radius:99px;background:linear-gradient(90deg,#6547D9,#A18BEA);animation:cmcProgressIn .9s ease both; }
        .cmc-checklist-row { display:flex;gap:.6rem;align-items:center;padding:.42rem 0;font-size:.86rem;color:#555267; }
        .cmc-checklist-row.is-done span { display:inline-flex;width:21px;height:21px;align-items:center;justify-content:center;border-radius:50%;background:#E2F5EC;color:#16865F;font-weight:900; }
        .cmc-checklist-row.is-pending span { color:#A39DB2;width:21px;text-align:center; }
        .cmc-next-step { display:flex;gap:.7rem;align-items:center;padding:.8rem;background:#F4F1FF;border:1px solid #E8E1FF;border-radius:13px;color:#514775;font-size:.9rem;line-height:1.5;margin:.35rem 0 .85rem; }
        .cmc-next-step-icon { flex:0 0 34px;height:34px;display:grid;place-items:center;border-radius:11px;background:#E6DFFF;color:#6547D9;font-size:1.1rem; }
        .cmc-quick-card { display:flex;flex-direction:column;gap:.35rem;min-height:112px;padding:.85rem .9rem;background:#fff;border:1px solid #E9E6F0;border-radius:14px;box-shadow:0 4px 14px rgba(42,35,76,.035);transition:transform .18s ease,border-color .18s ease,box-shadow .18s ease; }
        .cmc-quick-card:hover { transform:translateY(-3px);border-color:#CFC5F5;box-shadow:0 9px 18px rgba(42,35,76,.075); }
        .cmc-quick-card div { font-size:1.15rem; }.cmc-quick-card strong { color:#302D43;font-size:.88rem; }
        .cmc-quick-card span { color:#77758A;font-size:.75rem;line-height:1.4; }
        .cmc-muted-inline { color:#77758A;font-size:.84rem;font-weight:400; }
        .cmc-status-pill { display:inline-block;border-radius:999px;padding:.27rem .62rem;background:#F0EBFF;color:#5B43B4;font-size:.72rem;font-weight:750; }
        @media (prefers-reduced-motion: reduce) {
            *,*::before,*::after { animation-duration:.01ms!important;animation-iteration-count:1!important;scroll-behavior:auto!important;transition-duration:.01ms!important; }
        }

        /* Welcome / invitation-style authentication experience */
        .cmc-auth-intro {
            min-height: 510px; height:100%; position:relative; overflow:hidden;
            display:flex; flex-direction:column; justify-content:space-between;
            padding:2.1rem; border-radius:24px; color:#fff;
            background: radial-gradient(circle at 88% 12%, rgba(255,255,255,.24), transparent 28%),
                        radial-gradient(circle at 8% 90%, rgba(174,224,210,.24), transparent 34%),
                        linear-gradient(145deg,#4F42B5 0%,#7661D9 54%,#A38BEA 100%);
            box-shadow:0 18px 42px rgba(80,65,170,.18);
        }
        .cmc-auth-intro:after {
            content:""; position:absolute; width:280px; height:280px; right:-115px; bottom:-135px;
            border:1px solid rgba(255,255,255,.25); border-radius:50%;
            box-shadow:0 0 0 30px rgba(255,255,255,.055),0 0 0 65px rgba(255,255,255,.04);
            pointer-events:none;
        }
        .cmc-auth-brand { display:flex; align-items:center; gap:.75rem; position:relative; z-index:1; }
        .cmc-auth-brand-mark { width:44px;height:44px;border-radius:15px;display:flex;align-items:center;justify-content:center;
            background:rgba(255,255,255,.18);border:1px solid rgba(255,255,255,.25);font-size:1.35rem; }
        .cmc-auth-brand-name { color:#fff;font-weight:850;font-size:1.15rem;letter-spacing:-.03em; }
        .cmc-auth-brand-tag { color:rgba(255,255,255,.78);font-size:.72rem; }
        .cmc-auth-copy { position:relative;z-index:1;margin:2.2rem 0; }
        .cmc-auth-eyebrow { display:inline-block;border:1px solid rgba(255,255,255,.27);background:rgba(255,255,255,.13);
            border-radius:999px;padding:.34rem .72rem;font-size:.68rem;font-weight:800;letter-spacing:.1em;color:#fff; }
        .cmc-auth-copy h1 { color:#fff !important;font-size:clamp(2rem,3.2vw,2.8rem);line-height:1.08;letter-spacing:-.045em;margin:1rem 0 .8rem; }
        .cmc-auth-copy p { color:rgba(255,255,255,.88) !important;font-size:1rem;line-height:1.65;max-width:440px; }
        .cmc-auth-feature-row { display:flex;gap:.55rem;flex-wrap:wrap;position:relative;z-index:1; }
        .cmc-auth-feature { display:flex;align-items:center;gap:.42rem;padding:.58rem .72rem;border-radius:12px;
            background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.2);color:#fff;font-size:.78rem;font-weight:650; }
        .cmc-auth-footer { position:relative;z-index:1;color:rgba(255,255,255,.78);font-size:.78rem;margin-top:1.5rem; }
        .cmc-auth-form-title { font-size:1.55rem;font-weight:800;letter-spacing:-.04em;color:#29263C;margin:.2rem 0 .25rem; }
        .cmc-auth-form-subtitle { color:#77758A;font-size:.9rem;margin-bottom:1rem; }
        .cmc-auth-note { border:1px solid #E6E0F8;background:#F4F1FF;border-radius:12px;padding:.72rem .85rem;
            color:#514775;font-size:.78rem;line-height:1.5;margin-top:.8rem; }
        div[data-testid="stTabs"] button[role="tab"] { font-weight:700; }
        @media (max-width: 900px) {
            .cmc-auth-intro { min-height:360px;padding:1.5rem;margin-bottom:.8rem; }
            .cmc-auth-copy { margin:1.4rem 0; }
            .cmc-auth-copy h1 { font-size:2rem; }
        }
        @media (max-width: 760px) {
            .cmc-auth-intro { min-height:320px; }
            .cmc-auth-feature { font-size:.72rem;padding:.48rem .58rem; }
        }

        @media (max-width: 760px) {
            .block-container { padding:1rem 1rem 2rem !important; }
            .cmc-hero { padding:1.25rem 1.2rem; border-radius:17px; }
            .cmc-hero p { font-size:.9rem; }
        }

        /* Crafty chat: distinct transcript, speaker bubbles and composer */
        .cmc-chat-section-title { color:#30264F;font-size:1rem;font-weight:850;margin:.05rem 0 .8rem; }
        .cmc-chat-composer-title { color:#30264F;font-size:.95rem;font-weight:800;margin:0 0 .55rem; }
        div[data-testid="stChatMessage"] { border-radius:16px; padding:.8rem 1rem; margin:.55rem 0; }
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
            background:#F1EEFA; border:1px solid #E4DDF7;
        }
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
            background:#FFFFFF; border:1px solid #E7E2F1; box-shadow:0 4px 14px rgba(42,35,76,.045);
        }
        div[data-testid="stChatMessage"] p { line-height:1.58; }
        div[data-testid="stExpander"] { border:1px solid #E5E0F0!important; border-radius:12px!important; background:#FAF9FD; }
        div[data-testid="stForm"] { border:0!important; padding:0!important; }
        div[data-testid="stTextInput"] input { border-radius:12px!important; }
        .cmc-doc-preview { background:#fff;border:1px solid #E9E6F0;border-radius:12px;padding:1rem 1.1rem; }
        .cmc-doc-preview h3 { color:#5143C6;font-size:1rem;font-weight:850;border-bottom:1px solid #EAE6F3;padding-bottom:.35rem;margin-top:1rem; }
        @media (prefers-reduced-motion: reduce) {
            div[data-testid="stChatMessage"] { scroll-behavior:auto; }
        }


        /* Skill pills (Profile Crafter, Skill Crafter) */
        .pill-wrap { display:flex; flex-wrap:wrap; gap:.4rem; margin:.2rem 0 .9rem; }
        .pill-green, .pill-red, .pill-amber { display:inline-block; padding:.24rem .68rem; border-radius:999px;
            font-size:.8rem; font-weight:650; line-height:1.35; border:1px solid transparent; }
        .pill-green { background:#E6F5EF; color:#1F6B57; border-color:#C7E8DC; }
        .pill-red { background:#FDEAEA; color:#A33A3A; border-color:#F6CACA; }
        .pill-amber { background:#FFF3E0; color:#9A6420; border-color:#F5DDB5; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero(title: str, subtitle: str, badge: str = "CRAFTMYCAREER", accent: str = "opportunity") -> None:
    safe_title = html.escape(title)
    safe_subtitle = html.escape(subtitle)
    safe_badge = html.escape(badge)
    safe_accent = accent if accent in PALETTE else "opportunity"
    st.markdown(
        f'<section class="cmc-hero cmc-hero--{safe_accent}">'
        f'<div class="cmc-badge">{safe_badge}</div>'
        f'<h1>{safe_title}</h1><p>{safe_subtitle}</p></section>',
        unsafe_allow_html=True,
    )


def render_crafty_tip(message: str) -> None:
    safe_message = html.escape(message)
    st.markdown(
        f'<div class="crafty-tip"><span>✨</span><span><strong>Crafty tip</strong><br>{safe_message}</span></div>',
        unsafe_allow_html=True,
    )




def render_pills(items: list[str], variant: str = "green", empty_text: str = "None") -> None:
    if not items:
        st.caption(empty_text)
        return
    safe_items = [html.escape(str(item)) for item in items]
    cls = {"green": "pill-green", "red": "pill-red", "amber": "pill-amber"}.get(variant, "pill-green")
    html_pills = '<div class="pill-wrap">' + " ".join(f'<span class="{cls}">{x}</span>' for x in safe_items) + "</div>"
    st.markdown(html_pills, unsafe_allow_html=True)