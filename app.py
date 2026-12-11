"""Account-based, local Resume Parser Application."""

from datetime import datetime
from html import escape
import json
import os

import streamlit as st

from resume_parser.parser import ResumeParseError, parse_resume
from resume_parser.reports import make_csv, make_xlsx
from resume_parser.review import annotate_records, apply_verified_values, match_requirements, save_verified_values
from resume_parser.storage import authenticate, create_account, get_workspace, init_db, list_workspaces, save_workspace
from resume_parser import storage
from resume_parser.email_service import configured as email_configured, send_account_link
from resume_parser.backup import encrypt_backup, decrypt_backup

st.set_page_config(page_title="Resume Parser Application", page_icon="RP", layout="wide")
init_db()

for key, default in {
    "account": None, "records": [], "errors": [], "active_work_id": None,
    "work_title": "", "work_status": None, "page_target": None, "auth_view": "home",
}.items():
    st.session_state.setdefault(key, default)

st.markdown("""
<style>
:root{--bg:#0b111a;--rail:#0e1621;--surface:#121c29;--surface2:#172332;--line:#273647;--text:#e9eff3;--muted:#a4b1bd;--quiet:#748494;--blue:#6e9fce;--teal:#71d7c1;--gold:#c7ae7a}
.stApp{background:linear-gradient(140deg,#0d1722 0%,var(--bg) 50%,#0a121b 100%);color:var(--text)}
[data-testid="stHeader"]{background:rgba(11,17,26,.96)}
[data-testid="stMainBlockContainer"]{max-width:1380px;padding-top:1.3rem;padding-bottom:2.2rem}
[data-testid="stSidebar"]{background:var(--rail);border-right:1px solid #1e2b39}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:var(--muted)}
.stMarkdown,.stMarkdown p,.stMarkdown li,label,[data-testid="stWidgetLabel"] p{color:var(--text)}
h1,h2,h3{color:var(--text)!important;letter-spacing:-.025em}
.brand{display:flex;align-items:center;gap:.72rem;padding:.15rem 0 1.05rem;border-bottom:1px solid #202d3a;margin-bottom:1rem}
.brand-icon{width:38px;height:38px;display:grid;place-items:center;border-radius:9px;background:#172a3d;border:1px solid #36506b;color:#a9c8e8;font-size:.68rem;font-weight:800;letter-spacing:.04em}
.brand-name{color:#edf2f5;font-size:.81rem;font-weight:720;letter-spacing:.015em}
.brand-sub{color:var(--quiet);font-size:.68rem;margin-top:3px}
.local-badge{margin-left:auto;color:#a1dfd1;background:#152822;border:1px solid #315248;border-radius:6px;padding:.35rem .56rem;font-size:.61rem;font-weight:740;letter-spacing:.08em;text-transform:uppercase}
.heading-kicker{color:var(--blue);font-size:.65rem;font-weight:740;letter-spacing:.14em;text-transform:uppercase;margin-bottom:.4rem}
.heading-title{color:#f0f3f6;font-size:1.9rem;font-weight:680;letter-spacing:-.04em;line-height:1.12;margin:0}
.heading-copy{color:#9eacb9;font-size:.88rem;line-height:1.55;margin:.45rem 0 1.1rem;max-width:850px}
.section-title{font-size:1.02rem;color:#e6edf2;font-weight:650;letter-spacing:-.012em;margin:0 0 .5rem}
.section-note{font-size:.75rem;color:var(--quiet);margin:.05rem 0 .7rem}
[data-testid="stTextInput"] input,[data-testid="stTextArea"] textarea{background:#101a27!important;color:#e9eff3!important;border:1px solid #344658!important;border-radius:8px!important}
[data-testid="stTextInput"] input::placeholder,[data-testid="stTextArea"] textarea::placeholder{color:#82919e!important}
[data-testid="stSelectbox"] [data-baseweb="select"]>div,[data-testid="stMultiSelect"] [data-baseweb="select"]>div{background:#101a27!important;color:#e9eff3!important;border:1px solid #344658!important;border-radius:8px!important}
[data-testid="stFileUploader"] section{background:#101a27!important;border:1px dashed #405365!important;border-radius:9px!important}
[data-testid="stFileUploader"] section:hover{background:#142332!important;border-color:#6ab9ae!important}
[data-testid="stFileUploader"] section p,[data-testid="stFileUploader"] small,[data-testid="stFileUploader"] span{color:#bdc9d1!important}
[data-testid="stFileUploader"] button{background:#1b2938!important;color:#e1e9ee!important;border:1px solid #384b5f!important;border-radius:7px!important}
[data-testid="stBaseButton-primary"]{background:#72cbb8!important;color:#0d1816!important;border:1px solid #72cbb8!important;border-radius:8px!important;font-weight:740!important}
[data-testid="stBaseButton-primary"] p{color:#0d1816!important}
[data-testid="stBaseButton-secondary"],[data-testid="stDownloadButton"] button{background:#172331!important;color:#dce5eb!important;border:1px solid #344658!important;border-radius:8px!important}
[data-testid="stDownloadButton"] button:hover,[data-testid="stBaseButton-secondary"]:hover{border-color:#69b9aa!important;color:#a6ead8!important}
div[data-testid="stMetric"]{background:#121d29;border:1px solid #293949;border-radius:10px;padding:.75rem .9rem}
div[data-testid="stMetricLabel"] p{color:#92a2af!important;font-size:.65rem!important;letter-spacing:.1em;text-transform:uppercase}
div[data-testid="stMetricValue"]{color:#a4e2d2!important;font-weight:650}
[data-testid="stTabs"] [data-baseweb="tab-list"]{background:#101923;border:1px solid #253444;border-radius:9px;padding:4px;gap:3px}
[data-testid="stTabs"] button[role="tab"]{color:#9aa9b5;border-radius:6px;padding:.5rem .8rem}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"]{background:#1a2b3a;color:#dfeaf2;border-bottom:2px solid #71b9cd}
.candidate,.work-card{background:linear-gradient(130deg,#121c29,#101923);border:1px solid #293949;border-radius:10px;padding:.9rem 1rem;margin:.5rem 0}
.candidate:hover,.work-card:hover{border-color:#507081}
.candidate-head{display:flex;align-items:center;gap:.65rem;padding-bottom:.7rem;border-bottom:1px solid #253443}
.initials{flex:0 0 34px;width:34px;height:34px;border-radius:8px;display:grid;place-items:center;background:#192b3a;border:1px solid #344e63;color:#aac8e1;font-size:.7rem;font-weight:760}
.candidate-name{color:#eef2f5;font-size:.87rem;font-weight:675}
.candidate-file{color:#7f8e9b;font-size:.67rem;margin-top:3px}
.contact{margin-left:auto;text-align:right;color:#bfccd5;font-size:.71rem;line-height:1.55;overflow-wrap:anywhere}
.candidate-fields{display:grid;grid-template-columns:1fr 1.1fr 1.55fr;gap:.85rem;padding-top:.75rem}
.field-label{color:#8092a1;font-size:.58rem;font-weight:730;letter-spacing:.1em;text-transform:uppercase;margin-bottom:.23rem}
.field-text{color:#d0dae0;font-size:.75rem;line-height:1.45;overflow-wrap:anywhere}
.tag{display:inline-block;background:#1b302d;color:#addfd4;border:1px solid #2e4b46;border-radius:5px;padding:2px 7px;margin:2px 3px 2px 0;font-size:.64rem}
.review-tag{display:inline-block;background:#2c2920;color:#e2cc94;border:1px solid #5a4e31;border-radius:5px;padding:2px 7px;font-size:.6rem;margin-left:.35rem}
.duplicate-tag{display:inline-block;background:#302325;color:#e9b0aa;border:1px solid #684448;border-radius:5px;padding:2px 7px;font-size:.6rem;margin-left:.35rem}
.empty{border:1px dashed #314252;border-radius:10px;background:#101a26;padding:1.2rem;text-align:center;margin:.65rem 0}
.empty-title{color:#dce5eb;font-size:.75rem;font-weight:690;letter-spacing:.08em}
.empty-copy{color:#8c9daa;font-size:.8rem;line-height:1.5;max-width:550px;margin:.35rem auto 0}
.evidence-line{border-left:2px solid #456d74;padding:.3rem .6rem;margin:.3rem 0;background:#111c27;color:#aebdc7;font-size:.74rem}
.status-draft{color:#e1c991}.status-completed{color:#91d8bc}.status-archived{color:#9ca9b5}
[data-testid="stExpander"]{background:#111b27!important;border:1px solid #293949!important;border-radius:9px!important}
[data-testid="stExpander"] summary p{color:#e2e9ed!important}
[data-testid="stAlert"]{background:#17232d!important;border:1px solid #354958!important;color:#d2dee5!important;border-radius:8px!important}
[data-testid="stProgress"]>div{background:#1b2935!important}[data-testid="stProgress"]>div>div{background:#71d7c1!important}
[data-testid="stJson"]{background:#101923!important;color:#dce5eb!important}
.footnote{border-top:1px solid #202d3a;color:#748392;font-size:.67rem;line-height:1.5;margin-top:1.2rem;padding-top:.7rem}
@media(max-width:760px){.heading-title{font-size:1.55rem}.candidate-fields{grid-template-columns:1fr;gap:.55rem}.contact{max-width:48%;font-size:.65rem}}
.public-wrap{max-width:1150px;margin:0 auto}
.public-nav{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #253444;padding:.6rem 0 1.1rem;margin-bottom:4.2rem}
.public-actions{display:flex;justify-content:flex-end;gap:.45rem}
.hero-grid{display:grid;grid-template-columns:1.2fr .8fr;gap:3.4rem;align-items:center;padding:0 0 4rem}
.hero-title{font-size:clamp(2.8rem,6vw,5.1rem);line-height:.98;letter-spacing:-.065em;color:#f1f4f7;margin:.6rem 0 1.2rem;font-weight:700}
.hero-copy{font-size:1.05rem;line-height:1.75;color:#a6b5c1;max-width:650px}
.hero-visual{min-height:350px;position:relative;border:1px solid #263d4c;border-radius:24px;background:radial-gradient(ellipse at 50% 35%,#203e4a 0%,#142332 42%,#101923 76%);overflow:hidden;display:flex;align-items:center;justify-content:center}
.orbit{position:absolute;width:270px;height:270px;border:1px solid #557e87;border-radius:50%;opacity:.45}.orbit.o2{width:350px;height:350px;opacity:.22}.orbit.o3{width:440px;height:440px;opacity:.12}
.scan-card{position:relative;width:245px;padding:1.15rem;border:1px solid #46636c;border-radius:15px;background:linear-gradient(140deg,rgba(28,48,60,.98),rgba(15,25,36,.96));box-shadow:0 25px 80px #05090e99;transform:rotate(-4deg)}
.scan-top{display:flex;align-items:center;gap:.7rem;border-bottom:1px solid #344752;padding-bottom:.85rem;margin-bottom:.85rem}.scan-avatar{width:35px;height:35px;border-radius:10px;background:#29434a;display:grid;place-items:center;color:#b4e5d7;font-weight:700}.scan-line{height:6px;background:#354a55;border-radius:9px;margin:.5rem 0}.scan-line.short{width:53%}.scan-chip{display:inline-block;margin:3px;padding:4px 8px;background:#1b3735;border:1px solid #335c54;border-radius:20px;font-size:.59rem;color:#ace1d0}.proof{position:absolute;right:-12px;bottom:25px;background:#142924;border:1px solid #4e8a76;border-radius:12px;padding:.7rem .9rem;color:#bfefdb;font-size:.7rem;box-shadow:0 12px 40px #040a0c99;transform:rotate(4deg)}
.trust-row{display:grid;grid-template-columns:repeat(3,1fr);gap:.8rem;margin:1rem 0 4.5rem}.trust-card,.step-card,.about-card{padding:1.15rem;border:1px solid #293a48;border-radius:14px;background:linear-gradient(145deg,#14212c,#101923)}.trust-card b,.step-card b{display:block;color:#e7eff3;font-size:.86rem;margin:.5rem 0}.trust-card p,.step-card p,.about-card p{color:#94a6b3;font-size:.78rem;line-height:1.6;margin:0}.public-section{padding:0 0 4.4rem}.public-section h2{font-size:2rem;letter-spacing:-.04em;margin:.4rem 0 .65rem}.steps-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:.85rem;margin-top:1.2rem}.step-num{font-size:.65rem;color:#79d5bd;letter-spacing:.14em;font-weight:750}.about-band{display:grid;grid-template-columns:1fr 1fr;gap:1rem;align-items:stretch}.about-card.highlight{background:linear-gradient(135deg,#18332e,#12232b);border-color:#34594f}.public-foot{border-top:1px solid #253444;padding:1.2rem 0 2rem;color:#778996;font-size:.7rem}
@media(max-width:760px){.hero-grid,.about-band{grid-template-columns:1fr}.hero-grid{gap:1.2rem;padding-bottom:2.5rem}.hero-visual{min-height:280px}.public-nav{margin-bottom:2.4rem}.trust-row,.steps-grid{grid-template-columns:1fr}.public-section{padding-bottom:3rem}}
.stApp{background:radial-gradient(ellipse at 80% -5%,#18313b66,transparent 32%),linear-gradient(145deg,#0b111a,#0b121b 52%,#0d1720)}
[data-testid="stSidebar"]{min-width:275px!important;max-width:275px!important;background:linear-gradient(180deg,#0c141e,#101a25 66%,#0c141d)!important;border-right:1px solid #243543!important}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"]{gap:5px}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"]{padding:.61rem .72rem;border:1px solid transparent;border-radius:9px;transition:all .15s ease}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"]:hover{background:#14232d;border-color:#263d48}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"][aria-checked="true"]{background:linear-gradient(100deg,#18302f,#172631);border-color:#31554f;box-shadow:inset 2px 0 #77d2bb}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"]>div:first-child{display:none}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"] [data-testid="stMarkdownContainer"] p{font-size:.82rem;color:#afbdc7;margin:0}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"][aria-checked="true"] [data-testid="stMarkdownContainer"] p{color:#e1f0eb;font-weight:650}
[data-testid="stSidebar"] [data-testid="stPopover"] button{min-height:33px!important;padding:0 .45rem!important;font-size:.78rem!important;border-radius:8px!important}
.side-brand{display:flex;align-items:center;gap:.67rem}.side-title{color:#edf2f5;font-size:.82rem;font-weight:740;line-height:1.2}.side-subtitle{color:#778b99;font-size:.64rem;margin-top:4px}
.side-section{padding:.55rem .1rem .2rem;color:#6f8290;font-size:.59rem;font-weight:760;letter-spacing:.14em;text-transform:uppercase}
.side-user{display:flex;align-items:center;gap:.68rem;padding:.78rem;border:1px solid #283946;border-radius:11px;background:#121f29;margin-top:.35rem}.side-avatar{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;background:#203932;border:1px solid #3e6257;color:#b4e3d2;font-weight:750;font-size:.68rem}.side-user-name{color:#e0e8ec;font-size:.72rem;font-weight:650;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.side-user-meta{color:#80929e;font-size:.61rem;margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.workspace-bar{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #21313e;padding:.1rem 0 .78rem;margin-bottom:1.3rem}.workspace-context{color:#8ea0ad;font-size:.66rem;letter-spacing:.1em;text-transform:uppercase}.workspace-context b{color:#dce7ec;font-weight:670}.workspace-state{display:flex;align-items:center;gap:.45rem;color:#91a69f;font-size:.65rem}.live-dot{width:6px;height:6px;border-radius:50%;background:#72cfb0;box-shadow:0 0 10px #72cfb077}
.dash-hero{position:relative;overflow:hidden;border:1px solid #29454b;border-radius:17px;background:radial-gradient(ellipse at 100% 15%,#24554e55,transparent 42%),linear-gradient(115deg,#162630,#13212c 58%,#172a31);padding:1.55rem 1.65rem;margin:.35rem 0 1.1rem}.dash-hero:after{content:"";position:absolute;width:220px;height:220px;right:8%;top:-160px;border:1px solid #5f95815c;border-radius:50%;box-shadow:0 0 0 24px #5f95810a,0 0 0 50px #5f95810a}.dash-eyebrow{font-size:.62rem;color:#89d6bd;letter-spacing:.15em;text-transform:uppercase;font-weight:760}.dash-title{color:#f0f4f5;font-size:1.75rem;font-weight:680;letter-spacing:-.04em;margin:.45rem 0}.dash-copy{color:#9fb0bb;font-size:.81rem;line-height:1.6;max-width:640px}.dash-mini{color:#b7c9c9;font-size:.68rem;margin-top:1rem}.mini-dot{display:inline-block;width:5px;height:5px;border-radius:50%;background:#74d4b7;margin:0 .4rem .08rem .1rem}
.dashboard-grid{display:grid;grid-template-columns:1.45fr .8fr;gap:1rem;margin-top:1rem}.dash-panel{border:1px solid #293a48;border-radius:13px;background:linear-gradient(145deg,#131f2a,#111a24);padding:1rem 1.1rem}.dash-panel-title{color:#e4ebef;font-size:.8rem;font-weight:680;margin-bottom:.3rem}.dash-panel-copy{color:#80939f;font-size:.68rem;margin-bottom:.7rem}.dash-step{display:flex;gap:.68rem;padding:.55rem 0;border-bottom:1px solid #253541}.dash-step:last-child{border:0}.dash-step-mark{width:22px;height:22px;flex:0 0 22px;border-radius:7px;background:#1c302e;color:#9ae0c6;display:grid;place-items:center;font-size:.63rem}.dash-step b{font-size:.69rem;color:#dce7e9}.dash-step span{display:block;color:#8498a4;font-size:.63rem;line-height:1.4;margin-top:2px}
@media(max-width:800px){[data-testid="stSidebar"]{min-width:230px!important;max-width:230px!important}.dashboard-grid{grid-template-columns:1fr}.dash-hero{padding:1.2rem}}
</style>
""", unsafe_allow_html=True)


