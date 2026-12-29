from __future__ import annotations
from datetime import datetime, timedelta
from pathlib import Path
from services.database import connect, log_audit, record_complaint_update, record_role_update
from services.authentication import require_role

ISSUES = ['Overflowing dustbin','Waste outside dustbin','Incorrect waste segregation','Damaged dustbin','Missing dustbin','Uncollected waste','Other']
LOCATIONS = ['Hostel A','Hostel B','Hostel C','College Canteen','Academic Block','Central Library','Sports Complex','Main Entrance','Other']
TRANSITIONS = {
 'Reported': {'Assigned'}, 'Assigned': {'Accepted','Reopened'}, 'Accepted': {'In Progress'},
 'In Progress': {'Resolved'}, 'Resolved': {'Verified','Reopened'}, 'Reopened': {'Assigned'}, 'Verified': set()
}

def initial_priority(category: str, description: str) -> str:
    text=f'{category} {description}'.lower()
    if 'overflow' in text or 'outside dustbin' in text: return 'High'
    if 'missing' in text or 'damaged' in text: return 'Medium'
    return 'Medium'

def status_for_fill(fill: float) -> str:
    return 'Critical' if fill >= 80 else ('Moderate' if fill >= 50 else 'Normal')

def create_complaint(student: dict, location: str, category: str, description: str,
                     custom_location: str | None = None, bin_id: int | None = None,
                     attachment_path: str | None = None, path=None,
                     submission_key: str | None = None) -> str:
    require_role(student,'STUDENT',path=path)
    if category not in ISSUES: raise ValueError('Choose a valid issue category.')
    if location == 'Other' and not (custom_location or '').strip(): raise ValueError('Enter the custom location.')
    if not description.strip(): raise ValueError('Describe the problem.')
    with connect(path) as con:
        known_locations=set(LOCATIONS)
        known_locations.update(r[0] for r in con.execute("SELECT DISTINCT location FROM bins WHERE active=1 AND trim(location)<>''"))
        known_locations.update(r[0] for r in con.execute("SELECT DISTINCT location FROM complaints WHERE trim(location)<>''"))
    if location not in known_locations: raise ValueError('Choose a valid campus location.')
    if submission_key:
        with connect(path) as con:
            existing=con.execute('SELECT complaint_code,student_id FROM complaints WHERE submission_key=?',(submission_key,)).fetchone()
        if existing:
            if existing['student_id']!=student['id']: raise PermissionError('This submission key is not available.')
            return existing['complaint_code']
    now=datetime.now()
    try:
      with connect(path) as con:
        code=f"CW-{now:%Y}-{(con.execute('SELECT COUNT(*) FROM complaints WHERE strftime(\"%Y\",created_at)=?',(now.strftime('%Y'),)).fetchone()[0]+1):04d}"
        cur=con.execute("""INSERT INTO complaints(complaint_code,student_id,location,custom_location,bin_id,category,description,priority,status,submission_key)
          VALUES(?,?,?,?,?,?,?,?,'Reported',?)""",
          (code,student['id'],location,custom_location.strip() if custom_location else None,bin_id,category,description.strip(),initial_priority(category,description),submission_key))
        cid=cur.lastrowid
        if attachment_path:
            con.execute("INSERT INTO complaint_attachments(complaint_id,uploaded_by,file_path,attachment_type) VALUES(?,?,?,'complaint')",(cid,student['id'],attachment_path))
        con.execute("INSERT INTO complaint_history(complaint_id,previous_status,new_status,changed_by,notes) VALUES(?,NULL,'Reported',?,'Complaint submitted')",(cid,student['id']))
        record_role_update(con,'AUTHORITY','New campus waste report',f'{code}: {category} at {custom_location or location}',cid)
        log_audit(con,student['id'],'submitted complaint','complaint',cid,code)
        return code
    except Exception as exc:
        # A parallel Streamlit rerun can race past the initial lookup. The
        # unique index is the final exactly-once guard for that case.
        if submission_key:
            with connect(path) as con:
                existing=con.execute('SELECT complaint_code,student_id FROM complaints WHERE submission_key=?',(submission_key,)).fetchone()
            if existing and existing['student_id']==student['id']:
                return existing['complaint_code']
        raise exc

