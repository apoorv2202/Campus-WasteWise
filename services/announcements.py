"""In-app announcements. UTC storage, timestamp-based visibility, no delivery jobs."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from services.database import connect, log_audit
from services.authentication import require_role

IST = ZoneInfo('Asia/Kolkata')
PRIORITIES = ('Normal', 'Important', 'Urgent')


def utc_now():
    return datetime.now(timezone.utc)


def timestamp(value):
    if value is None: return None
    if isinstance(value, str): value = datetime.fromisoformat(value)
    if value.tzinfo is None: raise ValueError('Scheduling timestamps must include a timezone.')
    return value.astimezone(timezone.utc).isoformat(timespec='seconds')


def local_display(value):
    return datetime.fromisoformat(value).astimezone(IST).strftime('%d %b %Y, %I:%M %p IST') if value else 'Not set'


def state(row, now=None):
    now = timestamp(now or utc_now())
    if row['lifecycle'] == 'Archived': return 'Archived'
    if row['lifecycle'] == 'Draft': return 'Draft'
    if row['expires_at'] and row['expires_at'] <= now: return 'Expired'
    return 'Scheduled' if row['publish_at'] > now else 'Published'


def list_announcements(user, *, manage=False, priority=None, now=None, path=None):
    require_role(user, 'AUTHORITY' if manage else 'STUDENT', *(() if manage else ('CLEANER','AUTHORITY')), path=path)
    moment = timestamp(now or utc_now())
    with connect(path) as con:
        query = 'SELECT a.*,u.full_name author_name FROM announcements a JOIN users u ON u.id=a.author_id'
        where, args = [], []
        if not manage:
            where.append("a.lifecycle='Live' AND a.publish_at<=? AND (a.expires_at IS NULL OR a.expires_at>?)")
            args.extend([moment, moment])
        if priority:
            if priority not in PRIORITIES: raise ValueError('Choose a valid announcement priority.')
            where.append('a.priority=?'); args.append(priority)
        if where: query += ' WHERE ' + ' AND '.join(where)
        query += " ORDER BY CASE a.priority WHEN 'Urgent' THEN 0 WHEN 'Important' THEN 1 ELSE 2 END,a.publish_at DESC,a.id DESC"
        rows = [dict(r) for r in con.execute(query,args)]
    for row in rows: row['state'] = state(row, now or datetime.fromisoformat(moment))
    return rows


def save_announcement(user, title, message, priority='Normal', *, publish=False,
                      publish_at=None, expires_at=None, announcement_id=None, now=None, path=None):
    require_role(user,'AUTHORITY',path=path)
    moment = timestamp(now or utc_now())
    title, message = title.strip(), message.strip()
    if not title or not message: raise ValueError('Title and message are required.')
    if len(title)>160 or len(message)>10000: raise ValueError('Use at most 160 characters for the title and 10,000 for the message.')
    if priority not in PRIORITIES: raise ValueError('Choose Normal, Important, or Urgent priority.')
    publication = timestamp(publish_at) if publish_at else (moment if publish else None)
    expiry = timestamp(expires_at)
    with connect(path) as con:
        old = con.execute('SELECT * FROM announcements WHERE id=?',(announcement_id,)).fetchone() if announcement_id else None
        if announcement_id and not old: raise ValueError('Announcement not found.')
        if old and old['lifecycle']=='Archived': raise ValueError('Archived announcements cannot be edited.')
        # A past publication is allowed only when preserving an already published item's date.
        if publish and publication < moment and (not old or old['publish_at'] != publication):
            raise ValueError('Choose a future publication time or publish immediately.')
        if expiry and (expiry <= moment or expiry <= (publication or moment)):
            raise ValueError('Expiry must be after publication and after the current time.')
        lifecycle = 'Live' if publish else 'Draft'
        if old:
            con.execute('UPDATE announcements SET title=?,message=?,priority=?,lifecycle=?,publish_at=?,expires_at=?,updated_at=? WHERE id=?',
                        (title,message,priority,lifecycle,publication,expiry,moment,announcement_id))
        else:
            announcement_id=con.execute('INSERT INTO announcements(author_id,title,message,priority,lifecycle,publish_at,expires_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (user['id'],title,message,priority,lifecycle,publication,expiry,moment,moment)).lastrowid
        log_audit(con,user['id'],'saved announcement','announcement',announcement_id,lifecycle)
    return announcement_id


def archive_announcement(user, announcement_id, *, cancel=False, now=None, path=None):
    require_role(user,'AUTHORITY',path=path)
    with connect(path) as con:
        row=con.execute('SELECT * FROM announcements WHERE id=?',(announcement_id,)).fetchone()
        if not row: raise ValueError('Announcement not found.')
        current=state(row,now)
        if cancel and current != 'Scheduled': raise ValueError('Only scheduled announcements can be cancelled.')
        # Cancellation archives the schedule, retaining an audit trail and preventing publication.
        con.execute("UPDATE announcements SET lifecycle='Archived',updated_at=? WHERE id=?",(timestamp(now or utc_now()),announcement_id))
        log_audit(con,user['id'],'cancelled announcement' if cancel else 'archived announcement','announcement',announcement_id)