def _landing_screen() -> None:
    st.markdown('<style>[data-testid="stSidebar"]{display:none!important}[data-testid="stMainBlockContainer"]{max-width:1320px!important;padding-top:1rem!important}</style>', unsafe_allow_html=True)
    left, _, sign_in_col, join_col = st.columns([4.6, 2.1, 1, 1.15], vertical_alignment="center")
    left.markdown('<div class="brand" style="border:0;margin:0;padding:0"><div class="brand-icon">RP</div><div><div class="brand-name">Resume Parser Application</div><div class="brand-sub">Evidence-first resume review</div></div></div>', unsafe_allow_html=True)
    if sign_in_col.button("Sign in", key="landing_signin", width="stretch"):
        st.session_state.auth_view = "signin"
        st.rerun()
    if join_col.button("Create account", key="landing_register", type="primary", width="stretch"):
        st.session_state.auth_view = "register"
        st.rerun()
    st.markdown('''
    <main class="public-wrap">
      <section class="hero-grid">
        <div><div class="heading-kicker">A more accountable way to review resumes</div>
          <h1 class="hero-title">See the evidence.<br><span style="color:#79d5bd">Own the decision.</span></h1>
          <p class="hero-copy">Turn resume batches into structured profiles your team can verify, correct, and export. Every review stays grounded in the candidate’s own document, with a human in control at every step.</p>
          <div style="display:flex;gap:.65rem;flex-wrap:wrap;margin-top:1.5rem"><span class="tag">PDF + DOCX</span><span class="tag">Source-linked review</span><span class="tag">No candidate scores</span></div>
        </div>
        <div class="hero-visual"><div class="orbit"></div><div class="orbit o2"></div><div class="orbit o3"></div>
          <div class="scan-card"><div class="scan-top"><div class="scan-avatar">JD</div><div><div style="font-size:.77rem;color:#ecf2f4;font-weight:700">Candidate profile</div><div style="font-size:.62rem;color:#90a3ae">Extracted · ready to verify</div></div></div>
            <div class="scan-line"></div><div class="scan-line short"></div><div style="margin:.8rem 0 .35rem;color:#8ea2ad;font-size:.58rem;text-transform:uppercase;letter-spacing:.12em">Skills found</div><span class="scan-chip">Python</span><span class="scan-chip">Analytics</span><span class="scan-chip">SQL</span>
            <div style="margin-top:1rem;padding:.6rem;border-left:2px solid #62b89b;background:#172a2b;color:#a8c5c4;font-size:.62rem;line-height:1.5">“Built weekly reporting workflows using Python and SQL...”</div>
          </div><div class="proof">✓ Evidence attached to each review</div>
        </div>
      </section>
      <section class="trust-row"><div class="trust-card"><span class="heading-kicker">01 · Inspectable</span><b>See what the parser saw</b><p>Source excerpts sit beside extracted fields so reviewers can check the text, not take a black box on trust.</p></div><div class="trust-card"><span class="heading-kicker">02 · Human-led</span><b>Correct before you export</b><p>Confirm or edit candidate details, record a review status, and keep private HR notes with the saved batch.</p></div><div class="trust-card"><span class="heading-kicker">03 · Private by default</span><b>Keep work in your workspace</b><p>Local processing and account-level saved work. Export or remove your data when your team needs to.</p></div></section>
      <section class="public-section"><div class="heading-kicker">A simpler workflow</div><h2>From a folder of resumes to a review-ready shortlist.</h2><p class="heading-copy">The application organizes information for people to inspect; it does not decide who should be hired.</p>
        <div class="steps-grid"><div class="step-card"><div class="step-num">STEP 01</div><b>Upload a batch</b><p>Add multiple PDF or DOCX files. Scanned PDFs can use optional local OCR where Tesseract is installed.</p></div><div class="step-card"><div class="step-num">STEP 02</div><b>Verify with evidence</b><p>Inspect field-level source excerpts, correct extracted values, and add a human review status and notes.</p></div><div class="step-card"><div class="step-num">STEP 03</div><b>Share a clean report</b><p>Export the reviewed values to CSV or Excel, or save unfinished work and return later.</p></div></div>
      </section>
      <section class="public-section" id="about"><div class="about-band"><div><div class="heading-kicker">About Resume Parser Application</div><h2>Built for clarity, not automated judgment.</h2><p class="heading-copy">Resume Parser Application helps HR teams reduce repetitive data entry while keeping the original resume and human reviewer at the center of the process.</p></div><div class="about-card highlight"><b style="display:block;color:#dcebe6;margin-bottom:.55rem">What makes it different</b><p>Many commercial parsers focus on broad field coverage, normalized skills, OCR, and API-scale throughput. This application’s product focus is a transparent review trail: every extraction can be checked against document evidence, corrected by a person, and exported with that correction. It does not rank people or infer suitability.</p><p style="margin-top:.7rem">Designed for small HR teams and private single-installation workflows, with CSV/Excel reports, saved drafts, account data controls, and optional OCR.</p></div></div></section>
      <footer class="public-foot">Resume Parser Application · Evidence-backed extraction · Human decisions stay human</footer>
    </main>''', unsafe_allow_html=True)


