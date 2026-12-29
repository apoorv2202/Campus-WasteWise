from __future__ import annotations

import html
import sqlite3
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import folium
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from services import authentication as auth
from services import announcements
from services.reporting import excel_report
from services.analytics import load_telemetry, daily_complaints, count_tick_step
from dashboard.components import show_table, show_chart, render_announcements, render_reports
from services import complaint_service as complaints
from services.database import DB_PATH, UPLOAD_DIR, connect, init_db, log_audit, record_complaint_update

PROTOTYPE_MODE=auth.prototype_mode_enabled()

st.set_page_config(page_title='Campus WasteWise', page_icon='♻️', layout='wide', initial_sidebar_state='auto')
init_db()

st.markdown("""<style>
:root{--bg:#08120f;--surface:#101d18;--line:#244236;--mint:#64e6a6;--text:#edf8f1;--muted:#a5b9ad}
.stApp{background:radial-gradient(ellipse at 15% 0%,#15392a 0,transparent 35%),radial-gradient(ellipse at 90% 15%,#10352d 0,transparent 28%),var(--bg);color:var(--text)}
.block-container{padding-top:1.6rem;padding-bottom:3rem;max-width:1450px}h1,h2,h3{letter-spacing:-.035em!important;color:#f1fff6!important}
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#0d1b15,#09110e);border-right:1px solid var(--line)}
header[data-testid="stHeader"]{background:transparent}#MainMenu,footer{visibility:hidden}[data-testid="stDeployButton"],[data-testid="stAppDeployButton"],button[title="Deploy"]{display:none!important}
[data-testid="stMetric"]{background:linear-gradient(145deg,#14271f,#0e1915);border:1px solid #294b3a;padding:18px 20px;border-radius:18px;box-shadow:0 12px 28px #0003;min-height:110px}
[data-testid="stMetric"]{background:linear-gradient(145deg,rgba(255,255,255,.075),rgba(255,255,255,.025));backdrop-filter:blur(16px);border-color:rgba(110,231,183,.19);box-shadow:0 16px 36px #0003,inset 0 1px #ffffff0b}
[data-testid="stMetricLabel"]{color:#a6c5b2}[data-testid="stMetricValue"]{color:#eafff1;font-weight:700}
div[data-testid="stAlert"]{border-radius:14px;border:1px solid #ffffff20;box-shadow:0 8px 24px #0002}
div.stButton>button,div.stFormSubmitButton>button{border-radius:11px;border:1px solid #387453;background:linear-gradient(135deg,#41d58f,#19a766);color:#06150d;font-weight:700;min-height:2.7rem;transition:transform .16s,filter .16s}
div.stButton>button:hover,div.stFormSubmitButton>button:hover{transform:translateY(-1px);filter:brightness(1.08);border-color:#7af0b2}
/* Semantic attributes cover both widgets and menus rendered in portals. */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"],
[data-baseweb="select"], [data-baseweb="select"] > div,
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"] {
    background:#102019!important;color:var(--text)!important;border-radius:12px!important;
}
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {
    border:1px solid #315440!important;transition:border-color .18s,box-shadow .18s;
}
[data-baseweb="input"] input, [data-baseweb="textarea"] textarea,
[data-baseweb="select"] input, [role="combobox"] {
    background:transparent!important;color:var(--text)!important;min-height:2.65rem;
}
[data-baseweb="select"] > div > div {background:transparent!important;color:var(--text)!important}
[data-baseweb="select"] svg {color:#b9d4c5!important}
[data-baseweb="input"]:focus-within, [data-baseweb="select"]:focus-within,
[data-baseweb="textarea"]:focus-within {outline:2px solid var(--mint);outline-offset:3px}
input::placeholder,textarea::placeholder {color:#9bb2a5!important;opacity:1}
[data-baseweb="popover"], [data-baseweb="popover"] > div,
[data-baseweb="menu"], [role="listbox"], [role="option"] {
    background:#102019!important;color:var(--text)!important;
}
[role="listbox"] {border:1px solid #315440;border-radius:12px;padding:.35rem!important}
[role="option"] {border-radius:7px}
[role="option"]:hover,[role="option"]:focus,[role="option"]:focus-within,
[role="option"][data-highlighted="true"] {background:#214c37!important}
[role="option"][aria-selected="true"] {background:#17633f!important;color:#fff!important;font-weight:700}
button:focus-visible, a:focus-visible, [role="tab"]:focus-visible {
    outline:2px solid var(--mint)!important;outline-offset:3px!important;
}
div[data-testid="stFileUploader"] section{background:rgba(255,255,255,.035)!important;border:1px dashed rgba(52,211,153,.35)!important;border-radius:12px!important}
div[data-testid="stFileUploader"] section:hover{border-color:#10b981!important;background:rgba(16,185,129,.08)!important}
div[data-baseweb="tab-list"]{gap:.5rem;border-bottom:1px solid var(--line)}button[data-baseweb="tab"]{border-radius:10px 10px 0 0;padding:.65rem 1rem}
[data-testid="stExpander"]{background:#0f1b16;border:1px solid #234133;border-radius:14px;overflow:hidden}
div[data-testid="stForm"]{background:linear-gradient(145deg,#102019,#0c1712);border:1px solid #284737;border-radius:18px;padding:1.2rem 1.3rem}
div[data-testid="stRadio"] div[role="radiogroup"]{gap:.35rem}
div[data-testid="stRadio"] label{border:1px solid transparent;border-radius:10px;padding:.45rem .65rem;transition:background .15s,border .15s}
div[data-testid="stRadio"] label:hover{background:#173125;border-color:#2d6245}
div[data-testid="stTabs"] button[role="tab"]{font-weight:650}
div[data-testid="stPlotlyChart"]{background:#0d1914;border:1px solid #244236;border-radius:16px;padding:.4rem;overflow:hidden}
div[data-testid="stDataFrame"]{border:1px solid #244236;border-radius:14px;overflow:hidden}
.ww-hero{position:relative;overflow:hidden;border:1px solid #2a6346;border-radius:26px;padding:2rem 2.2rem;background:linear-gradient(115deg,#132b20,#10221d 65%,#153a2a);box-shadow:0 22px 65px #0005;margin:.4rem 0 1.4rem}
.ww-kicker{display:inline-block;text-transform:uppercase;letter-spacing:.17em;font-size:.72rem;font-weight:800;color:#83f2b4;background:#17422d;padding:.42rem .72rem;border-radius:999px}
.ww-hero h1{font-size:clamp(2rem,4vw,3.4rem);line-height:1.04;margin:.8rem 0 .5rem;color:#f5fff8!important;overflow-wrap:anywhere}.ww-hero p{font-size:1.04rem;color:#bdd5c6;max-width:670px;margin:.35rem 0 0}
.ww-auth-card{padding:1.2rem 1.4rem;border:1px solid #2b493b;background:linear-gradient(145deg,#14251d,#0e1915);border-radius:20px;min-height:150px}
.ww-feature{padding:.75rem 0;border-bottom:1px solid #ffffff10}.ww-feature:last-child{border:0}.ww-feature b{color:#e5fff0}.ww-feature small{display:block;color:#a9c2b2;margin-top:.15rem}
.ww-kpis{display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1rem}.ww-kpi{border:1px solid #73e6a534;background:#0b1b13a8;border-radius:12px;padding:.65rem .85rem;color:#d9f8e5;font-size:.86rem}
.ww-steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.65rem;margin-top:1.2rem}.ww-step{border:1px solid #ffffff18;background:#ffffff08;border-radius:14px;padding:.8rem;display:flex;gap:.7rem;align-items:center}.ww-step i{font-style:normal;background:#145c3b;color:#d9fbe8;border-radius:10px;padding:.45rem .55rem;font-weight:800}.ww-step b{display:block;font-size:.9rem}.ww-step small{color:#9db6a6}
.ww-profile{display:flex;gap:1rem;align-items:center;padding:1.3rem;border:1px solid #2b493b;background:linear-gradient(145deg,#14251d,#0e1915);border-radius:20px;margin:.8rem 0 1.2rem}.ww-avatar{width:72px;height:72px;flex:0 0 72px;border-radius:50%;display:grid;place-items:center;background:linear-gradient(145deg,#3bd28c,#117a4c);color:#062013;font-weight:850;font-size:1.45rem;box-shadow:0 8px 26px #10b98140}.ww-profile h2{margin:0!important}.ww-badge{display:inline-block;border:1px solid #64e6a655;background:#0c3925;color:#a8f5c8;padding:.28rem .65rem;border-radius:999px;font-size:.75rem;font-weight:750;text-transform:uppercase;letter-spacing:.08em}
.ww-confirm{border:1px solid #34d39988;background:linear-gradient(135deg,#064e3b88,#0b281d);padding:1.2rem 1.4rem;border-radius:18px;margin:.7rem 0 1rem;box-shadow:0 12px 32px #0003}.ww-confirm h3{margin:.2rem 0 .6rem}.ww-confirm-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.65rem}.ww-confirm-item{background:#ffffff08;border:1px solid #ffffff12;border-radius:12px;padding:.65rem}.ww-confirm-item small{display:block;color:#a9c2b2}
.ww-card{border:1px solid #ffffff16;background:linear-gradient(145deg,#ffffff0b,#ffffff04);border-radius:16px;padding:1rem 1.1rem;box-shadow:0 10px 28px #0002;margin:.55rem 0}
.ww-glass-panel{height:100%;border:1px solid rgba(110,231,183,.18);background:linear-gradient(145deg,rgba(255,255,255,.075),rgba(255,255,255,.025));backdrop-filter:blur(18px);border-radius:20px;padding:1.2rem 1.3rem;box-shadow:0 18px 42px #0003,inset 0 1px #ffffff0a}
.ww-activity{display:flex;gap:.8rem;align-items:flex-start;padding:.9rem 0;border-bottom:1px solid #ffffff12}.ww-activity:last-child{border:0}.ww-activity-icon{display:grid;place-items:center;width:38px;height:38px;flex:0 0 38px;border-radius:13px;background:linear-gradient(145deg,#34d399,#047857);color:#032014;font-weight:850}.ww-activity small{display:block;color:#9db6a6;margin-top:.25rem}.ww-chart-head{display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;flex-wrap:wrap}.ww-chart-head p{color:#9db6a6;margin:.2rem 0}
.ww-status{display:inline-block;border:1px solid #34d39966;background:#064e3b;color:#a7f3d0;border-radius:999px;padding:.23rem .65rem;font-size:.75rem;font-weight:750}
.ww-status-critical{border-color:#fb718566;background:#7f1d1d;color:#fecaca}.ww-status-progress{border-color:#fbbf2466;background:#713f12;color:#fde68a}.ww-status-done{border-color:#34d39966;background:#064e3b;color:#a7f3d0}
.ww-nav-label{font-size:.72rem;text-transform:uppercase;letter-spacing:.16em;color:#83f2b4;font-weight:800;margin:.6rem .4rem}
section[data-testid="stSidebar"] button{border-radius:11px!important;text-align:left!important;min-height:2.55rem}
section[data-testid="stSidebar"] button[kind="primary"]{box-shadow:0 6px 18px #10b98133}
.ww-timeline{list-style:none;margin:.8rem 0 1rem;padding:0 0 0 1.1rem;border-left:2px solid #2c6948}
.ww-timeline li{position:relative;margin:0;padding:0 0 1rem 1rem;color:#e7f4eb}
.ww-timeline li:before{content:'';position:absolute;left:-1.48rem;top:.28rem;width:.62rem;height:.62rem;border-radius:50%;background:#65e6a5;border:2px solid #102019;box-shadow:0 0 0 2px #36724f}
.ww-timeline strong{color:#dffff0}.ww-timeline small{display:block;color:#9db6a6;margin:.2rem 0}.ww-timeline p{margin:.3rem 0;color:#c7d8cd}
@media(max-width:700px){.ww-hero{padding:1.35rem;border-radius:18px}.block-container{padding-left:1rem;padding-right:1rem}}
@media(max-width:700px){.ww-steps{grid-template-columns:repeat(2,minmax(0,1fr))}.ww-confirm-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:520px){.ww-hero h1{font-size:2rem}.ww-kpi{font-size:.76rem;padding:.55rem .65rem}div[data-testid="stForm"]{padding:.9rem;border-radius:14px}[data-testid="stMetric"]{min-height:92px;padding:13px;border-radius:14px}.ww-profile{align-items:flex-start;padding:1rem}.ww-avatar{width:54px;height:54px;flex-basis:54px;font-size:1.15rem}.ww-confirm-grid{grid-template-columns:1fr}.ww-step{padding:.65rem}}
.ww-landing {max-width:1120px;margin:0 auto 1.6rem}
.ww-landing .ww-hero {text-align:center;padding:2.8rem 1.8rem}
.ww-landing .ww-hero p {margin:.7rem auto 0;max-width:100%}
.ww-section-title {text-align:center;margin:1.8rem 0 1rem!important;font-size:1.3rem!important}
.ww-role-grid,.ww-feature-grid {display:grid;gap:1rem}
.ww-role-grid {grid-template-columns:repeat(3,minmax(0,1fr))}
.ww-feature-grid {grid-template-columns:repeat(4,minmax(0,1fr))}
.ww-landing .ww-card {margin:0;padding:1.15rem;transition:border-color .18s,box-shadow .18s}
.ww-landing .ww-card:hover {border-color:#4b9168;box-shadow:0 12px 30px #0003}
.ww-landing .ww-card h3 {font-size:1.05rem;margin:0 0 .5rem;letter-spacing:normal!important}
.ww-landing .ww-card p {color:#adc7b7;font-size:.92rem;line-height:1.6;margin:0}
.ww-disclosure {text-align:center;color:#adc7b7;font-size:.85rem;margin:1.25rem auto}
.st-key-auth_panel {max-width:760px;margin:0 auto;border:1px solid #315440;
    border-radius:22px;padding:1.4rem;background:linear-gradient(145deg,#14251d,#0e1915)}
.st-key-auth_panel [data-testid="stForm"] {background:#0d1c15}
.ww-field-error {color:#ffc3bb;font-size:.88rem;line-height:1.4;margin:0 0 .4rem}
@media(max-width:900px){.ww-feature-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.ww-role-grid{grid-template-columns:1fr}.st-key-auth_panel{padding:1rem}
[data-testid="stHorizontalBlock"]{flex-wrap:wrap}
[data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{width:100%!important;flex:1 1 100%!important;min-width:0!important}}
@media(max-width:380px){.ww-feature-grid,.ww-steps{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}div.stButton>button:hover,div.stFormSubmitButton>button:hover{transform:none}}

.ww-brand{text-align:center;font-size:1.65rem;font-weight:800;letter-spacing:-.04em;color:#edf8f1;margin:.3rem 0 1.25rem}
.ww-hero-compact{padding:1.2rem 1.5rem;margin-bottom:1.3rem;border-radius:18px}
.ww-hero-compact h1{font-size:clamp(1.5rem,3vw,2rem);margin:.6rem 0 .35rem}
.ww-sidebar-brand{font-size:1.2rem;font-weight:800;text-align:center;margin:.5rem 0 1rem}
.ww-identity{border:1px solid #315440;border-radius:14px;padding:.9rem;color:#d9eee1}
.ww-identity small{color:#a5c7b2}
section[data-testid="stSidebar"] button[kind="secondary"]{background:transparent!important;color:#bdd5c6!important;border:1px solid transparent!important;box-shadow:none;font-weight:500}
section[data-testid="stSidebar"] button[kind="primary"]{background:#183e2b!important;color:#9df0bd!important;border:1px solid #326448!important;border-left:4px solid #64e6a6!important;box-shadow:none;font-weight:700}
section[data-testid="stSidebar"] button:hover{background:#163325!important;border-color:#315440!important;transform:none!important;filter:none!important}
section[data-testid="stSidebar"] button p{text-align:left;width:100%;font-size:.9rem}
.ww-nav-label{margin:1rem .45rem .25rem;font-size:.66rem}
[data-testid="stSidebarContent"]{padding-bottom:1.5rem}
.ww-guide{text-align:center;min-height:310px;padding:1.5rem;display:flex;flex-direction:column;gap:.6rem;justify-content:center}
.ww-guide-icon{font-size:2.2rem}.ww-guide-arrow{font-size:2rem;color:#64e6a6}.ww-guide p{color:#b2cfbd}
.ww-announcement h3{margin:.7rem 0}.ww-announcement small{color:#a5c7b2}
@media(max-width:640px){.ww-hero-compact{padding:1rem}.ww-brand{font-size:1.35rem}.ww-guide{min-height:0}}

section[data-testid="stSidebar"] button{justify-content:flex-start!important;min-height:2.4rem!important;padding:.4rem .7rem!important}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.35rem}
section[data-testid="stSidebar"] button > div{justify-content:flex-start!important}
[data-testid="stMetricValue"]{font-size:clamp(1.35rem,2.3vw,2rem)!important}
</style>""", unsafe_allow_html=True)

