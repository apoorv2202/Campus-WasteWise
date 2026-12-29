"""Shared product UI for native tables, charts, announcements, and Excel reports."""
import html
import json
from collections import Counter
from datetime import datetime, timedelta
import pandas as pd
import streamlit as st
from services import announcements
from services.database import connect
from services.reporting import excel_report, NAMES
from services.analytics import count_tick_step

STATUS_COLORS={'Normal':'#69e6a4','Moderate':'#f6c463','Critical':'#ff8585',
    'High':'#ffab80','Medium':'#f6c463','Low':'#69e6a4','Reported':'#69e6a4',
    'Assigned':'#8cc9ff','Accepted':'#8cc9ff','In Progress':'#f6c463','Resolved':'#c6adff',
    'Verified':'#69e6a4','Reopened':'#ff8585','Urgent':'#ff8585','Important':'#f6c463'}


def show_table(frame, **kwargs):
    frame=pd.DataFrame(frame).copy()
    if frame.empty:
        st.info('No records match this view. Adjust filters or add records using the page actions.')
        return
    config={}
    for col in frame:
        if col in ('cleaner_name','Cleaner','Assigned cleaner'):
            frame[col]=frame[col].fillna('Unassigned').replace('', 'Unassigned')
        if col in ('created_at','updated_at','recorded_at','deadline','Reported at','Deadline','Timestamp','publish_at','expires_at'):
            frame[col]=pd.to_datetime(frame[col],format='mixed',errors='coerce',utc=True).dt.tz_convert('Asia/Kolkata').dt.tz_localize(None)
            config[col]=st.column_config.DatetimeColumn(format='DD MMM YYYY, HH:mm',width='medium',help='Asia/Kolkata (IST)')
        elif frame[col].dtype=='object': frame[col]=frame[col].fillna('—')
        label=NAMES.get(col,col.replace('_',' ').capitalize() if col.islower() or '_' in col else col)
        if col in config: config[col]['label']=label
        else: config[col]=st.column_config.Column(label,width='large' if col in ('description','Description','Reason') else ('small' if col.lower() in ('id','priority','status','active','assigned','completed') else 'medium'))
    def badge(value):
        color=STATUS_COLORS.get(str(value))
        return f'color:{color};background-color:#173c2a;font-weight:700' if color else ''
    styled=frame.style.format(na_rep='—')
    for column in frame:
        if column.lower() in ('status','priority','dashboard status'): styled=styled.map(badge,subset=[column])
    st.dataframe(styled,column_config=config,**kwargs)


def show_chart(figure, **kwargs):
    figure.update_layout(paper_bgcolor='#0d1914',plot_bgcolor='#0d1914',font_color='#d9eee1',
        hoverlabel={'bgcolor':'#173c2a','font_color':'#edf8f1'},
        legend={'orientation':'h','yanchor':'top','y':-.3,'x':0},
        margin={'l':45,'r':40,'t':75,'b':115},autosize=True,
        title={'font':{'size':14},'x':.03},modebar={'orientation':'v'})
    figure.update_xaxes(automargin=True);figure.update_yaxes(automargin=True)
    if any(trace.type=='indicator' for trace in figure.data): figure.update_layout(margin={'l':35,'r':35,'t':75,'b':25})
    histograms=[trace for trace in figure.data if trace.type=='histogram']
    if histograms:
        counts=Counter(value for trace in histograms if trace.x is not None for value in trace.x)
        figure.update_yaxes(dtick=count_tick_step(max(counts.values(),default=0)),tickformat=',d',rangemode='tozero')
    st.plotly_chart(figure,**kwargs)


def announcement_card(row, preview=False):
    colors={'Normal':'#69e6a4','Important':'#f6c463','Urgent':'#ff8585'}
    st.markdown(f'<article class="ww-card ww-announcement"><span class="ww-status" style="color:{colors[row["priority"]]}">{html.escape(row["priority"])}</span>'
        f'<h3>{html.escape(row["title"])}</h3><p style="white-space:pre-wrap">{html.escape(row["message"])}</p>'
        f'<small>{"Preview · " if preview else ""}{html.escape(row.get("author_name",""))} · {announcements.local_display(row.get("publish_at"))}</small></article>',unsafe_allow_html=True)