def _login_screen() -> None:
    sign_in_mode = st.session_state.auth_view == "signin"
    register_mode = st.session_state.auth_view == "register"
    st.markdown('<style>[data-testid="stSidebar"]{display:none!important}</style>', unsafe_allow_html=True)
    header, back = st.columns([5, 1])
    header.markdown('<div class="brand" style="border:0;margin:0;padding:0"><div class="brand-icon">RP</div><div><div class="brand-name">Resume Parser Application</div><div class="brand-sub">Private candidate workspace</div></div></div>', unsafe_allow_html=True)
    if back.button("← Home"):
        st.session_state.auth_view = "home"
        st.rerun()
    st.markdown('<div style="max-width:740px;margin:2.4rem auto 0"><div class="heading-kicker">Secure workspace access</div><h1 class="heading-title">Your resume work,<br>ready when you are.</h1><p class="heading-copy">Sign in to continue a saved review, or create an account to start a private workspace.</p></div>', unsafe_allow_html=True)
    nav_a, nav_b, nav_c, _ = st.columns([1, 1.4, 1.5, 3])
    for column, label, view in ((nav_a, "Sign in", "signin"), (nav_b, "Create account", "register"), (nav_c, "Forgot password", "recovery")):
        if column.button(label, key=f"auth_nav_{view}", type="primary" if st.session_state.auth_view == view else "secondary"):
            st.session_state.auth_view = view
            st.rerun()
    verify_token = st.query_params.get("verify")
    reset_token = st.query_params.get("reset")
    if verify_token:
        owner = storage.consume_auth_token(verify_token, "verify")
        if owner:
            storage.set_email_verified(owner)
            st.query_params.clear()
            st.success("Email verified. You can now sign in.")
        else:
            st.error("That verification link is invalid, expired, or already used.")
    if reset_token:
        with st.form("password_reset_form"):
            password = st.text_input("New password", type="password")
            confirm = st.text_input("Confirm new password", type="password")
            submit = st.form_submit_button("Update password", type="primary")
        if submit:
            owner = storage.consume_auth_token(reset_token, "reset")
            if owner and password == confirm:
                storage.reset_password(owner, password)
                st.query_params.clear()
                st.success("Password updated. Return to sign in.")
            elif password != confirm:
                st.error("The passwords do not match.")
            else:
                st.error("That reset link is invalid, expired, or already used.")
        return
    if sign_in_mode:
        with st.form("login_form"):
            login = st.text_input("Email or member ID", placeholder="name@example.com or RPA-1234ABCD")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
        if submitted:
            user = authenticate(login, password)
            if user:
                st.session_state.account = user
                st.session_state.page_select = "Dashboard"
                st.session_state.auth_error = ""
                st.rerun()
            st.error("Email/member ID or password was not recognized.")
        st.caption("Use your email address or your member ID with the password you created.")
    if register_mode:
        with st.form("register_form"):
            full_name = st.text_input("Full name")
            email = st.text_input("Email address")
            new_password = st.text_input("Create password", type="password", help="At least 10 characters.")
            confirm_password = st.text_input("Confirm password", type="password")
            create = st.form_submit_button("Create my account", type="primary", width="stretch")
        if create:
            if new_password != confirm_password:
                st.error("The passwords do not match.")
            else:
                try:
                    require_verify = os.getenv("REQUIRE_EMAIL_VERIFICATION", "0") == "1"
                    if require_verify and not email_configured():
                        st.error("Email verification is required, but SMTP and APP_BASE_URL are not configured. Ask the administrator to complete setup.")
                    else:
                        user = create_account(full_name, email, new_password, email_verified=not require_verify)
                        if require_verify:
                            token = storage.create_auth_token(user["member_id"], "verify")
                            try:
                                send_account_link(user["email"], token, "verify")
                            except Exception:
                                st.error("Your account was created but verification email could not be sent. Contact the installation administrator to complete verification.")
                            else:
                                st.success("Account created. Check your email for the verification link.")
                        else:
                            st.session_state.account = user
                            st.session_state.page_select = "Dashboard"
                            st.session_state.welcome_member_id = user["member_id"]
                            st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        st.caption("Email verification is enabled by the administrator when mail delivery is configured.")
    if not sign_in_mode and not register_mode:
        with st.form("recovery_form"):
            address = st.text_input("Account email")
            recover_submit = st.form_submit_button("Send password reset link")
        if recover_submit:
            if not email_configured():
                st.error("Password recovery email is not configured for this installation.")
            else:
                info = storage.find_account_by_email(address)
                if info:
                    token = storage.create_auth_token(info["member_id"], "reset")
                    try:
                        send_account_link(info["email"], token, "reset")
                    except Exception:
                        st.error("The email could not be sent. Contact the installation administrator.")
                    else:
                        st.success("If the account exists, a reset link has been sent.")
                else:
                    st.success("If the account exists, a reset link has been sent.")


