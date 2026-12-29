"""Display-only cleanup and aggregation; stored readings are never rewritten."""
from pathlib import Path
from math import ceil
import pandas as pd
from python_simulation.config import CSV_FILE


def count_tick_step(maximum):
    return max(1,ceil(maximum/6))


def load_telemetry(path=CSV_FILE):
    columns=['Timestamp','Distance','FillPercent','Status','Alert']
    try:
        data=pd.read_csv(Path(path))
        if not set(columns).issubset(data): return pd.DataFrame(columns=columns)
        def parse_time(value):
            parsed=pd.to_datetime(value,errors='coerce')
            if pd.isna(parsed): return pd.NaT
            if parsed.tzinfo is None: parsed=parsed.tz_localize('Asia/Kolkata')
            return parsed.tz_convert('UTC')
        data['Timestamp']=pd.to_datetime(data['Timestamp'].map(parse_time),utc=True).dt.tz_convert('Asia/Kolkata').dt.tz_localize(None)
        for name in ('Distance','FillPercent'): data[name]=pd.to_numeric(data[name],errors='coerce')
        data=data.dropna(subset=['Timestamp','Distance','FillPercent'])
        data=data[data['Distance'].ge(0) & data['Distance'].lt(float('inf')) & data['FillPercent'].between(0,100)]
        return data.sort_values('Timestamp',kind='stable').reset_index(drop=True)
    except (OSError,ValueError,pd.errors.ParserError): return pd.DataFrame(columns=columns)


def daily_complaints(rows):
    if not rows: return pd.DataFrame(columns=['Day','Status','Reports'])
    data=pd.DataFrame([{'Day':r.get('created_at'),'Status':r.get('status') or 'Reported'} for r in rows])
    data['Day']=pd.to_datetime(data['Day'],format='mixed',utc=True,errors='coerce').dt.tz_convert('Asia/Kolkata').dt.date
    return data.dropna(subset=['Day']).groupby(['Day','Status'],as_index=False).size().rename(columns={'size':'Reports'})