def read_telemetry():
    return load_telemetry()


def safe_csv(frame):
    safe=frame.copy()
    for col in safe.columns:
        safe[col]=safe[col].map(lambda value: "'"+value if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@','\t','\r')) else value)
    return safe.to_csv(index=False).encode('utf-8-sig')

def render_sensor_analytics():
    telemetry=read_telemetry()
    st.subheader('Virtual ultrasonic sensor telemetry')
    if telemetry.empty:
        st.info('No sensor readings yet. Start the optional simulator with `python main.py`. Complaint reporting remains available.')
        return
    latest=telemetry.iloc[-1]; fill=float(latest.FillPercent)
    status=complaints.status_for_fill(fill)
    a,b,c,d=st.columns(4)
    a.metric('Latest distance',f"{latest.Distance:.1f} cm")
    b.metric('Current fill',f'{fill:.1f}%')
    c.metric('Bin status',status)
    d.metric('Collection alert','Yes' if fill>=80 else 'No')
    left,right=st.columns(2)
    gauge=go.Figure(go.Indicator(mode='gauge+number',value=fill,number={'suffix':'%'},title={'text':'Latest sensor fill'},gauge={'axis':{'range':[0,100]},'steps':[{'range':[0,50],'color':'#14532d'},{'range':[50,80],'color':'#a16207'},{'range':[80,100],'color':'#991b1b'}],'bar':{'color':'#34d399'},'threshold':{'line':{'color':'#f87171','width':4},'value':80}}))
    gauge.update_layout(template='plotly_dark',height=300,margin={'t':45,'b':10,'l':20,'r':20})
    with left: show_chart(gauge,width='stretch')
    st.caption('Source: independent simulated CSV sensor log. These readings are not synchronized with database campus bins. Times shown in IST.')
    period=st.selectbox('CSV history range',['Last hour','Last 24 hours','Last 7 days','All readings'],index=1)
    detail=st.selectbox('CSV display detail',['Automatic','Raw readings','Hourly mean','Daily mean'])
    delta={'Last hour':timedelta(hours=1),'Last 24 hours':timedelta(days=1),'Last 7 days':timedelta(days=7)}.get(period)
    selected=telemetry[telemetry.Timestamp.ge(telemetry.Timestamp.max()-delta)] if delta else telemetry
    trend=selected.set_index('Timestamp')
    rule='h' if detail=='Hourly mean' else ('D' if detail=='Daily mean' else ('min' if detail=='Automatic' and len(trend)>300 else None))
    if rule: trend=trend.resample(rule)[['Distance','FillPercent']].mean().dropna().reset_index()
    else: trend=selected
    fig=px.line(trend,x='Timestamp',y='FillPercent',markers=len(trend)<80,title='CSV fill history'+(' (display means)' if rule else ''),template='plotly_dark',labels={'Timestamp':'Reading time (IST)','FillPercent':'Fill (%)'})
    fig.add_hline(y=80,line_dash='dash',line_color='#ef4444',annotation_text='Critical: 80%',annotation_position='top left')
    fig.update_yaxes(range=[0,105]);fig.update_xaxes(tickformat='%d %b<br>%H:%M')
    st.caption('Time range is relative to the latest valid CSV reading. Display aggregation does not modify stored readings.')
    with right: show_chart(fig,width='stretch')
    canonical=telemetry.copy(); canonical['Dashboard status']=canonical.FillPercent.map(complaints.status_for_fill)
    left,right=st.columns(2)
    with left: show_chart(px.histogram(canonical,x='Dashboard status',color='Dashboard status',title='Reading status distribution',template='plotly_dark',category_orders={'Dashboard status':['Normal','Moderate','Critical']},color_discrete_map={'Normal':'#22c55e','Moderate':'#f59e0b','Critical':'#ef4444'}),width='stretch')
    with right: show_chart(px.histogram(canonical,x='Alert',color='Alert',title='Alert frequency (source CSV labels)',template='plotly_dark'),width='stretch')
    st.progress(fill/100,text=f'Current fill {fill:.1f}% · Remaining capacity {100-fill:.1f}%')
    if fill>=80: st.error('Critical sensor reading: collection required.')
    elif fill>=50: st.warning('Moderate sensor reading: schedule collection.')
    else: st.success('Normal sensor reading: no immediate collection required.')
    st.caption('Historical CSV values and source labels are preserved. Dashboard labels are normalized using the 50% and 80% thresholds.')
    show_table(telemetry.tail(50),hide_index=True,width='stretch')
    st.download_button('Download sensor telemetry',safe_csv(telemetry),'bin_telemetry_log.csv','text/csv')

def save_upload(upload, kind):
    if upload is None: return None
    data=upload.getvalue()
    if len(data)>5*1024*1024: raise ValueError('Image must be 5 MB or smaller.')
    if not (data.startswith(b'\xff\xd8\xff') or data.startswith(b'\x89PNG\r\n\x1a\n')):
        raise ValueError('Only valid JPEG and PNG images are accepted.')
    ext='.jpg' if data.startswith(b'\xff\xd8\xff') else '.png'
    folder=UPLOAD_DIR/kind; folder.mkdir(parents=True,exist_ok=True)
    name=f'{uuid.uuid4().hex}{ext}'; (folder/name).write_bytes(data)
    return f'uploads/{kind}/{name}'

def image_for(row, kind):
    with connect() as con:
        at=con.execute('SELECT file_path FROM complaint_attachments WHERE complaint_id=? AND attachment_type=? ORDER BY id DESC LIMIT 1',(row['id'],kind)).fetchone()
    if at:
        p=ROOT/'data'/at['file_path']
        if p.is_file(): st.image(str(p),caption='Reported image' if kind=='complaint' else 'Resolution image',width=360)

def get_user(): return st.session_state.get('user')

STUDENT_DEPARTMENTS=[
    'Computer Science and Engineering','Information Science and Engineering',
    'Artificial Intelligence and Machine Learning','Electronics and Communication Engineering',
    'Electrical and Electronics Engineering','Mechanical Engineering','Civil Engineering',
    'Biotechnology','Aerospace Engineering','Chemical Engineering','Other'
]
STUDY_YEARS=['1st Year','2nd Year','3rd Year','4th Year']

def navigate_to(key, value):
    """Navigation state is updated in a Streamlit callback, before widgets mount."""
    st.session_state[key]=value

def navigation_menu(key, label, pages):
    selected=st.session_state.get(key)
    if selected not in pages: st.session_state[key]=pages[0]
    groups={
        'Overview':'Workspace','All Complaints':'Operations','Campus Bin Monitoring':'Operations','Campus Map':'Operations',
        'Collection Planning':'Operations','Analytics':'Operations','Cleaner Management':'Management',
        'Bin Management':'Management','Reports':'Management','Registration Codes / User Invitations':'Management',
        'Announcements':'Communication','Profile':'Account'}
    icons={'Overview':'dashboard','All Complaints':'assignment','Report Waste Issue':'add_circle',
        'My Complaints':'history','Campus Bin Monitoring':'monitoring','Campus Map':'map','Campus Bin Map':'map',
        'Cleaner Management':'group','Bin Management':'delete','Collection Planning':'format_list_numbered',
        'Analytics':'bar_chart','Reports':'download','Announcements':'campaign','Profile':'person',
        'Waste Segregation Guide':'recycling','Assigned Tasks':'assignment','Tasks In Progress':'pending',
        'Completed Tasks':'task_alt','Registration Codes / User Invitations':'key'}
    previous=None
    for page in pages:
        group=groups.get(page,'Workspace') if key=='authority_page' else ('Account' if page=='Profile' else ('Communication' if page=='Announcements' else 'Workspace'))
        if group!=previous:
            st.sidebar.markdown(f'<div class="ww-nav-label">{group}</div>',unsafe_allow_html=True);previous=group
        slug=re.sub(r'[^a-z0-9]+','_',page.lower()).strip('_')
        st.sidebar.button(page,icon=f':material/{icons.get(page,"circle")}:',type='primary' if page==st.session_state[key] else 'secondary',width='stretch',
            key=f'{key}_nav_{slug}',on_click=navigate_to,args=(key,page))
    return st.session_state[key]


def get_campus_locations(include_unassigned=False,include_zones=True):
    with connect() as con:
        locations=[r[0] for r in con.execute("SELECT DISTINCT location FROM bins WHERE active=1 AND trim(location)<>'' ORDER BY location")]
        zones=[r[0] for r in con.execute("SELECT DISTINCT zone FROM bins WHERE active=1 AND trim(zone)<>'' ORDER BY zone")]
        historical=[r[0] for r in con.execute("SELECT DISTINCT location FROM complaints WHERE trim(location)<>'' ORDER BY location")]
    values=sorted(set(locations+(zones if include_zones else [])+historical)-{'Other'})
    if include_unassigned: values=['Unassigned']+values
    return values or (['Unassigned'] if include_unassigned else [])

def render_submission_confirmation():
    confirmation=st.session_state.get('complaint_confirmation')
    if not confirmation: return
    if st.session_state.pop('complaint_toast_pending',False):
        st.toast(f"Complaint {confirmation['id']} submitted successfully",icon='✅')
    st.markdown(f'''<section class="ww-confirm"><h3>Complaint submitted successfully</h3><div class="ww-confirm-grid">
      <div class="ww-confirm-item"><small>Complaint ID</small><b>{html.escape(confirmation['id'])}</b></div>
      <div class="ww-confirm-item"><small>Location</small><b>{html.escape(confirmation['location'])}</b></div>
      <div class="ww-confirm-item"><small>Issue category</small><b>{html.escape(confirmation['category'])}</b></div>
      <div class="ww-confirm-item"><small>Submitted</small><b>{html.escape(confirmation['created_at'])}</b></div>
      <div class="ww-confirm-item"><small>Current status</small><b>{html.escape(confirmation['status'])}</b></div>
    </div></section>''',unsafe_allow_html=True)
    left,right=st.columns(2)
    left.button('View My Complaints',key='confirmation_view_complaints',on_click=navigate_to,args=('student_page','My Complaints'))
    right.button('Submit Another Complaint',key='confirmation_new_complaint',on_click=start_another_complaint)

def start_another_complaint():
    st.session_state['student_page']='Report Waste Issue'
    st.session_state['report_form_epoch']=uuid.uuid4().hex
    st.session_state['report_submission_token']=uuid.uuid4().hex
    st.session_state.pop('complaint_confirmation',None)

def render_profile(user):
    details=auth.get_profile_details(user)
    name=details['full_name']; initials=''.join(part[0] for part in name.split()[:2]).upper() or 'U'
    role_label={'STUDENT':'Student','CLEANER':'Cleaner','AUTHORITY':'College Authority'}[user['role']]
    st.markdown(f'<section class="ww-profile"><div class="ww-avatar">{html.escape(initials)}</div><div><h2>{html.escape(name)}</h2><span class="ww-badge">{role_label}</span><p>{html.escape(details.get("email") or details["username"])}</p></div></section>',unsafe_allow_html=True)
    st.subheader('Account details')
    profile=details['profile']
    info=[('Full name',name),('Email address',details.get('email') or 'Not provided'),('Role',role_label),('Account created',details.get('created_at') or 'Unavailable')]
    if user['role']=='STUDENT':
        info += [('Student ID',profile.get('student_id') or 'Not provided'),('Department',profile.get('department') or 'Not provided'),('Year',profile.get('year_of_study') or 'Not provided')]
    elif user['role']=='CLEANER':
        info += [('Employee ID',profile.get('employee_id') or 'Not provided'),('Phone',profile.get('phone') or 'Not provided'),('Assigned zone',profile.get('assigned_zone') or 'Unassigned')]
        if profile.get('requested_zone'): info.append(('Requested zone',profile['requested_zone']))
    else:
        info += [('Staff ID',profile.get('staff_id') or 'Not provided'),('Department',profile.get('department') or 'Not provided'),('Designation',profile.get('title') or 'Not provided'),('Phone',profile.get('phone') or 'Not provided')]
    cols=st.columns(2)
    for i,(label,value) in enumerate(info):
        cols[i%2].markdown(f'<div class="ww-card"><small>{html.escape(label)}</small><br><b>{html.escape(str(value))}</b></div>',unsafe_allow_html=True)
    with st.expander('Edit profile'):
        with st.form('edit_profile'):
            full_name=st.text_input('Full name',value=name)
            email=st.text_input('Email address',value=details.get('email') or '')
            student_id=department=year=phone=authority_staff_id=authority_department=authority_title=None
            if user['role']=='STUDENT':
                profile['student_id']=profile.get('student_id') or ''
                student_id=st.text_input('Student ID / USN',value=profile['student_id'])
                dept_options=STUDENT_DEPARTMENTS
                dept_value=profile.get('department') or 'Other'
                if dept_value not in dept_options: dept_options=dept_options[:-1]+[dept_value,'Other']
                department=st.selectbox('Department',dept_options,index=dept_options.index(dept_value))
                year_value=profile.get('year_of_study') or STUDY_YEARS[0]
                year_options=STUDY_YEARS if year_value in STUDY_YEARS else [year_value]+STUDY_YEARS
                year=st.selectbox('Year of study',year_options,index=year_options.index(year_value))
            elif user['role']=='CLEANER': phone=st.text_input('Phone number',value=profile.get('phone') or '')
            else:
                authority_staff_id=st.text_input('Staff ID',value=profile.get('staff_id') or '')
                authority_department=st.text_input('Department',value=profile.get('department') or '')
                authority_title=st.text_input('Designation',value=profile.get('title') or '')
                phone=st.text_input('Phone number',value=profile.get('phone') or '')
            save=st.form_submit_button('Save profile changes',type='primary')
        if save:
            try:
                auth.update_profile(user,full_name,email,student_id=student_id,department=department,year=year,phone=phone,authority_staff_id=authority_staff_id,authority_department=authority_department,authority_title=authority_title)
                st.session_state.user['full_name']=full_name.strip()
                st.session_state.user['username']=email.strip().lower() or st.session_state.user['username']
                st.success('Profile updated.'); st.rerun()
            except Exception as exc: st.error(str(exc))
    with st.expander('Change password'):
        with st.form('change_profile_password'):
            current=st.text_input('Current password',type='password')
            new=st.text_input('New password',type='password',help='Use at least 8 characters.')
            confirm=st.text_input('Confirm new password',type='password')
            save_password=st.form_submit_button('Update password')
        if save_password:
            try:
                if new!=confirm: raise ValueError('Password confirmation does not match.')
                auth.change_password(user,current,new)
                st.success('Password changed successfully.')
            except Exception as exc: st.error(str(exc))

def render_registration_codes(user):
    st.subheader('Registration Codes / User Invitations')
    st.caption('Invite another College Administrator. Cleaning Staff accounts are created in Cleaner Management.')
    left,right=st.columns(2)
    for col,role,label in ((left,'AUTHORITY','College Administrator'),):
        with col:
            st.markdown(f'<div class="ww-card"><b>{label} invitation</b><br><small>Only registers a {label} account.</small></div>',unsafe_allow_html=True)
            with st.form(f'issue_{role.lower()}_code'):
                expiry=st.selectbox('Expires after',['1 hour','24 hours','7 days'],key=f'expiry_{role}')
                uses=st.number_input('Usage limit',min_value=1,max_value=25,value=1,step=1,key=f'uses_{role}')
                generate=st.form_submit_button(f'Generate {label} Code',type='primary',width='stretch')
            if generate:
                try:
                    hours={'1 hour':1,'24 hours':24,'7 days':168}[expiry]
                    code=auth.issue_authorization_code(user,role,hours,int(uses))
                    st.session_state['new_registration_code_once']={'role':role,'code':code}
                    st.success(f'{label} code generated. Copy it now; the database stores only its hash.')
                except Exception as exc: st.error(str(exc))
    one_time=st.session_state.pop('new_registration_code_once',None)
    if one_time:
        label='Cleaner' if one_time['role']=='CLEANER' else 'College Authority'
        st.markdown(f'<div class="ww-card"><b>New {label} code · copy it now</b></div>',unsafe_allow_html=True)
        st.code(one_time['code'],language=None)
    with connect() as con:
        issued=con.execute('SELECT id,role,created_at,expires_at,max_uses,use_count,active,revoked_at FROM registration_codes WHERE created_by=? ORDER BY id DESC',(user['id'],)).fetchall()
    active=[]; expired=[]; other=[]
    now=datetime.now().astimezone()
    for row in issued:
        item=dict(row)
        try: expiry_dt=datetime.fromisoformat(item['expires_at']).astimezone()
        except (TypeError,ValueError): expiry_dt=now-timedelta(seconds=1)
        if item['revoked_at']:
            item['status']='Revoked'; other.append(item)
        elif expiry_dt<=now:
            item['status']='Expired'; expired.append(item)
        elif item['active'] and item['use_count']<item['max_uses']:
            item['status']='Active'; active.append(item)
        else:
            item['status']='Fully used'; other.append(item)
    st.subheader('Active invitations')
    if active:
        show_table(pd.DataFrame([{k:r[k] for k in ('role','created_at','expires_at','use_count','max_uses','status')} for r in active]),hide_index=True,width='stretch')
        options={f"{r['role'].title()} · expires {r['expires_at']} · {r['use_count']}/{r['max_uses']} uses":r['id'] for r in active}
        chosen=st.selectbox('Select an invitation to revoke',list(options),key='revoke_invitation_choice')
        if st.button('Revoke selected invitation',key='revoke_invitation',type='secondary'):
            try:
                auth.revoke_authorization_code(user,options[chosen]); st.success('Invitation revoked.'); st.rerun()
            except Exception as exc: st.error(str(exc))
    else: st.info('There are no active invitations.')
    with st.expander(f'Expired invitations ({len(expired)})'):
        if expired: show_table(pd.DataFrame([{k:r[k] for k in ('role','created_at','expires_at','use_count','max_uses','status')} for r in expired]),hide_index=True,width='stretch')
        else: st.caption('No expired invitations.')
    with st.expander(f'Used or revoked invitations ({len(other)})'):
        if other: show_table(pd.DataFrame([{k:r[k] for k in ('role','created_at','expires_at','use_count','max_uses','status')} for r in other]),hide_index=True,width='stretch')
        else: st.caption('No used or revoked invitations.')

def show_auth():
    roles=[('Student','Report waste, track your complaints, and verify or reopen completed cleanups.'),
           ('Cleaning Staff','Accept assigned tasks, share progress, and submit cleanup results.'),
           ('College Administrator','Assign tasks, monitor activity, and prioritize campus collections.')]
    features=[('Location-based reporting','Pinpoint waste issues around campus.'),
              ('Optional photos','Add a photo to help explain an issue.'),
              ('Complaint tracking','Follow every update in your complaint history.'),
              ('Task assignment','Coordinate cleaning staff and campus zones.'),
              ('Campus map','Explore campus bins and reported issues.'),
              ('Announcements','Read campus updates and scheduled notices.'),
              ('Collection priorities','Plan collections using urgency and fill levels.'),
              ('Resolution verification','Confirm the cleanup or reopen an issue.')]
    cards=lambda items: ''.join(f'<article class="ww-card"><h3>{title}</h3><p>{text}</p></article>' for title,text in items)
    steps=''.join(f'<div class="ww-step"><i>{i:02}</i><span><b>{title}</b><small>{text}</small></span></div>'
                  for i,(title,text) in enumerate([('Report','Share the issue'),('Assign','Coordinate a cleaner'),('Resolve','Record the cleanup'),('Verify','Confirm the result')],1))
    st.markdown(f"""<main class="ww-landing"><section class="ww-hero">
<span class="ww-kicker">Smart campus &middot; SDG 11</span><h1>Campus WasteWise</h1>
<p>Report campus waste. Coordinate cleanups. Track resolution.</p>
<h2 class="ww-section-title">Report &rarr; Assign &rarr; Resolve &rarr; Verify</h2><div class="ww-steps">{steps}</div></section>
<h2 class="ww-section-title">A shared effort. A cleaner campus.</h2><div class="ww-role-grid">{cards(roles)}</div>
<h2 class="ww-section-title">Everything you need to coordinate a cleanup</h2><div class="ww-feature-grid">{cards(features)}</div>
<p class="ww-disclosure"><strong>Simulated monitoring:</strong> Bin locations and sensor values are illustrative or simulated.</p></main>""",unsafe_allow_html=True)
    with st.container(key='auth_panel'):
        if auth.first_authority_needed():
            st.info('Ready for first administrator setup. Create an account as College Administrator using a one-time code from the local bootstrap command.')
        signin,register=st.tabs(['Log in','Create an account'])
        with signin:
            st.markdown('#### Welcome back')
            st.caption('Use your registered email address or account username.')
            with st.form('login'):
                username=st.text_input('Email or username',placeholder='you@campus.edu or your account name')
                password=st.text_input('Password',type='password')
                submit=st.form_submit_button('Log in to Campus WasteWise',type='primary',width='stretch')
            if submit:
                user=auth.authenticate(username,password)
                if user: st.session_state.user=user; st.rerun()
                else: st.error('Email or password is incorrect, or the account is inactive.')
        with register:
            st.markdown('#### Join Campus WasteWise')
            st.caption('Fields marked * are required. Your account opens the matching workspace after registration.')
            role_label=st.selectbox('I am registering as',['Student','College Administrator'],key='signup_role')
            role={'Student':'STUDENT','Cleaning Staff':'CLEANER','College Administrator':'AUTHORITY'}[role_label]
            messages={}
            with st.form('account_registration',clear_on_submit=False):
                name=st.text_input('Full name *',placeholder='Your name',key='signup_name')
                messages['name']=st.empty()
                email=st.text_input('Email address *',placeholder='name@example.com',key='signup_email')
                messages['email']=st.empty()
                student_id=department=year=employee_id=zone=phone=''
                authority_staff_id=authority_department=authority_title=''
                authorization_code=''
                if role=='STUDENT':
                    c1,c2=st.columns(2)
                    with c1:
                        student_id=st.text_input('Student ID / USN *',key='signup_student_id')
                        messages['student_id']=st.empty()
                    with c2:
                        department=st.selectbox('Department *',STUDENT_DEPARTMENTS,key='signup_department')
                        messages['department']=st.empty()
                    year=st.selectbox('Year of study *',STUDY_YEARS,key='signup_year')
                else:
                    c1,c2=st.columns(2)
                    with c1:
                        authority_staff_id=st.text_input('Staff ID *',key='signup_authority_staff_id')
                        messages['staff_id']=st.empty()
                    with c2: authority_department=st.text_input('Department (optional)')
                    c1,c2=st.columns(2)
                    authority_title=c1.text_input('Designation (optional)')
                    phone=c2.text_input('Phone (optional)')
                if role!='STUDENT':
                    st.caption('Staff ID is required for registration; entering an ID does not verify employment.')
                    if not PROTOTYPE_MODE or auth.first_authority_needed():
                        if auth.first_authority_needed():
                            st.info('First administrator setup: run the local bootstrap command shown below, then enter its one-time code.')
                            st.code('python -m services.auth_codes bootstrap-authority',language=None)
                        authorization_code=st.text_input('College Authority authorization code',type='password',help='Use an invitation issued for your role. Codes expire and have limited uses.')
                        messages['authorization_code']=st.empty()
                c1,c2=st.columns(2)
                with c1:
                    p1=st.text_input('Create password *',type='password',help='Use at least 8 characters.')
                    messages['password']=st.empty()
                with c2:
                    p2=st.text_input('Confirm password *',type='password')
                    messages['confirmation']=st.empty()
                summary=st.empty()
                submit=st.form_submit_button(f'Create {role_label} account',type='primary',width='stretch')
            if submit:
                errors=auth.registration_errors(name,email,p1,role,student_id=student_id,department=department,
                    employee_id=employee_id,authority_staff_id=authority_staff_id,confirmation=p2)
                if not errors:
                    try:
                        auth.register_account(name,email,p1,role,student_id,department,year,employee_id,zone,phone,authorization_code or None,authority_staff_id=authority_staff_id,authority_department=authority_department,authority_title=authority_title)
                        user=auth.authenticate(email,p1)
                        if user:
                            st.session_state.user=user
                            st.session_state['registration_success']='Account created successfully. Welcome to your workspace.'
                            st.rerun()
                        st.success('Account created successfully. Log in to continue.')
                    except auth.RegistrationError as e: errors=e.errors
                    except PermissionError as e: errors={'authorization_code':str(e)}
                    except ValueError as e: errors={'account':str(e)}
                    except sqlite3.IntegrityError:
                        errors={'account':'An account with this email or ID already exists. Check these fields or log in.'}
                if errors:
                    for field,message in errors.items():
                        if field in messages:
                            messages[field].markdown(f'<p class="ww-field-error" role="alert">{html.escape(message)}</p>',unsafe_allow_html=True)
                    labels={'name':'Full name','email':'Email address','password':'Create password',
                            'confirmation':'Confirm password','staff_id':'Staff ID','student_id':'Student ID / USN',
                            'department':'Department','authorization_code':'Authorization code','account':'Account details'}
                    summary.error('Please check: '+', '.join(labels.get(field,field) for field in errors)+'. '+
                                  (' '.join(message for field,message in errors.items() if field not in messages)))


def render_dashboard_hero(user, role_label, page):
    if 'registration_success' in st.session_state:
        st.success(st.session_state.pop('registration_success'))
    st.markdown('<div class="ww-brand">Campus WasteWise</div>',unsafe_allow_html=True)
    subtitles={'Overview':'Your campus activity and next actions in one place.',
        'All Complaints':'Filter reports, assign cleaning staff, and review resolution history.',
        'Campus Bin Monitoring':'Explore independent CSV telemetry and illustrative database bin readings.',
        'Announcements':'Campus notices, published in-app. Scheduling uses Asia/Kolkata time.',
        'Reports':'Choose filters and export genuine Excel reports.',
        'Cleaner Management':'Create staff accounts and manage campus assignments.',
        'Profile':'Manage your details and account password.',
        'Report Waste Issue':'Choose a campus location, describe the issue, and optionally attach a photo.',
        'My Complaints':'Track your reports, review cleanups, and verify or reopen a resolution.',
        'Campus Bin Map':'Explore illustrative bin locations and your campus reports.',
        'Campus Map':'Filter illustrative bin locations and inspect campus waste issues.',
        'Waste Segregation Guide':'Match everyday waste to the designated disposal category.',
        'Assigned Tasks':'Accept and start the cleanup tasks assigned to you.',
        'Tasks In Progress':'Record your cleanup work and submit resolution notes.',
        'Completed Tasks':'Review tasks submitted for verification and completed cleanups.',
        'Bin Management':'Maintain bin details, locations, categories, and illustrative readings.',
        'Collection Planning':'Review transparent collection priorities and the reasons behind each score.',
        'Analytics':'Explore daily report counts, issue patterns, and cleaning workloads.',
        'Registration Codes / User Invitations':'Issue and revoke time-limited administrator invitations.'}
    title=f"Hello, {html.escape(user['full_name'])}!" if page=='Overview' else html.escape(page)
    compact='' if page=='Overview' else ' ww-hero-compact'
    st.markdown(f'<section class="ww-hero{compact}"><span class="ww-kicker">{html.escape(role_label)} workspace &middot; {html.escape(page)}</span><h1>{title}</h1><p>{subtitles.get(page,"Manage your campus work and keep progress up to date.")}</p></section>',unsafe_allow_html=True)


def get_bins():
    with connect() as con: return pd.read_sql_query('SELECT * FROM bins WHERE active=1 ORDER BY location',con)

def render_map(user, complaint_rows=None):
    bins=get_bins()
    if bins.empty: st.info('No active campus bins.'); return
    locs=sorted(bins.location.unique())
    with st.expander('Map filters',expanded=True):
        a,b=st.columns(2); zones=sorted(bins.zone.unique())
        selected_zones=a.multiselect('Campus zone',zones,default=zones)
        categories=b.multiselect('Waste category',sorted(bins.waste_category.unique()),default=sorted(bins.waste_category.unique()))
        critical_only=st.checkbox('Critical bins only'); unresolved_only=st.checkbox('Locations with unresolved complaints')
    filtered=bins[bins.zone.isin(selected_zones)&bins.waste_category.isin(categories)].copy()
    if critical_only: filtered=filtered[filtered.fill_percentage>=80]
    if complaint_rows is None:
        with connect() as con:
            cr=pd.read_sql_query("SELECT location,custom_location,COUNT(*) n FROM complaints WHERE status NOT IN ('Verified') GROUP BY location,custom_location",con)
        counts={}
        for _,r in cr.iterrows(): counts[r.custom_location or r.location]=counts.get(r.custom_location or r.location,0)+int(r.n)
    else:
        counts={}
        for c in complaint_rows:
            if c['status']!='Verified':
                key=c.get('custom_location') or c['location']; counts[key]=counts.get(key,0)+1
    if unresolved_only: filtered=filtered[filtered.location.map(lambda x:counts.get(x,0)>0)]
    if filtered.empty: st.info('No bins match these filters.'); return
    style=st.selectbox('Map style',['Street map','Light map','Dark map'],key='map_style')
    tiles={'Street map':'OpenStreetMap','Light map':'CartoDB positron','Dark map':'CartoDB dark_matter'}[style]
    m=folium.Map(location=[filtered.latitude.mean(),filtered.longitude.mean()],zoom_start=17,tiles=tiles,control_scale=True)
    for _,r in filtered.iterrows():
        fill=float(r.fill_percentage); status=complaints.status_for_fill(fill); color={'Normal':'green','Moderate':'orange','Critical':'red'}[status]
        count=counts.get(r.location,0)
        popup=f"<b>{html.escape(str(r.bin_code))} · {html.escape(str(r['name']))}</b><br>{html.escape(str(r.location))}<br>Fill: {fill:.0f}% · {status}<br>{html.escape(str(r.waste_category))}<br>Source: {html.escape(str(r.data_source))}<br>Unresolved reports: {count}<br>{'Immediate collection' if fill>=80 or count else 'Routine monitoring'}<br>Updated: {html.escape(str(r.updated_at))}"
        folium.Marker([r.latitude,r.longitude],tooltip=f"{r['name']} · {fill:.0f}% · {status}",popup=folium.Popup(popup,max_width=300),icon=folium.Icon(color=color,icon='trash',prefix='fa')).add_to(m)
    m.fit_bounds(filtered[['latitude','longitude']].values.tolist(),padding=(35,35))
    st_folium(m,width='stretch',height=510,returned_objects=[],key=f"map_{style}_{user['role']}")
    st.caption('Marker locations are illustrative and telemetry is simulated. Map tiles require an internet connection; bin and complaint tables remain available below.')
    show_table(filtered[['bin_code','name','location','fill_percentage','waste_category','data_source']].rename(columns={'fill_percentage':'Fill (%)'}),hide_index=True,width='stretch')

def complaints_table(rows):
    if not rows: st.info('No complaints to display yet.'); return
    df=pd.DataFrame(rows)
    for optional in ('custom_location','deadline'):
        if optional in df and df[optional].isna().all(): df=df.drop(columns=[optional])
    keep=[c for c in ['complaint_code','location','custom_location','category','priority','status','cleaner_name','deadline','created_at','description'] if c in df.columns]
    show_table(df[keep].rename(columns={'complaint_code':'ID','location':'Campus location','custom_location':'Custom location','category':'Issue','priority':'Priority','status':'Status','cleaner_name':'Cleaner','deadline':'Deadline','created_at':'Reported at','description':'Description'}),hide_index=True,width='stretch')

def render_complaint_analytics(rows, heading='Complaint activity'):
    """Compact, responsive chart and activity feed based on persisted complaints."""
    left,right=st.columns([1.8,1],gap='medium')
    with left:
        st.markdown(f'<div class="ww-chart-head"><div><h3 style="margin:0">{html.escape(heading)}</h3><p>Reports submitted across campus</p></div><span class="ww-badge">Live records</span></div>',unsafe_allow_html=True)
        if rows:
            daily=daily_complaints(rows)
            if not daily.empty:
                daily['Date']=daily['Day'].map(lambda value:value.strftime('%d %b %Y'))
                fig=px.bar(daily,x='Date',y='Reports',color='Status',barmode='stack',template='plotly_dark',color_discrete_map={'Reported':'#34d399','Assigned':'#60a5fa','Accepted':'#38bdf8','In Progress':'#fbbf24','Resolved':'#a78bfa','Verified':'#86efac','Reopened':'#fb7185'})
                fig.update_layout(height=390,xaxis_title='Reported day (IST)',yaxis_title='Reports',bargap=.35)
                fig.update_xaxes(type='category',automargin=True);fig.update_yaxes(dtick=count_tick_step(daily.groupby('Day').Reports.sum().max()),tickformat=',d',rangemode='tozero')
                show_chart(fig,width='stretch',config={'displayModeBar':False})
            else: st.info('Complaint dates are not available for the chart yet.')
        else: st.info('Your campus activity will appear here as reports are submitted.')
    with right:
        activity=[]
        for row in rows[:4]:
            location=html.escape(str(row.get('custom_location') or row.get('location') or 'Campus'))
            code=html.escape(str(row.get('complaint_code') or 'Report'))
            category=html.escape(str(row.get('category') or 'Waste issue'))
            status=html.escape(str(row.get('status') or 'Reported'))
            created=html.escape(str(row.get('created_at') or ''))
            activity.append(f'<div class="ww-activity"><span class="ww-activity-icon">&#9851;</span><div><b>{code}</b><div>{category} at {location}</div><small>{status} &middot; {created}</small></div></div>')
        body=''.join(activity) or '<p>No updates yet. New reports will appear here.</p>'
        st.markdown(f'<div class="ww-glass-panel"><h3>Recent activity</h3><p>Latest complaint updates</p>{body}</div>',unsafe_allow_html=True)


def student_dashboard(user):
    pages=['Overview','Report Waste Issue','My Complaints','Campus Bin Map','Waste Segregation Guide','Announcements','Profile']
    page=navigation_menu('student_page','Student workspace',pages)
    rows=complaints.get_complaints(user)
    render_dashboard_hero(user,'Student',page)
    render_submission_confirmation()
    if page=='Overview':
        counts=[sum(r['status']==s for r in rows) for s in ('Reported','In Progress','Resolved','Verified')]
        cols=st.columns(4)
        for col,label,n in zip(cols,['Submitted','In progress','Awaiting review','Verified'],counts): col.metric(label,n)
        render_complaint_analytics(rows,'Your campus activity')
        st.subheader('Recent reports'); complaints_table(rows[:6]); st.subheader('Campus alerts')
        bins=get_bins(); critical=bins[bins.fill_percentage>=80]
        st.warning(f'{len(critical)} illustrative bin(s) currently show Critical fill levels.' if len(critical) else 'No illustrative bins are currently critical.')
        st.button('Report a waste issue',type='primary',key='student_quick_report',on_click=navigate_to,args=('student_page','Report Waste Issue'))
    elif page=='Report Waste Issue':
        bins=get_bins()
        if 'report_form_epoch' not in st.session_state: st.session_state['report_form_epoch']=uuid.uuid4().hex
        if 'report_submission_token' not in st.session_state: st.session_state['report_submission_token']=uuid.uuid4().hex
        epoch=st.session_state['report_form_epoch']
        locations=get_campus_locations(include_zones=False)+['Other']
        with st.form(f'report_issue_{epoch}'):
            location=st.selectbox('Campus location',locations,key=f'report_location_{epoch}'); custom=st.text_input('Custom location (if Other)',key=f'report_custom_{epoch}') if location=='Other' else None
            available=bins[bins.location==location] if location!='Other' else bins
            bin_options=['No specific bin']+available.bin_code.tolist(); selected=st.selectbox('Specific bin (optional)',bin_options,key=f'report_bin_{epoch}')
            category=st.selectbox('Issue category',complaints.ISSUES,key=f'report_category_{epoch}'); desc=st.text_area('Describe the issue',key=f'report_description_{epoch}'); photo=st.file_uploader('Photo (optional, JPEG/PNG, up to 5 MB)',type=['jpg','jpeg','png'],key=f'report_photo_{epoch}')
            submit=st.form_submit_button('Submit report',type='primary')
        if submit:
            try:
                rel=save_upload(photo,'complaints')
                bid=int(bins.loc[bins.bin_code==selected,'id'].iloc[0]) if selected!='No specific bin' else None
                token=st.session_state['report_submission_token']
                code=complaints.create_complaint(user,location,category,desc,custom,bid,rel,submission_key=token)
                with connect() as con: row=con.execute('SELECT complaint_code,custom_location,location,category,created_at,status FROM complaints WHERE complaint_code=?',(code,)).fetchone()
                st.session_state['complaint_confirmation']={'id':row['complaint_code'],'location':row['custom_location'] or row['location'],'category':row['category'],'created_at':row['created_at'],'status':row['status']}
                st.session_state['complaint_toast_pending']=True
                st.session_state['report_form_epoch']=uuid.uuid4().hex
                st.session_state['report_submission_token']=uuid.uuid4().hex
                st.rerun()
            except Exception as e: st.error(str(e))
    elif page=='My Complaints':
        if rows:
            export=pd.DataFrame([{k:r.get(k) for k in ('complaint_code','location','custom_location','category','description','priority','status','created_at','deadline')} for r in rows])
            st.download_button('Download my complaint history',safe_csv(export),'my_campus_reports.csv','text/csv')
            search=st.text_input('Search complaints',placeholder='Search by ID, location or issue',key='complaint_search').strip().lower()
            filters=st.columns(2); statuses=['All']+sorted({r['status'] for r in rows}); selected=filters[0].selectbox('Filter by status',statuses)
            sort_order=filters[1].selectbox('Sort by',['Newest first','Oldest first','Priority'])
            shown=[r for r in rows if (selected=='All' or r['status']==selected) and (not search or search in ' '.join(str(r.get(k) or '') for k in ('complaint_code','location','custom_location','category','description')).lower())]
            if sort_order=='Newest first': shown=sorted(shown,key=lambda r:r['created_at'],reverse=True)
            elif sort_order=='Oldest first': shown=sorted(shown,key=lambda r:r['created_at'])
            else: shown=sorted(shown,key=lambda r:({'Critical':0,'High':1,'Medium':2,'Low':3}.get(r['priority'],4),r['created_at']))
            for r in shown:
                status_class='ww-status-done' if r['status'] in ('Resolved','Verified') else ('ww-status-progress' if r['status'] in ('Assigned','Accepted','In Progress') else ('ww-status-critical' if r['priority'] in ('Critical','High') else ''))
                st.markdown(f"<article class='ww-card'><div style='display:flex;justify-content:space-between;gap:.7rem;align-items:center;flex-wrap:wrap'><b>{html.escape(r['complaint_code'])} · {html.escape(r['category'])}</b><span class='ww-status {status_class}'>{html.escape(r['status'])}</span></div><p>{html.escape(r['custom_location'] or r['location'])} · {html.escape(r['created_at'])}</p></article>",unsafe_allow_html=True)
                with st.expander('View complaint details and progress'):
                    st.write(f"**Location:** {r['custom_location'] or r['location']} · **Priority:** {r['priority']} · **Reported:** {r['created_at']}")
                    st.write(r['description']); image_for(r,'complaint')
                    if r['cleaner_name']: st.write(f"Assigned cleaner: {r['cleaner_name']}")
                    image_for(r,'resolution')
                    with connect() as con:
                        history=con.execute('SELECT h.*,u.full_name FROM complaint_history h JOIN users u ON u.id=h.changed_by WHERE complaint_id=? ORDER BY h.id',(r['id'],)).fetchall()
                        attempt=con.execute('SELECT * FROM resolution_attempts WHERE complaint_id=? ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone()
                    if history:
                        timeline=''.join(f"<li><strong>{html.escape(h['new_status'])}</strong><small>{html.escape(h['created_at'])} · {html.escape(h['full_name'])}</small><p>{html.escape(h['notes'] or 'Status updated')}</p></li>" for h in history)
                        st.markdown(f'<ol class="ww-timeline">{timeline}</ol>',unsafe_allow_html=True)
                    if attempt: st.info(f"Resolution notes: {attempt['resolution_notes']}")
                    if r['status']=='Resolved':
                        with st.form(f"feedback_{r['id']}"):
                            rating=st.slider('Resolution rating',1,5,5,key=f'rate_{r["id"]}'); feedback=st.text_area('Feedback or reason to reopen',key=f'fb_{r["id"]}'); verified=st.checkbox('I confirm this issue is resolved',key=f'verify_{r["id"]}'); submit=st.form_submit_button('Submit review')
                        if submit:
                            try: complaints.submit_feedback(user,r['id'],rating,feedback,verified); st.success('Review saved.'); st.rerun()
                            except Exception as e: st.error(str(e))
        else:
            st.info('You have no complaints yet. Report a campus waste issue to start tracking its resolution.')
            st.button('Report your first issue',on_click=navigate_to,args=('student_page','Report Waste Issue'))
    elif page=='Campus Bin Map': render_map(user,rows)
    elif page=='Waste Segregation Guide': render_waste_guide()
    elif page=='Announcements': render_announcements(user)
    elif page=='Profile': render_profile(user)

def cleaner_dashboard(user):
    pages=['Overview','Assigned Tasks','Tasks In Progress','Completed Tasks','Campus Map','Announcements','Profile']
    page=navigation_menu('cleaner_page','Cleaner workspace',pages); rows=complaints.get_complaints(user); render_dashboard_hero(user,'Cleaning Staff',page)
    if page=='Overview':
        cols=st.columns(4)
        for col,label,pred in zip(cols,['Assigned','Pending','In progress','Completed'],[lambda r:r['status'] in ('Assigned','Accepted','In Progress'),lambda r:r['status']=='Assigned',lambda r:r['status']=='In Progress',lambda r:r['status'] in ('Resolved','Verified')]): col.metric(label,sum(pred(r) for r in rows))
        render_complaint_analytics(rows,'Your assigned work')
        complaints_table(rows)
    elif page in ('Assigned Tasks','Tasks In Progress','Completed Tasks'):
        wanted={'Assigned Tasks':('Assigned','Accepted'),'Tasks In Progress':('In Progress',),'Completed Tasks':('Resolved','Verified')}[page]
        if page=='Completed Tasks' and rows:
            export=pd.DataFrame([{k:r.get(k) for k in ('complaint_code','location','category','priority','status','created_at','deadline')} for r in rows if r['status'] in wanted])
            st.download_button('Download my task history',safe_csv(export),'my_cleaner_tasks.csv','text/csv')
        if not any(r['status'] in wanted for r in rows):
            st.info('No tasks in this view. Assigned work will appear here when an administrator assigns a complaint.')
            st.button('View all work',on_click=navigate_to,args=('cleaner_page','Overview'))
        for r in rows:
            if r['status'] not in wanted: continue
            with st.expander(f"{r['complaint_code']} · {r['location']} · {r['priority']} · {r['status']}"):
                st.write(r['category']); st.write(r['description']); image_for(r,'complaint'); st.write(f"Deadline: {r['deadline'] or 'Not set'}")
                if r['status']=='Assigned' and st.button('Accept task',key=f"accept_{r['id']}"):
                    try: complaints.transition_complaint(user,r['id'],'Accepted'); st.rerun()
                    except Exception as e: st.error(str(e))
                if r['status']=='Accepted' and st.button('Start cleaning',key=f"start_{r['id']}"):
                    try: complaints.transition_complaint(user,r['id'],'In Progress'); st.rerun()
                    except Exception as e: st.error(str(e))
                if r['status']=='In Progress':
                    with st.form(f"resolve_{r['id']}"):
                        notes=st.text_area('Resolution notes (required)'); photo=st.file_uploader('Resolution photo (JPEG/PNG, up to 5 MB)',type=['jpg','jpeg','png'],key=f'photo_{r["id"]}'); submit=st.form_submit_button('Mark resolved')
                    if submit:
                        try:
                            if not notes.strip(): raise ValueError('Resolution notes are required.')
                            rel=save_upload(photo,'resolutions'); complaints.transition_complaint(user,r['id'],'Resolved',notes,rel); st.success('Task resolved; it is ready for student verification in My Complaints.'); st.rerun()
                        except Exception as e: st.error(str(e))
    elif page=='Campus Map': render_map(user,rows)
    elif page=='Announcements': render_announcements(user)
    elif page=='Profile':
        render_profile(user)

def authority_dashboard(user):
    pages=['Overview','All Complaints','Campus Bin Monitoring','Campus Map','Collection Planning','Analytics','Cleaner Management','Bin Management','Reports','Announcements','Profile']
    if not PROTOTYPE_MODE: pages.insert(9,'Registration Codes / User Invitations')
    page=navigation_menu('authority_page','Authority workspace',pages); rows=complaints.get_complaints(user); bins=get_bins(); render_dashboard_hero(user,'College Administrator',page)
    if page=='Registration Codes / User Invitations': render_registration_codes(user)
    elif page=='Overview':
        with connect() as con:
            students=con.execute("SELECT COUNT(*) FROM users WHERE role='STUDENT'").fetchone()[0]; cleaners=con.execute("SELECT COUNT(*) FROM users WHERE role='CLEANER' AND active=1").fetchone()[0]
        cols=st.columns(4)
        metrics=[('Students',students),('Active cleaners',cleaners),('Campus bins',len(bins)),('Unassigned reports',sum(r['status'] in ('Reported','Reopened') for r in rows))]
        for col,(label,val) in zip(cols,metrics): col.metric(label,val)
        cols=st.columns(4)
        for col,status in zip(cols,['Normal','Moderate','Critical','Unresolved complaints']): col.metric(status,len(bins[bins.fill_percentage.map(complaints.status_for_fill)==status]) if status!='Unresolved complaints' else sum(r['status'] not in ('Verified',) for r in rows))
        render_complaint_analytics(rows,'Campus complaint activity')
        st.subheader('Recent complaints'); complaints_table(rows[:8]); st.caption('Bin data is illustrative/simulated; complaints are user-submitted records.')
    elif page=='Campus Bin Monitoring':
        render_sensor_analytics()
        st.markdown('---')
        st.subheader('Database campus bins (illustrative / simulated)')
        st.caption('Database bin values change through the simulation button or manual bin edits. CSV sensor telemetry above is independent.')
        if not bins.empty:
            status=bins.fill_percentage.map(complaints.status_for_fill); show_table(bins.assign(status=status)[['bin_code','name','location','fill_percentage','status','waste_category','data_source','updated_at']],hide_index=True,width='stretch')
            fig=px.bar(bins,x='location',y='fill_percentage',color=status,color_discrete_map={'Normal':'#22c55e','Moderate':'#f59e0b','Critical':'#ef4444'},title='Current illustrative bin fill levels',template='plotly_dark',labels={'fill_percentage':'Fill (%)','location':'Campus location'})
            fig.add_hline(y=80,line_dash='dash',line_color='red'); show_chart(fig,width='stretch')
            if st.button('Generate simulated readings'):
                import random
                with connect() as con:
                    for _,b in bins.iterrows():
                        fill=max(0,min(100,float(b.fill_percentage)+random.randint(-8,12))); stat=complaints.status_for_fill(fill)
                        con.execute('UPDATE bins SET fill_percentage=?,data_source=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(fill,'Simulated telemetry',int(b.id)))
                        con.execute('INSERT INTO bin_readings(bin_id,distance,fill_percentage,status,data_source) VALUES(?,?,?,?,?)',(int(b.id),100-fill,fill,stat,'Simulated telemetry'))
                st.success('New simulated readings generated.'); st.rerun()
    elif page=='Campus Map': render_map(user,rows)
    elif page=='All Complaints':
        if rows:
            c1,c2=st.columns(2); statuses=['All']+sorted({r['status'] for r in rows}); status=c1.selectbox('Status',statuses); priorities=['All']+sorted({r['priority'] for r in rows}); priority=c2.selectbox('Priority',priorities)
            shown=[r for r in rows if (status=='All' or r['status']==status) and (priority=='All' or r['priority']==priority)]; complaints_table(shown)
            for r in shown:
                with st.expander(f"Manage {r['complaint_code']} · {r['status']}"):
                    st.write(r['description']); st.write(f"Student: {r['student_id']} · Cleaner: {r['cleaner_name'] or 'Unassigned'}"); image_for(r,'complaint')
                    cleaner_options=[]
                    with connect() as con: cleaner_options=con.execute("SELECT u.id,u.full_name,(SELECT COUNT(*) FROM complaints c WHERE c.current_cleaner_id=u.id AND c.status IN ('Assigned','Accepted','In Progress')) workload FROM users u WHERE u.role='CLEANER' AND u.active=1 ORDER BY u.full_name").fetchall()
                    if cleaner_options and r['status'] in ('Reported','Reopened','Assigned'):
                        chosen=st.selectbox('Assign cleaner',[dict(c) for c in cleaner_options],format_func=lambda x:f"{x['full_name']} ({x['workload']} active tasks)",key=f"as_{r['id']}")
                        reason=st.text_input('Assignment/reassignment reason (required when replacing)',key=f"reason_{r['id']}")
                        if st.button('Assign / reassign',key=f"assign_{r['id']}"):
                            try: complaints.assign_complaint(user,r['id'],chosen['id'],(datetime.now()+timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S'),reason); st.success('Cleaner assigned.'); st.rerun()
                            except Exception as e: st.error(str(e))
                    if r['status'] not in ('Verified',):
                        with st.form(f"priority_{r['id']}"):
                            priority=st.selectbox('Set priority',['Low','Medium','High','Critical'],index=['Low','Medium','High','Critical'].index(r['priority']) if r['priority'] in ['Low','Medium','High','Critical'] else 1)
                            priority_reason=st.text_input('Reason for priority change')
                            save_priority=st.form_submit_button('Save priority')
                        if save_priority:
                            try:
                                if not priority_reason.strip(): raise ValueError('A reason is required for priority changes.')
                                with connect() as con:
                                    con.execute('UPDATE complaints SET priority=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(priority,r['id']))
                                    log_audit(con,user['id'],'changed complaint priority','complaint',r['id'],f'{priority}: {priority_reason.strip()}')
                                    record_complaint_update(con,r['student_id'],'Complaint priority updated',f'{r["complaint_code"]} priority is now {priority}.',r['id'])
                                    if r['current_cleaner_id']: record_complaint_update(con,r['current_cleaner_id'],'Task priority updated',f'{r["complaint_code"]} priority is now {priority}.',r['id'])
                                st.success('Priority updated.'); st.rerun()
                            except Exception as e: st.error(str(e))
                    with connect() as con:
                        history=pd.read_sql_query('SELECT new_status status,notes,created_at FROM complaint_history WHERE complaint_id=? ORDER BY id',con,params=(r['id'],))
                        resolutions=pd.read_sql_query('SELECT resolution_notes,resolved_at FROM resolution_attempts WHERE complaint_id=? ORDER BY id',con,params=(r['id'],))
                    st.caption('Complaint history');show_table(history,hide_index=True,width='stretch')
                    if not resolutions.empty:
                        st.caption('Resolution history');show_table(resolutions,hide_index=True,width='stretch')
                    if r['status']=='Resolved':
                        st.write('Resolved; waiting for the student to verify. Administrative override requires a reason.')
                        why=st.text_input('Administrative reason',key=f'adminwhy_{r["id"]}')
                        if st.button('Verify administratively',key=f'adminverify_{r["id"]}'):
                            try: complaints.transition_complaint(user,r['id'],'Verified',why); st.rerun()
                            except Exception as e: st.error(str(e))
        else: st.info('No complaints yet. Student reports will appear here for assignment and follow-up.')
    elif page=='Cleaner Management':
        with st.form('new_cleaner',clear_on_submit=False):
            st.subheader('Create cleaner account')
            st.caption('Required fields are marked *. The cleaner must change their initial password on first login.')
            a,b=st.columns(2);name=a.text_input('Full name *');eid=b.text_input('Employee / Staff ID *')
            a,b=st.columns(2);uname=a.text_input('Username *');password=b.text_input('Initial password *',type='password',help='At least 8 characters.')
            a,b=st.columns(2);phone=a.text_input('Phone (optional)');zone=b.selectbox('Final assigned campus zone',get_campus_locations(include_unassigned=True))
            submit=st.form_submit_button('Create cleaner',type='primary',width='stretch')
        if submit:
            try:
                auth.create_cleaner(name,eid,uname,password,zone,phone,actor=user)
                st.success('Cleaner account created. Your administrator session remains active.')
            except (ValueError,PermissionError,sqlite3.IntegrityError) as error: st.error(str(error))
        with connect() as con: people=con.execute("SELECT u.id,u.full_name,u.username,u.active,p.employee_id,p.assigned_zone FROM users u JOIN cleaner_profiles p ON p.user_id=u.id ORDER BY u.full_name").fetchall()
        for p in people:
            col1,col2=st.columns([4,1]); col1.markdown(f"<div class='ww-card'><b>{html.escape(p['full_name'])}</b><br><small>{html.escape(p['employee_id'])} · {html.escape(p['assigned_zone'])} · {'Active' if p['active'] else 'Inactive'}</small></div>",unsafe_allow_html=True)
            if col2.button('Deactivate' if p['active'] else 'Activate',key=f"active_{p['id']}"):
                with connect() as con: con.execute('UPDATE users SET active=? WHERE id=?',(0 if p['active'] else 1,p['id'])); log_audit(con,user['id'],'changed cleaner active status','user',p['id'])
                st.rerun()
            if p['active']:
                zones=get_campus_locations(include_unassigned=True)
                if p['assigned_zone'] not in zones: zones.append(p['assigned_zone'])
                with st.form(f'zone_assignment_{p["id"]}'):
                    selected_zone=st.selectbox(f"Final zone for {p['full_name']}",zones,index=zones.index(p['assigned_zone']) if p['assigned_zone'] in zones else 0)
                    save_zone=st.form_submit_button('Save cleaner zone')
                if save_zone:
                    try: auth.assign_cleaner_zone(user,p['id'],selected_zone); st.success('Cleaner zone assignment updated.'); st.rerun()
                    except Exception as exc: st.error(str(exc))
    elif page=='Bin Management':
        show_table(bins[['bin_code','name','location','zone','latitude','longitude','capacity_litres','waste_category','fill_percentage','data_source']],hide_index=True,width='stretch')
        if not bins.empty:
            selected_bin=st.selectbox('Select a bin to edit or deactivate',[dict(r) for _,r in bins.iterrows()],format_func=lambda x:f"{x['bin_code']} · {x['location']}")
            with st.form('edit_bin'):
                edit_name=st.text_input('Bin name',value=selected_bin['name']); edit_location=st.text_input('Campus location',value=selected_bin['location']); edit_zone=st.text_input('Zone',value=selected_bin['zone']); edit_lat=st.number_input('Latitude',value=float(selected_bin['latitude']),format='%.6f'); edit_lon=st.number_input('Longitude',value=float(selected_bin['longitude']),format='%.6f'); edit_capacity=st.number_input('Capacity (litres)',min_value=0.0,value=float(selected_bin['capacity_litres'] or 0)); edit_category=st.selectbox('Waste category',['General waste','Wet waste','Dry waste','Recyclable waste','E-waste'],index=['General waste','Wet waste','Dry waste','Recyclable waste','E-waste'].index(selected_bin['waste_category']) if selected_bin['waste_category'] in ['General waste','Wet waste','Dry waste','Recyclable waste','E-waste'] else 0); edit_fill=st.slider('Fill level (%)',0,100,int(selected_bin['fill_percentage'])); save_bin=st.form_submit_button('Save bin changes')
            if save_bin:
                try:
                    with connect() as con:
                        con.execute('UPDATE bins SET name=?,location=?,zone=?,latitude=?,longitude=?,capacity_litres=?,waste_category=?,fill_percentage=?,data_source=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(edit_name,edit_location,edit_zone,edit_lat,edit_lon,edit_capacity or None,edit_category,edit_fill,'Manual observation',selected_bin['id']))
                        log_audit(con,user['id'],'edited bin','bin',selected_bin['bin_code'])
                    st.success('Bin updated.'); st.rerun()
                except Exception as e: st.error(str(e))
            if st.button('Deactivate selected bin',key='deactivate_bin'):
                with connect() as con:
                    con.execute('UPDATE bins SET active=0,updated_at=CURRENT_TIMESTAMP WHERE id=?',(selected_bin['id'],)); log_audit(con,user['id'],'deactivated bin','bin',selected_bin['bin_code'])
                st.success('Bin deactivated.'); st.rerun()
        with st.form('add_bin'):
            st.subheader('Add campus bin'); code=st.text_input('Unique bin ID'); name=st.text_input('Bin name'); loc=st.text_input('Campus location'); zone=st.text_input('Zone',value='Campus'); lat=st.number_input('Latitude',value=12.9235,format='%.6f'); lon=st.number_input('Longitude',value=77.4985,format='%.6f'); cap=st.number_input('Capacity (litres)',min_value=0.0,value=0.0); cat=st.selectbox('Waste category',['General waste','Wet waste','Dry waste','Recyclable waste','E-waste']); fill=st.slider('Illustrative fill (%)',0,100,0); submit=st.form_submit_button('Add bin')
        if submit:
            try:
                with connect() as con: con.execute("INSERT INTO bins(bin_code,name,location,zone,latitude,longitude,capacity_litres,waste_category,fill_percentage,data_source) VALUES(?,?,?,?,?,?,?,?,?,'Manual observation')",(code,name,loc,zone,lat,lon,cap or None,cat,fill)); log_audit(con,user['id'],'added bin','bin',code)
                st.success('Bin added.'); st.rerun()
            except Exception as e: st.error(str(e))
    elif page=='Collection Planning':
        plan=[]
        for _,b in bins.iterrows():
            related=[r for r in rows if (r['custom_location'] or r['location'])==b.location and r['status'] not in ('Verified',)]
            high=any(r['priority'] in ('High','Critical') for r in related); age=max([(datetime.now()-datetime.fromisoformat(r['created_at'])).total_seconds()/3600 for r in related],default=0); overdue=any(r['deadline'] and datetime.now()>datetime.fromisoformat(r['deadline']) for r in related)
            score,reason=complaints.collection_score(float(b.fill_percentage),len(related),'High' if high else 'Medium',age,overdue)
            if score or related: plan.append({'Priority score':score,'Location':b.location,'Fill (%)':b.fill_percentage,'Unresolved complaints':len(related),'Reason':reason,'Action':'Immediate collection' if b.fill_percentage>=80 or overdue else ('Inspect and schedule' if related else 'Routine monitoring')})
        if plan: show_table(pd.DataFrame(plan).sort_values('Priority score',ascending=False),hide_index=True,width='stretch')
        else: st.info('No urgent collection action. All listed bin readings are illustrative.')
        st.caption('Transparent deterministic ranking; this does not optimize vehicle routes.')
    elif page=='Analytics':
        if rows:
            render_complaint_analytics(rows,'Daily campus reports')
            df=pd.DataFrame(rows); a,b=st.columns(2)
            with a: show_chart(px.histogram(df,x='location',color='status',title='Complaints by location and status',template='plotly_dark'),width='stretch')
            with b: show_chart(px.histogram(df,x='category',title='Reports by issue category',template='plotly_dark'),width='stretch')
            resolved=[r for r in rows if r['status'] in ('Resolved','Verified')]
            st.metric('Resolved / verified',len(resolved)); st.metric('Student verification rate',sum(r['status']=='Verified' for r in rows)/max(len(resolved),1))
        else: st.info('Analytics will appear as real complaint data is collected.')
        with connect() as con: show_table(pd.read_sql_query("SELECT u.full_name,p.assigned_zone,COUNT(c.id) assigned,SUM(CASE WHEN c.status IN ('Resolved','Verified') THEN 1 ELSE 0 END) completed FROM users u JOIN cleaner_profiles p ON p.user_id=u.id LEFT JOIN complaints c ON c.current_cleaner_id=u.id GROUP BY u.id",con),hide_index=True,width='stretch')
    elif page=='Reports': render_reports(user)
    elif page=='Announcements': render_announcements(user)
    elif page=='Profile': render_profile(user)

def render_waste_guide():
    st.caption('Follow actual campus bin labels and designated disposal arrangements. These categories do not prescribe bin colors.')
    items=[('Wet / biodegradable','Food scraps, fruit and vegetable peels, tea leaves','Designated wet-waste bin','Keep packaging and plastics out.','compost'),
           ('Dry recyclables','Clean paper, cardboard, empty bottles, metal cans','Designated dry / recyclable bin','Empty containers; keep paper dry.','recycling'),
           ('E-waste & batteries','Devices, cables, chargers, loose batteries','Designated collection point','Keep separate from ordinary bins. Ask campus staff where to deposit them.','memory'),
           ('Sanitary / hazardous','Sanitary items, contaminated materials, chemical containers','Designated disposal arrangements','Do not mix into ordinary recycling. Follow campus handling instructions.','health_and_safety')]
    for offset in range(0,4,2):
        columns=st.columns(2)
        for col,(title,examples,target,instruction,icon) in zip(columns,items[offset:offset+2]):
            with col:
                st.markdown(f'<article class="ww-card ww-guide"><div class="ww-guide-icon">{["&#127811;","&#9851;","&#128268;","&#9888;"][items.index((title,examples,target,instruction,icon))]}</div><h3>{title}</h3><p>{examples}</p><div class="ww-guide-arrow">&darr;</div><strong>{target}</strong><p>{instruction}</p></article>',unsafe_allow_html=True)


user=get_user()
if user and not auth.session_is_valid(user):
    st.session_state.clear()
    st.info('Your session ended. Please log in again.')
    user=None
if not user:
    show_auth()
else:
    role_labels={'STUDENT':'Student','CLEANER':'Cleaning Staff','AUTHORITY':'College Administrator'}
    st.sidebar.markdown('<div class="ww-sidebar-brand">Campus WasteWise</div>',unsafe_allow_html=True)
    st.sidebar.markdown(f'<div class="ww-identity"><strong>{html.escape(user["full_name"])}</strong><br><small>{role_labels[user["role"]]}</small></div>',unsafe_allow_html=True)
    if user.get('must_change_password'):
        st.title('Change your initial password')
        with st.form('change_password'):
            p1=st.text_input('New password',type='password'); p2=st.text_input('Confirm password',type='password'); submit=st.form_submit_button('Update password')
        if submit:
            try:
                if p1!=p2: raise ValueError('Passwords do not match.')
                auth.set_password(user['id'],p1); st.session_state.user['must_change_password']=0; st.success('Password updated.'); st.rerun()
            except Exception as e: st.error(str(e))
    else:
        if user['role']=='STUDENT': student_dashboard(user)
        elif user['role']=='CLEANER': cleaner_dashboard(user)
        elif user['role']=='AUTHORITY': authority_dashboard(user)
    st.sidebar.divider()
    st.sidebar.caption('Illustrative bins / simulated monitoring')
    if st.sidebar.button('Log out',icon=':material/logout:',width='stretch'):
        st.session_state.clear(); st.rerun()