def _workspace_header(account: dict, page: str) -> None:
    left, right = st.columns([4.5, 1.25], vertical_alignment="center")
    left.markdown(f'''<div class="workspace-bar"><div class="workspace-context">Resume Parser Application &nbsp;/&nbsp; <b>{escape(page)}</b></div><div class="workspace-state"><span class="live-dot"></span>Private workspace</div></div>''', unsafe_allow_html=True)
    if page != "New batch" and right.button("＋ New batch", key="top_new_batch", type="primary", width="stretch"):
        st.session_state.active_work_id = None
        st.session_state.work_title = ""
        st.session_state.work_status = None
        st.session_state.records = []
        st.session_state.errors = []
        st.session_state.filtered_records = []
        st.session_state.page_target = "New batch"
        st.rerun()


def _profile_card(record: dict) -> str:
    record = apply_verified_values(record)
    initials = "".join(part[0] for part in record["name"].split()[:2] if part and part != "Not") or "?"
    skills = [part.strip() for part in record["skills"].replace(";", ",").split(",") if part.strip() and part.strip() != "Not found"]
    tags = " ".join(f'<span class="tag">{escape(skill)}</span>' for skill in skills[:7]) or '<span class="field-text">Not found</span>'
    flags = record.get("review_flags", {"missing_fields": [], "possible_duplicate_contact": False})
    missing = f'<span class="review-tag">Verify {len(flags["missing_fields"])} field(s)</span>' if flags["missing_fields"] else ""
    duplicate = '<span class="duplicate-tag">Repeated contact</span>' if flags["possible_duplicate_contact"] else ""
    return f'''<article class="candidate"><div class="candidate-head"><div class="initials">{escape(initials.upper())}</div>
      <div><div class="candidate-name">{escape(record['name'])}{missing}{duplicate}</div><div class="candidate-file">{escape(record['file_name'])}</div></div>
      <div class="contact">{escape(record['email'])}<br>{escape(record['phone'])}</div></div>
      <div class="candidate-fields"><div><div class="field-label">Education</div><div class="field-text">{escape(record['education'])}</div></div>
      <div><div class="field-label">Skills</div><div>{tags}</div></div>
      <div><div class="field-label">Work experience</div><div class="field-text">{escape(record['work_experience'])}</div></div></div>
    </article>'''


