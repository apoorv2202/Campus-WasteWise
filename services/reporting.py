"""Safe, genuine XLSX reports using explicitly selected, non-credential columns."""
from datetime import datetime, timezone
from io import BytesIO
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

BIN_COLUMNS = ['bin_code','name','location','zone','waste_category','capacity_litres','fill_percentage','data_source','active','updated_at']
COMPLAINT_COLUMNS = ['complaint_code','location','custom_location','category','priority','status','cleaner_name','deadline','created_at','description']
NAMES = {'bin_code':'Bin ID','name':'Bin name','fill_percentage':'Fill (%)','capacity_litres':'Capacity (litres)',
         'complaint_code':'Complaint ID','cleaner_name':'Assigned cleaner','created_at':'Reported at','updated_at':'Updated at'}


def export_frame(frame, kind):
    columns=BIN_COLUMNS if kind=='bins' else COMPLAINT_COLUMNS
    frame=frame.reindex(columns=columns).copy()
    if 'cleaner_name' in frame: frame['cleaner_name']=frame['cleaner_name'].fillna('Unassigned')
    return frame.rename(columns={c:NAMES.get(c,c.replace('_',' ').capitalize()) for c in columns})


def excel_report(frame, kind, filters, generated_at=None):
    if kind not in ('bins','complaints'): raise ValueError('Choose a bin or complaint report.')
    if frame.empty: raise ValueError('No records match these report filters.')
    frame=export_frame(frame,kind)
    now=generated_at or datetime.now(timezone.utc)
    wb=Workbook(); ws=wb.active; ws.title='Bin Report' if kind=='bins' else 'Complaint Report'
    ws.append([ws.title]); ws.append(['Exported at (UTC)',now.astimezone(timezone.utc).isoformat(timespec='seconds')])
    ws.append(['Selected filters',filters])
    ws.append(['Source note','Workbook dates use UTC. Bin locations and generated sensor values are illustrative / simulated; CSV telemetry is independent of database bin readings.'])
    ws.append(list(frame.columns))
    date_columns={i for i,c in enumerate(frame.columns) if c in ('Reported at','Updated at','Deadline')}
    for values in frame.itertuples(index=False,name=None):
        row=[]
        for i,value in enumerate(values):
            if pd.isna(value): value=None
            if i in date_columns and value:
                parsed=pd.to_datetime(value,errors='coerce',utc=True)
                value=None if pd.isna(parsed) else parsed.tz_convert(None).to_pydatetime()
            row.append(value)
        ws.append(row)
    # Force every string to a text cell, including leading '=', '+', '-', '@', or whitespace.
    for row in ws:
        for cell in row:
            if isinstance(cell.value,str): cell.data_type='s'
            if isinstance(cell.value,datetime): cell.number_format='dd mmm yyyy hh:mm'
            cell.alignment=Alignment(vertical='top',wrap_text=True)
    for row_number in (1,5):
        for cell in ws[row_number]:
            cell.fill=PatternFill('solid',fgColor='145C3B');cell.font=Font(color='FFFFFF',bold=True)
    for i,column in enumerate(frame.columns,1):
        ws.column_dimensions[get_column_letter(i)].width=50 if column=='Description' else (26 if 'at' in column or column=='Deadline' else 24)
    ws.freeze_panes='A6'; ws.auto_filter.ref=f'A5:{get_column_letter(len(frame.columns))}{ws.max_row}'
    ws.row_dimensions[4].height=45
    buffer=BytesIO();wb.save(buffer);return buffer.getvalue()