def get_complaints(user: dict, path=None):
    require_role(user,'STUDENT','CLEANER','AUTHORITY',path=path)
    with connect(path) as con:
        if user['role']=='STUDENT':
            rows=con.execute("""SELECT c.*,u.full_name cleaner_name FROM complaints c LEFT JOIN users u ON u.id=c.current_cleaner_id WHERE c.student_id=? ORDER BY c.created_at DESC""",(user['id'],)).fetchall()
        elif user['role']=='CLEANER':
            rows=con.execute("""SELECT c.*,NULL cleaner_name FROM complaints c WHERE c.current_cleaner_id=? ORDER BY CASE priority WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 ELSE 2 END,c.created_at""",(user['id'],)).fetchall()
        else:
            rows=con.execute("""SELECT c.*,u.full_name cleaner_name FROM complaints c LEFT JOIN users u ON u.id=c.current_cleaner_id ORDER BY c.created_at DESC""").fetchall()
        return [dict(r) for r in rows]

def assign_complaint(authority: dict, complaint_id: int, cleaner_id: int, deadline: str | None = None, reason: str | None = None, path=None):
    require_role(authority,'AUTHORITY',path=path)
    with connect(path) as con:
        complaint=con.execute('SELECT * FROM complaints WHERE id=?',(complaint_id,)).fetchone()
        cleaner=con.execute("SELECT * FROM users WHERE id=? AND role='CLEANER' AND active=1",(cleaner_id,)).fetchone()
        if not complaint or not cleaner: raise ValueError('Complaint or active cleaner not found.')
        if complaint['status'] not in ('Reported','Reopened','Assigned'): raise ValueError('This complaint cannot be assigned in its current state.')
        prev=complaint['status']; previous_cleaner=complaint['current_cleaner_id']
        if previous_cleaner and previous_cleaner != cleaner_id and not (reason or '').strip():
            raise ValueError('A reason is required when reassigning a task.')
        if previous_cleaner:
            con.execute("UPDATE assignments SET assignment_status='Reassigned' WHERE complaint_id=? AND assignment_status='Active'",(complaint_id,))
        con.execute("INSERT INTO assignments(complaint_id,cleaner_id,assigned_by,reassignment_reason) VALUES(?,?,?,?)",(complaint_id,cleaner_id,authority['id'],reason))
        con.execute("UPDATE complaints SET current_cleaner_id=?,status='Assigned',deadline=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(cleaner_id,deadline,complaint_id))
        con.execute("INSERT INTO complaint_history(complaint_id,previous_status,new_status,changed_by,notes) VALUES(?,?,?,?,?)",(complaint_id,prev,'Assigned',authority['id'],reason or 'Task assigned'))
        record_complaint_update(con,cleaner_id,'New cleaning task',f'{complaint["complaint_code"]} at {complaint["custom_location"] or complaint["location"]}',complaint_id)
        record_complaint_update(con,complaint['student_id'],'Cleaner assigned',f'A cleaner has been assigned to {complaint["complaint_code"]}.',complaint_id)
        log_audit(con,authority['id'],'assigned complaint','complaint',complaint_id,reason or '')

def transition_complaint(actor: dict, complaint_id: int, new_status: str, notes: str = '', attachment_path: str | None = None, path=None):
    allowed={'CLEANER': {'Accepted','In Progress','Resolved'}, 'STUDENT': {'Verified','Reopened'}, 'AUTHORITY': {'Assigned','Resolved','Reopened','Verified'}}
    require_role(actor,*allowed.keys(),path=path)
    if new_status not in allowed[actor['role']]: raise PermissionError('Your role cannot perform this status change.')
    if new_status in ('Resolved','Reopened') and not notes.strip(): raise ValueError('Add notes or a reason before continuing.')
    if actor['role']=='AUTHORITY' and new_status=='Verified' and not notes.strip(): raise ValueError('An administrative verification reason is required.')
    with connect(path) as con:
        c=con.execute('SELECT * FROM complaints WHERE id=?',(complaint_id,)).fetchone()
        if not c: raise ValueError('Complaint not found.')
        if actor['role']=='STUDENT' and c['student_id']!=actor['id']: raise PermissionError('You can change only your own complaint.')
        if actor['role']=='CLEANER' and c['current_cleaner_id']!=actor['id']: raise PermissionError('This task is not assigned to you.')
        if new_status not in TRANSITIONS.get(c['status'],set()): raise ValueError(f"Invalid status transition: {c['status']} → {new_status}.")
        if new_status=='Resolved' and actor['role']=='CLEANER':
            cur=con.execute('INSERT INTO resolution_attempts(complaint_id,cleaner_id,resolution_notes) VALUES(?,?,?)',(complaint_id,actor['id'],notes.strip()))
            if attachment_path:
                con.execute("INSERT INTO complaint_attachments(complaint_id,uploaded_by,file_path,attachment_type) VALUES(?,?,?,'resolution')",(complaint_id,actor['id'],attachment_path))
        con.execute('UPDATE complaints SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(new_status,complaint_id))
        con.execute('INSERT INTO complaint_history(complaint_id,previous_status,new_status,changed_by,notes) VALUES(?,?,?,?,?)',(complaint_id,c['status'],new_status,actor['id'],notes.strip() or None))
        log_audit(con,actor['id'],f'status changed to {new_status}','complaint',complaint_id,notes)
        if new_status in ('Accepted','In Progress','Resolved','Verified','Reopened'):
            record_complaint_update(con,c['student_id'],'Complaint update',f'{c["complaint_code"]} is now {new_status}. {notes}',complaint_id)
        if new_status=='Reopened':
            record_role_update(con,'AUTHORITY','Complaint reopened',f'{c["complaint_code"]} was reopened: {notes}',complaint_id)
        if new_status=='Resolved':
            record_role_update(con,'AUTHORITY','Complaint resolved',f'{c["complaint_code"]} is awaiting student verification.',complaint_id)
        if new_status=='Verified' and c['current_cleaner_id']:
            record_complaint_update(con,c['current_cleaner_id'],'Resolution verified',f'The student or authority verified {c["complaint_code"]}.',complaint_id)

def submit_feedback(student: dict, complaint_id: int, rating: int, feedback: str, verified: bool, path=None):
    require_role(student,'STUDENT',path=path)
    with connect(path) as con:
        c=con.execute('SELECT * FROM complaints WHERE id=?',(complaint_id,)).fetchone()
        if not c or c['student_id']!=student['id']: raise PermissionError('You can review only your own complaint.')
        if c['status']!='Resolved': raise ValueError('Only resolved complaints can be reviewed.')
        attempt=con.execute('SELECT * FROM resolution_attempts WHERE complaint_id=? ORDER BY id DESC LIMIT 1',(complaint_id,)).fetchone()
        if not attempt: raise ValueError('No cleaner resolution attempt was recorded.')
        result='Verified' if verified else 'Reopened'
        cur=con.execute('INSERT INTO resolution_feedback(resolution_attempt_id,student_id,rating,feedback,verification_result) VALUES(?,?,?,?,?)',(attempt['id'],student['id'],rating,feedback.strip(),result))
        new_status='Verified' if verified else 'Reopened'
        con.execute('UPDATE complaints SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',(new_status,complaint_id))
        con.execute('INSERT INTO complaint_history(complaint_id,previous_status,new_status,changed_by,notes) VALUES(?,?,?,?,?)',(complaint_id,'Resolved',new_status,student['id'],feedback.strip() or 'Student review'))
        if not verified: record_role_update(con,'AUTHORITY','Complaint reopened',f'{c["complaint_code"]} was reopened by the student.',complaint_id)
        if c['current_cleaner_id']: record_complaint_update(con,c['current_cleaner_id'],'Resolution reviewed',f'The student reviewed {c["complaint_code"]}: {result}.',complaint_id)
        log_audit(con,student['id'],'submitted resolution feedback','feedback',cur.lastrowid)

def collection_score(fill: float, unresolved: int, priority: str, age_hours: float, overdue: bool) -> tuple[int,str]:
    score=int(fill*0.5) + min(unresolved,5)*8 + (15 if priority in ('Critical','High') else 0) + min(int(age_hours//6),20) + (20 if overdue else 0)
    reasons=[]
    if fill>=80: reasons.append('critical bin fill')
    if unresolved: reasons.append(f'{unresolved} unresolved complaint(s)')
    if overdue: reasons.append('overdue report')
    return score, ', '.join(reasons) or 'routine scheduled collection'