def _open_workspace(account: dict, work_id: str) -> None:
    work = get_workspace(account["member_id"], work_id)
    if work is None:
        st.session_state.workspace_error = "That saved item is no longer available in this account."
        return
    st.session_state.active_work_id = work["work_id"]
    st.session_state.work_title = work["title"]
    st.session_state.work_status = work["status"]
    st.session_state.records = work["records"]
    st.session_state.filtered_records = []
    st.session_state.page_target = "New batch"


if st.session_state.account is None:
    if st.query_params.get("verify") or st.query_params.get("reset"):
        st.session_state.auth_view = "signin"
        _login_screen()
    elif st.session_state.auth_view == "home":
        _landing_screen()
    else:
        _login_screen()
    st.stop()

account = st.session_state.account
init_db()
member_id = account["member_id"]
storage.purge_expired_completed(member_id)
if st.session_state.page_target:
    st.session_state.page_select = st.session_state.pop("page_target")

with st.sidebar:
    brand_col, menu_col = st.columns([4.8, 1], vertical_alignment="center")
    brand_col.markdown('<div class="side-brand"><div class="brand-icon">RP</div><div><div class="side-title">Resume Parser<br>Application</div><div class="side-subtitle">HR review workspace</div></div></div>', unsafe_allow_html=True)
    with menu_col.popover("•••", help="Workspace options"):
        st.caption(f"Signed in as {account['full_name']}")
        if st.button("Account settings", key="menu_account", width="stretch"):
            st.session_state.page_select = "Account"
            st.rerun()
        if st.button("Sign out", key="menu_signout", width="stretch"):
            for key in ("account", "records", "errors", "active_work_id", "work_title", "work_status", "filtered_records"):
                st.session_state.pop(key, None)
            st.session_state.auth_view = "signin"
            st.rerun()
    st.markdown('<div class="side-section">Your workspace</div>', unsafe_allow_html=True)
    page = st.radio("Workspace", ["Dashboard", "New batch", "Work history", "Candidates", "Compare", "Role criteria", "Reports", "Account"], key="page_select", label_visibility="collapsed")
    st.markdown('<div class="side-section">Your profile</div>', unsafe_allow_html=True)
    initials = "".join(part[:1] for part in account["full_name"].split()[:2]).upper() or "RP"
    st.markdown(f'<div class="side-user"><div class="side-avatar">{escape(initials)}</div><div style="min-width:0"><div class="side-user-name">{escape(account["full_name"])}</div><div class="side-user-meta">{escape(account["email"])}</div></div></div><div class="side-subtitle" style="padding:.45rem .2rem">MEMBER {escape(member_id)}</div>', unsafe_allow_html=True)

_workspace_header(account, page)
if st.session_state.get("workspace_error"):
    st.error(st.session_state.pop("workspace_error"))
if st.session_state.get("welcome_member_id"):
    st.success(f"Account created. Your member ID is {st.session_state.pop('welcome_member_id')} — you can use it or your email to sign in next time.")

works = list_workspaces(member_id)
records = annotate_records(st.session_state.records)
errors = st.session_state.errors