@st.fragment(run_every='60s')
def render_announcements(user):
    st.caption('In-app announcements · All times Asia/Kolkata (IST). This feed refreshes every 60 seconds.')
    st.button('Refresh announcements',icon=':material/refresh:',key='refresh_announcements')
    priority=st.selectbox('Announcement priority',['All',*announcements.PRIORITIES],key='announcement_filter')
    rows=announcements.list_announcements(user,priority=None if priority=='All' else priority)
    if not rows: st.info('No published announcements match this view. Check back later or refresh the feed.')
    for row in rows: announcement_card(row)
    if user['role']!='AUTHORITY': return
    st.divider();st.subheader('Manage announcements')
    records=announcements.list_announcements(user,manage=True)
    options={r['id']:r for r in records}
    selected=st.selectbox('Edit announcement',[None,*options],format_func=lambda value:'New announcement' if value is None else f'{options[value]["title"]} · {options[value]["state"]}')
    old=options.get(selected,{})
    if old: st.caption(f'State: {old["state"]} · Author: {old["author_name"]}')
    if old.get('state')!='Archived':
        local_now=datetime.now(announcements.IST)
        pub=datetime.fromisoformat(old['publish_at']).astimezone(announcements.IST) if old.get('publish_at') else local_now+timedelta(hours=1)
        expiry=datetime.fromisoformat(old['expires_at']).astimezone(announcements.IST) if old.get('expires_at') else pub+timedelta(days=7)
        mode_index=2 if old.get('state')=='Scheduled' else (1 if old.get('state')=='Published' else 0)
        with st.form(f'announcement_editor_{selected}'):
            title=st.text_input('Announcement title *',value=old.get('title',''),max_chars=160)
            message=st.text_area('Announcement message *',value=old.get('message',''),height=140,max_chars=10000)
            priority=st.selectbox('Priority',announcements.PRIORITIES,index=announcements.PRIORITIES.index(old.get('priority','Normal')))
            mode=st.selectbox('Publication',['Draft','Publish immediately','Schedule'],index=mode_index)
            st.caption('Schedule fields apply only to Schedule. Expiry fields apply only when Enable expiry is selected.')
            a,b=st.columns(2);pub_date=a.date_input('Publication date (IST)',value=pub.date());pub_time=b.time_input('Publication time (IST)',value=pub.time().replace(tzinfo=None),step=60)
            expires=st.checkbox('Enable expiry',value=bool(old.get('expires_at')))
            a,b=st.columns(2);exp_date=a.date_input('Expiry date (IST)',value=expiry.date());exp_time=b.time_input('Expiry time (IST)',value=expiry.time().replace(tzinfo=None),step=60)
            a,b=st.columns(2);preview=a.form_submit_button('Preview announcement');save=b.form_submit_button('Save announcement',type='primary')
        publication=datetime.combine(pub_date,pub_time,tzinfo=announcements.IST) if mode=='Schedule' else (datetime.fromisoformat(old['publish_at']) if old.get('state')=='Published' and mode=='Publish immediately' else None)
        expiration=datetime.combine(exp_date,exp_time,tzinfo=announcements.IST) if expires else None
        if preview:
            announcement_card({'title':title,'message':message,'priority':priority,'author_name':user['full_name'],'publish_at':announcements.timestamp(publication or announcements.utc_now())},True)
        if save:
            try:
                announcements.save_announcement(user,title,message,priority,publish=mode!='Draft',publish_at=publication,expires_at=expiration,announcement_id=selected)
                st.success('Announcement saved.');st.rerun()
            except (ValueError,PermissionError) as error: st.error(str(error))
    if old and old['state']!='Archived':
        cancel=old['state']=='Scheduled'
        if st.button('Cancel scheduled announcement' if cancel else 'Archive announcement',key=f'archive_{selected}'):
            try:
                announcements.archive_announcement(user,selected,cancel=cancel);st.rerun()
            except (ValueError,PermissionError) as error: st.error(str(error))
    if records:
        show_table(pd.DataFrame(records)[['title','priority','state','publish_at','expires_at','author_name']],hide_index=True,width='stretch')


def render_reports(user):
    from services.authentication import require_role
    require_role(user,'AUTHORITY')
    with connect() as con:
        bins=pd.read_sql_query('SELECT * FROM bins',con)
        reports=pd.read_sql_query('SELECT c.*,u.full_name cleaner_name FROM complaints c LEFT JOIN users u ON u.id=c.current_cleaner_id',con)
    a,b=st.columns(2,gap='large')
    with a, st.container(border=True):
        st.subheader('Bin Report')
        st.write('Campus bins, locations, categories, fill levels, and data sources. Coordinates and simulated values are illustrative.')
        zones=st.multiselect('Bin zones',sorted(bins.zone.dropna().unique()),default=sorted(bins.zone.dropna().unique()))
        statuses=st.multiselect('Bin status',['Normal','Moderate','Critical'],default=['Normal','Moderate','Critical'])
        include_inactive=st.checkbox('Include inactive bins')
        from services.complaint_service import status_for_fill
        selected=bins[bins.zone.isin(zones)&bins.fill_percentage.map(status_for_fill).isin(statuses)]
        if not include_inactive: selected=selected[selected.active.eq(1)]
        filters=json.dumps({'zones':zones,'status':statuses,'include_inactive':include_inactive})
        st.caption(f'{len(selected)} bin(s) match these filters. CSV sensor telemetry is a separate source.')
        if selected.empty: st.info('No bins match the selected filters.')
        else: st.download_button('Download Excel (.xlsx)',excel_report(selected,'bins',filters),'campus_bin_report.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='bin_excel',width='stretch')
    with b, st.container(border=True):
        st.subheader('Complaint Report')
        st.write('Complaint history, locations, priorities, assignments, deadlines, and descriptions. Account credentials are excluded.')
        status_options=['Reported','Assigned','Accepted','In Progress','Resolved','Verified','Reopened']
        statuses=st.multiselect('Complaint status',status_options,default=status_options)
        priorities=st.multiselect('Complaint priority',['Low','Medium','High','Critical'],default=['Low','Medium','High','Critical'])
        dates=pd.to_datetime(reports.created_at,errors='coerce',utc=True).dt.tz_convert('Asia/Kolkata').dt.date
        today=datetime.now(announcements.IST).date()
        valid_dates=dates.dropna()
        period=st.date_input('Reported date range (IST)',value=(valid_dates.min() if not valid_dates.empty else today,today))
        selected=reports[reports.status.isin(statuses)&reports.priority.isin(priorities)]
        if len(period)!=2: st.info('Choose a start and end date.');return
        selected=selected[dates.loc[selected.index].between(period[0],period[1])]
        filters=json.dumps({'status':statuses,'priority':priorities,'date_range_IST':[str(d) for d in period]})
        st.caption(f'{len(selected)} complaint(s) match these filters. Export time is included in the workbook.')
        if selected.empty: st.info('No complaints match the selected filters.')
        else: st.download_button('Download Excel (.xlsx)',excel_report(selected,'complaints',filters),'campus_complaints.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='complaint_excel',width='stretch')