if page == "Dashboard":
    st.markdown(f'<section class="dash-hero"><div class="dash-eyebrow">Your hiring workspace</div><div class="dash-title">Welcome back, {escape(account["full_name"].split()[0])}.</div><div class="dash-copy">Your resume reviews, saved work, and human verification notes are organized here. Start a new batch or pick up exactly where you left off.</div><div class="dash-mini"><span class="mini-dot"></span>Source-linked review &nbsp;&nbsp; <span class="mini-dot"></span>Private saved work &nbsp;&nbsp; <span class="mini-dot"></span>No automated ranking</div></section>', unsafe_allow_html=True)
    drafts = [work for work in works if work["status"] == "in_progress"]
    completed = [work for work in works if work["status"] == "completed"]
    metrics = st.columns(4)
    metrics[0].metric("In progress", len(drafts))
    metrics[1].metric("Completed", len(completed))
    metrics[2].metric("Saved profiles", sum(len(work["records"]) for work in works))
    reviewed_count = sum(sum(1 for row in work["records"] if row.get("verified_by_human")) for work in works)
    metrics[3].metric("Human-verified", reviewed_count)
    recent = works[:5]
    dash_left, dash_right = st.columns([1.5, .9], gap="large")
    with dash_left:
        st.markdown('<div class="dash-panel"><div class="dash-panel-title">Pick up where you left off</div><div class="dash-panel-copy">Your most recent saved batches, ready when you are.</div></div>', unsafe_allow_html=True)
        if drafts:
            for work in drafts[:5]:
                col_a, col_b = st.columns([4, 1])
                col_a.markdown(f'<div class="work-card"><b>{escape(work["title"])}</b><br><span class="section-note">{len(work["records"])} profiles &nbsp;·&nbsp; Updated {escape(work["updated_at"][:16].replace("T", " "))}</span></div>', unsafe_allow_html=True)
                if col_b.button("Resume", key=f"dash_continue_{work['work_id']}"):
                    _open_workspace(account, work["work_id"])
                    st.rerun()
        elif recent:
            st.info("No unfinished batches. Open Work history to review a completed batch, or create a new one.")
        else:
            st.markdown('<div class="empty"><div class="empty-title">YOUR WORKSPACE IS READY</div><div class="empty-copy">Create your first batch to turn a folder of resumes into review-ready profiles with source evidence.</div></div>', unsafe_allow_html=True)
    with dash_right:
        st.markdown('<div class="dash-panel"><div class="dash-panel-title">A clear, human-led process</div><div class="dash-panel-copy">Every profile stays reviewable.</div><div class="dash-step"><div class="dash-step-mark">1</div><div><b>Parse the batch</b><span>PDF and DOCX extraction, with optional local OCR.</span></div></div><div class="dash-step"><div class="dash-step-mark">2</div><div><b>Check the evidence</b><span>Review source excerpts and correct the extracted fields.</span></div></div><div class="dash-step"><div class="dash-step-mark">3</div><div><b>Export with context</b><span>Keep original values beside human-confirmed corrections.</span></div></div></div>', unsafe_allow_html=True)

elif page == "New batch":
    st.markdown('<div class="heading-kicker">Workspace / Intake</div><h1 class="heading-title">New resume batch</h1><p class="heading-copy">Upload PDF or DOCX resumes. Each successful parse is saved to your account as in-progress work so you can return later.</p>', unsafe_allow_html=True)
    if st.session_state.active_work_id and st.session_state.work_status == "completed":
        st.success(f"Viewing completed work: {st.session_state.work_title}")
        if st.button("Reopen this work as in progress"):
            save_workspace(member_id, st.session_state.work_title, "in_progress", st.session_state.records, st.session_state.active_work_id)
            st.session_state.work_status = "in_progress"
            st.rerun()
    elif st.session_state.active_work_id:
        st.info(f"Continuing saved work: {st.session_state.work_title}")
        if st.button("Start a separate new batch"):
            st.session_state.active_work_id = None
            st.session_state.work_title = ""
            st.session_state.work_status = None
            st.session_state.records = []
            st.session_state.errors = []
            st.session_state.filtered_records = []
            st.rerun()
    st.markdown('<div class="section-title">Batch details</div>', unsafe_allow_html=True)
    st.session_state.work_title = st.text_input("Work title", value=st.session_state.work_title or "", placeholder="e.g. Data Analyst applications · December")
    uploaded = st.file_uploader("Select multiple PDF or DOCX resumes", type=["pdf", "docx"], accept_multiple_files=True, key="new_batch_upload")
    st.caption("Up to 10 MB per file. Original files are processed in memory and are not stored; parsed fields and evidence are saved locally.")
    if uploaded:
        can_parse = st.session_state.work_status != "completed"
        if can_parse and st.button(f"Parse {len(uploaded)} resume{'s' if len(uploaded) != 1 else ''}", type="primary"):
            parsed, errors = [], []
            progress = st.progress(0.0, text="Preparing documents…")
            for index, file in enumerate(uploaded, 1):
                try:
                    parsed.append(parse_resume(file.name, file.getvalue()))
                except ResumeParseError as exc:
                    errors.append({"file": file.name, "message": str(exc)})
                except Exception:
                    errors.append({"file": file.name, "message": "An unexpected error occurred while processing this file."})
                progress.progress(index / len(uploaded), text=f"Parsing {index} of {len(uploaded)}")
            st.session_state.records.extend(parsed)
            st.session_state.errors = errors
            if parsed:
                title = st.session_state.work_title.strip() or f"Resume review · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                st.session_state.work_title = title
                st.session_state.active_work_id = save_workspace(member_id, title, "in_progress", st.session_state.records, st.session_state.active_work_id)
                st.session_state.work_status = "in_progress"
                storage.log_event(member_id, st.session_state.active_work_id, "work_saved")
            st.rerun()
    for error in st.session_state.errors:
        st.error(f"{error['file']}: {error['message']}")
    if st.session_state.active_work_id and st.session_state.work_status == "in_progress" and st.session_state.records:
        st.markdown(f'<div class="section-note">{len(st.session_state.records)} saved candidate profile(s)</div>', unsafe_allow_html=True)
        save_col, complete_col = st.columns(2)
        if save_col.button("Save progress", width="stretch"):
            save_workspace(member_id, st.session_state.work_title, "in_progress", st.session_state.records, st.session_state.active_work_id)
            st.success("Progress saved to your account.")
        if complete_col.button("Mark work completed", type="primary", width="stretch"):
            save_workspace(member_id, st.session_state.work_title, "completed", st.session_state.records, st.session_state.active_work_id)
            storage.log_event(member_id, st.session_state.active_work_id, "work_completed")
            st.session_state.work_status = "completed"
            st.rerun()

elif page == "Work history":
    st.markdown('<div class="heading-kicker">Workspace / Saved work</div><h1 class="heading-title">Work history</h1><p class="heading-copy">Return to a saved draft or view completed reviews. Each work item is private to your account.</p>', unsafe_allow_html=True)
    choice = st.selectbox("Show work", ["All work", "In progress", "Completed"])
    status = {"In progress": "in_progress", "Completed": "completed"}.get(choice)
    visible = [work for work in works if status is None or work["status"] == status]
    if not visible:
        st.markdown('<div class="empty"><div class="empty-title">NO SAVED WORK HERE</div><div class="empty-copy">Parsed batches are saved automatically as drafts. Completed work stays in your history.</div></div>', unsafe_allow_html=True)
    for work in visible:
        status_label = {"in_progress": "In progress", "completed": "Completed", "archived": "Archived"}[work["status"]]
        col_a, col_b, col_c = st.columns([3, 1, 1])
        col_a.markdown(f'<div class="work-card"><b>{escape(work["title"])}</b><br><span class="section-note">{len(work["records"])} profile(s) · {status_label} · Updated {escape(work["updated_at"][:16].replace("T", " "))}</span></div>', unsafe_allow_html=True)
        if col_b.button("Continue" if work["status"] == "in_progress" else "View", key=f"open_{work['work_id']}"):
            _open_workspace(account, work["work_id"])
            st.rerun()
        if work["status"] == "completed" and col_c.button("Reopen", key=f"reopen_{work['work_id']}"):
            save_workspace(member_id, work["title"], "in_progress", work["records"], work["work_id"])
            storage.log_event(member_id, work["work_id"], "work_reopened")
            _open_workspace(account, work["work_id"])
            st.rerun()
        if work["status"] != "archived" and col_c.button("Archive", key=f"archive_{work['work_id']}"):
            save_workspace(member_id, work["title"], "archived", work["records"], work["work_id"])
            storage.log_event(member_id, work["work_id"], "work_archived")
            st.rerun()
        elif work["status"] == "archived":
            if col_c.button("Delete permanently", key=f"delete_{work['work_id']}"):
                st.session_state.confirm_delete_work = work["work_id"]
        if st.session_state.get("confirm_delete_work") == work["work_id"]:
            st.warning(f"Permanently delete '{work['title']}' and its parsed candidate data?")
            yes, no = st.columns(2)
            if yes.button("Confirm permanent deletion", key=f"confirm_delete_{work['work_id']}"):
                storage.delete_workspace(member_id, work["work_id"])
                st.session_state.pop("confirm_delete_work", None)
                st.rerun()
            if no.button("Cancel", key=f"cancel_delete_{work['work_id']}"):
                st.session_state.pop("confirm_delete_work", None)
                st.rerun()

elif page == "Candidates":
    st.markdown('<div class="heading-kicker">Workspace / Candidate review</div><h1 class="heading-title">Candidate profiles</h1><p class="heading-copy">Search parsed profiles, inspect extraction coverage, and verify each value against its original source text.</p>', unsafe_allow_html=True)
    if not records:
        st.info("Open saved work or parse a new batch to review candidate profiles.")
    else:
        left, right = st.columns([1.5, 1])
        query = left.text_input("Search profiles", placeholder="Name, email, skill, or file")
        filter_mode = right.selectbox("Filter", ["All profiles", "Fields to verify", "Repeated contacts"])
        filtered = [row for row in records if query.casefold() in " ".join(str(apply_verified_values(row).get(key, "")) for key in ("name", "email", "phone", "skills", "work_experience", "file_name")).casefold()] if query else records
        if filter_mode == "Fields to verify":
            filtered = [row for row in filtered if row["review_flags"]["missing_fields"]]
        elif filter_mode == "Repeated contacts":
            filtered = [row for row in filtered if row["review_flags"]["possible_duplicate_contact"]]
        st.session_state.filtered_records = filtered
        st.caption(f"Showing {len(filtered)} of {len(records)} profiles. Flags identify extraction items to review; they do not assess candidate suitability.")
        for row in filtered:
            st.markdown(_profile_card(row), unsafe_allow_html=True)
        if not filtered:
            st.info("No candidates match these filters.")
        else:
            st.markdown('<div class="section-title">Proof-linked human review</div><div class="section-note">Correct a field against its source excerpt. The original extraction stays available, and exports include the correction and original value. No ranking is generated.</div>', unsafe_allow_html=True)
            selected_index = st.selectbox("Candidate to review", range(len(filtered)), format_func=lambda index: f"{filtered[index]['name']} · {filtered[index]['file_name']}")
            review_row = filtered[selected_index]
            current = apply_verified_values(review_row)
            with st.expander(f"Source evidence · {review_row['file_name']}", expanded=True):
                for field, snippets in review_row.get("evidence", {}).items():
                    for snippet in snippets:
                        st.markdown(f'<div class="evidence-line"><b>{escape(field.replace("_", " ").title())}</b> &nbsp; {escape(snippet)}</div>', unsafe_allow_html=True)
                if review_row["review_flags"]["missing_fields"]:
                    st.warning("Check these fields in the source resume: " + ", ".join(review_row["review_flags"]["missing_fields"]))
            if st.session_state.work_status == "completed":
                st.caption("Reopen this completed work before changing its review notes.")
            else:
                choices = ["New", "In review", "Shortlisted", "Not proceeding"]
                current_status = review_row.get("review_status", "New")
                st.caption("Submitting this form confirms the visible field values. Edit only what you need to correct; the original extraction is retained separately.")
                with st.form("candidate_review_form"):
                    decision = st.selectbox("Human review status", choices, index=choices.index(current_status) if current_status in choices else 0)
                    name_value = st.text_input("Candidate name", value=str(current.get("name", "")))
                    email_value = st.text_input("Email", value=str(current.get("email", "")))
                    phone_value = st.text_input("Phone", value=str(current.get("phone", "")))
                    education_value = st.text_area("Education", value=str(current.get("education", "")), height=85)
                    skills_value = st.text_area("Skills", value=str(current.get("skills", "")), height=85)
                    experience_value = st.text_area("Work experience", value=str(current.get("work_experience", "")), height=110)
                    notes = st.text_area("Private HR notes", value=review_row.get("review_notes", ""), max_chars=2000)
                    save_review = st.form_submit_button("Save verified profile and notes")
                if save_review:
                    original = next((item for item in st.session_state.records if item.get("file_name") == review_row.get("file_name") and item.get("name") == review_row.get("name")), None)
                    if original is not None:
                        original["review_status"] = decision
                        original["review_notes"] = notes
                        save_verified_values(original, {"name": name_value, "email": email_value, "phone": phone_value, "education": education_value, "skills": skills_value, "work_experience": experience_value})
                        if st.session_state.active_work_id:
                            save_workspace(member_id, st.session_state.work_title, "in_progress", st.session_state.records, st.session_state.active_work_id)
                            storage.log_event(member_id, st.session_state.active_work_id, "candidate_review_updated")
                        st.success("Verified values saved. The original extraction and source evidence remain available.")
                        st.rerun()
elif page == "Compare":
    st.markdown('<div class="heading-kicker">Workspace / Comparison</div><h1 class="heading-title">Compare profiles</h1><p class="heading-copy">Review two or three profiles side by side. This view displays extracted information and source evidence without assigning candidate scores.</p>', unsafe_allow_html=True)
    if records:
        options = {f"{index + 1}. {row['name']} — {row['file_name']}": row for index, row in enumerate(records)}
        selected = st.multiselect("Choose up to three profiles", list(options), max_selections=3)
        if len(selected) >= 2:
            cols = st.columns(len(selected))
            for col, key in zip(cols, selected):
                row = options[key]
                with col:
                    st.markdown(_profile_card(row), unsafe_allow_html=True)
                    with st.expander("Evidence excerpts"):
                        for field, snippets in row.get("evidence", {}).items():
                            if snippets:
                                st.markdown(f"**{field.replace('_', ' ').title()}**")
                                for snippet in snippets:
                                    st.caption(snippet)
        else:
            st.info("Select at least two profiles to compare.")
    else:
        st.info("Open saved work or parse a batch before comparing profiles.")

elif page == "Role criteria":
    st.markdown('<div class="heading-kicker">Workspace / Evidence check</div><h1 class="heading-title">Role criteria</h1><p class="heading-copy">Check whether specific job-related terms appear in skills, education, or experience text. Results are exact text presence only—there is no score or ranking.</p>', unsafe_allow_html=True)
    if records:
        role_title = st.text_input("Role name (optional)", placeholder="e.g. Data Analyst")
        terms_text = st.text_input("Criteria keywords", placeholder="Comma-separated, e.g. Python, SQL, stakeholder communication")
        terms = [term.strip() for term in terms_text.split(",") if term.strip()]
        if terms:
            for row in records:
                heading = f"{role_title} · {row['name']}" if role_title else row["name"]
                with st.expander(f"{heading} · {row['file_name']}", expanded=True):
                    for result in match_requirements(row, terms):
                        status_html = '<span class="tag">TEXT PRESENT</span>' if result["present"] else '<span class="review-tag">NO TEXT FOUND</span>'
                        st.markdown(f'<div class="evidence-line">{escape(result["requirement"])} &nbsp; {status_html}</div>', unsafe_allow_html=True)
                        for snippet in result["evidence"]:
                            st.caption(snippet)
    else:
        st.info("Open saved work or parse a batch before checking role criteria.")

elif page == "Reports":
    st.markdown('<div class="heading-kicker">Workspace / Exports</div><h1 class="heading-title">Reports</h1><p class="heading-copy">Download the current work item or the filtered candidate view. Exports include source evidence and review flags.</p>', unsafe_allow_html=True)
    if records:
        export_mode = st.radio("Report scope", ["Entire work item", "Current candidate filter"], horizontal=True)
        export_records = st.session_state.filtered_records if export_mode == "Current candidate filter" else records
        st.caption(f"{len(export_records)} profile(s) selected for export.")
        if export_records:
            json_records = []
            for row in export_records:
                verified = row.get("verified_values", {}) or {}
                json_records.append({**apply_verified_values(row), "original_extracted_values": {field: row.get(field, "") for field in verified}, "human_verified_fields": list(verified)})
            c1, c2, c3 = st.columns(3)
            c1.download_button("Download CSV", make_csv(export_records), "resume_report.csv", "text/csv", width="stretch")
            c2.download_button("Download Excel", make_xlsx(export_records), "resume_report.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
            c3.download_button("Download JSON", json.dumps(json_records, ensure_ascii=False, indent=2).encode("utf-8"), "resume_report.json", "application/json", width="stretch")
        else:
            st.info("The current candidate filter has no profiles. Choose the full work item or update the filter first.")
    else:
        st.info("Open saved work or parse a batch before exporting a report.")

elif page == "Account":
    st.markdown('<div class="heading-kicker">Workspace / Identity</div><h1 class="heading-title">Account</h1><p class="heading-copy">Your account is local to this application installation. Sign in with your email or member ID and password.</p>', unsafe_allow_html=True)
    st.markdown(f'<div class="work-card"><b>{escape(account["full_name"])}</b><br><span class="section-note">{escape(account["email"])}<br>Member ID: {escape(member_id)}<br>Created: {escape(account["created_at"][:10])}</span></div>', unsafe_allow_html=True)
    info = storage.account_info(member_id)
    st.caption(f"Email verification: {'Verified' if info['email_verified'] else 'Pending'} · Mail delivery: {'Configured' if email_configured() else 'Not configured'}")
    st.markdown('<div class="section-title">Data retention</div>', unsafe_allow_html=True)
    retention_options = {"Keep until manually deleted": 0, "30 days after completion": 30, "90 days after completion": 90, "180 days after completion": 180, "365 days after completion": 365}
    current_label = next(label for label, days in retention_options.items() if days == info["retention_days"])
    with st.form("retention_form"):
        retention = st.selectbox("Completed work retention", list(retention_options), index=list(retention_options).index(current_label))
        if st.form_submit_button("Save retention setting"):
            storage.set_retention(member_id, retention_options[retention])
            st.success("Retention setting saved. Only completed work is eligible for automatic deletion.")
            st.rerun()
    st.markdown('<div class="section-title">Export and encrypted backup</div>', unsafe_allow_html=True)
    export_data = storage.export_account_data(member_id)
    st.download_button("Download account data (JSON)", json.dumps(export_data, ensure_ascii=False, indent=2).encode("utf-8"), "resume_parser_account_export.json", "application/json")
    with st.form("encrypted_backup_form"):
        backup_password = st.text_input("Backup passphrase (12+ characters)", type="password")
        backup_ready = st.form_submit_button("Create encrypted backup")
    if backup_ready:
        try:
            blob = encrypt_backup(export_data, backup_password)
            st.download_button("Download encrypted backup", blob, "resume_parser_backup.rpae", "application/octet-stream", key="download_encrypted_backup")
        except (ValueError, ImportError) as exc:
            st.error(str(exc) if isinstance(exc, ValueError) else "Install the project requirements before using encrypted backups.")
    with st.expander("Restore an encrypted backup"):
        backup_file = st.file_uploader("Encrypted backup file", type=["rpae"], key="restore_backup_upload")
        restore_password = st.text_input("Backup passphrase", type="password", key="restore_backup_password")
        if st.button("Restore saved work", disabled=not backup_file):
            try:
                payload = decrypt_backup(backup_file.getvalue(), restore_password)
                restored = storage.import_account_workspaces(member_id, payload)
                st.success(f"Restored {restored} work item(s) into this account.")
            except (ValueError, ImportError) as exc:
                st.error(str(exc) if isinstance(exc, ValueError) else "Install the project requirements before restoring encrypted backups.")
    with st.expander("Recent account activity"):
        for event in storage.list_events(member_id):
            st.caption(f"{event['created_at'][:16].replace('T',' ')} · {event['event_type'].replace('_',' ').title()}")
    with st.expander("Delete account and all saved data"):
        st.warning("This permanently removes your account, saved resumes, parsed profiles, notes, and audit history from this installation.")
        with st.form("delete_account_form"):
            delete_password = st.text_input("Confirm your password", type="password")
            confirm_delete = st.checkbox("I understand this permanently deletes my account data")
            submitted_delete = st.form_submit_button("Delete my account")
        if submitted_delete:
            if not confirm_delete:
                st.error("Confirm the deletion checkbox first.")
            elif storage.delete_account(member_id, delete_password):
                for key in ("account", "records", "errors", "active_work_id", "work_title", "work_status", "filtered_records"):
                    st.session_state.pop(key, None)
                st.session_state.auth_view = "signin"
                st.success("Account data deleted from this installation.")
                st.rerun()
            else:
                st.error("The password was not recognized.")
    st.info("Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, and APP_BASE_URL in the server environment to enable email verification and password recovery. Reset links expire after one hour and can be used once. Never use the built-in SQLite setup as a multi-server public service; see deployment notes in the README.")
    if st.button("Sign out"):
        for key in ("account", "records", "errors", "active_work_id", "work_title", "work_status", "filtered_records"):
            st.session_state.pop(key, None)
        st.session_state.auth_view = "signin"
        st.rerun()

st.markdown('<div class="footnote">Resume Parser Application stores account credentials as salted password hashes. Parsed work is kept in a local SQLite database and isolated by member ID. Review source resumes before employment decisions; extracted fields and keyword checks are not candidate assessments.</div>', unsafe_allow_html=True)
