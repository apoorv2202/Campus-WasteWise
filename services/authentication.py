from __future__ import annotations
import hashlib, hmac, os, secrets, re
from datetime import datetime, timedelta, timezone
from services.database import connect, log_audit

ITERATIONS = 310_000

def prototype_mode_enabled() -> bool:
    """Role registration is open for the local prototype unless disabled."""
    value=os.environ.get('CAMPUS_WASTEWISE_PROTOTYPE_MODE','true').strip().lower()
    return value not in {'0','false','no','off','production'}

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"

def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt, expected = encoded.split('$')
        if scheme != 'pbkdf2_sha256': return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError): return False

def user_count(path=None) -> int:
    with connect(path) as con: return con.execute('SELECT COUNT(*) FROM users').fetchone()[0]

def _code_digest(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode('utf-8')).hexdigest()


def _consume_code(con, role: str, code: str | None) -> None:
    if not code or not code.strip():
        raise PermissionError(f'A valid {role.title()} registration authorization code is required.')
    now=datetime.now(timezone.utc).isoformat(timespec='seconds')
    code_hash=_code_digest(code)
    row=con.execute("SELECT id,created_by FROM registration_codes WHERE role=? AND code_hash=? AND active=1 AND expires_at>? AND use_count<max_uses",
                     (role,code_hash,now)).fetchone()
    if not row:
        raise PermissionError(f'This {role.title()} authorization code is invalid, expired, or already used.')
    if role=='AUTHORITY' and row['created_by'] is None and con.execute("SELECT 1 FROM users WHERE role='AUTHORITY' AND active=1").fetchone():
        raise PermissionError('The first-authority bootstrap code is no longer valid.')
    # Atomic use-count guard prevents two simultaneous registrations consuming
    # the final use of the same code.
    updated=con.execute("UPDATE registration_codes SET use_count=use_count+1, active=CASE WHEN use_count+1>=max_uses THEN 0 ELSE active END WHERE id=? AND active=1 AND use_count<max_uses AND expires_at>?",
                        (row['id'],now))
    if updated.rowcount != 1:
        raise PermissionError('This authorization code has already been used.')


def issue_authorization_code(authority: dict, role: str, expires_in_hours: int = 24,
                             max_uses: int = 1, path=None) -> str:
    require_role(authority,'AUTHORITY',path=path)
    role=role.strip().upper()
    if role != 'AUTHORITY': raise ValueError('Cleaner accounts are created only in Cleaner Management. Invitations are for College Administrators.')
    if not 1 <= int(expires_in_hours) <= 168: raise ValueError('Code expiry must be between 1 and 168 hours.')
    if not 1 <= int(max_uses) <= 25: raise ValueError('Code use limit must be between 1 and 25.')
    code=f"CW-{role[:3]}-{secrets.token_urlsafe(24)}".upper()
    expires=(datetime.now(timezone.utc)+timedelta(hours=int(expires_in_hours))).isoformat(timespec='seconds')
    with connect(path) as con:
        con.execute('INSERT INTO registration_codes(role,code_hash,created_by,expires_at,max_uses) VALUES(?,?,?,?,?)',
                    (role,_code_digest(code),authority['id'],expires,int(max_uses)))
        log_audit(con,authority['id'],'issued registration code','registration_code',role,
                  f'expires={expires}; max_uses={max_uses}')
    return code


def revoke_authorization_code(authority: dict, code_id: int, path=None) -> None:
    require_role(authority,'AUTHORITY',path=path)
    with connect(path) as con:
        row=con.execute('SELECT role,active,created_by FROM registration_codes WHERE id=?',(code_id,)).fetchone()
        if not row or not row['active'] or row['created_by'] is None:
            raise ValueError('This invitation is not active or cannot be revoked.')
        con.execute('UPDATE registration_codes SET active=0,revoked_at=CURRENT_TIMESTAMP WHERE id=?',(code_id,))
        log_audit(con,authority['id'],'revoked registration code','registration_code',code_id,row['role'])


def recover_authority_password(username: str, new_password: str, confirmation: str, path=None) -> int:
    """Reset an existing Authority credential from the local trusted environment."""
    if len(new_password)<12: raise ValueError('Recovery passwords must be at least 12 characters.')
    if new_password!=confirmation: raise ValueError('Password confirmation does not match.')
    with connect(path) as con:
        row=con.execute("SELECT id FROM users WHERE lower(username)=lower(?) AND role='AUTHORITY' AND active=1",(username.strip(),)).fetchone()
        if not row: raise ValueError('No active Authority account matches that username.')
        con.execute('UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?',(hash_password(new_password),row['id']))
        log_audit(con,row['id'],'recovered authority password','user',row['id'],'local administrator recovery')
        return row['id']


def issue_bootstrap_authority_code(path=None, expires_in_hours: int = 1) -> str:
    """Issue a one-time code from the local terminal for an empty installation."""
    code=f"CW-AUT-{secrets.token_urlsafe(24)}".upper()
    expires=(datetime.now(timezone.utc)+timedelta(hours=expires_in_hours)).isoformat(timespec='seconds')
    with connect(path) as con:
        if con.execute("SELECT 1 FROM users WHERE role='AUTHORITY' AND active=1").fetchone():
            raise PermissionError('An active authority already exists; use an authority-issued invitation code.')
        if con.execute("SELECT 1 FROM registration_codes WHERE role='AUTHORITY' AND created_by IS NULL AND active=1 AND expires_at>CURRENT_TIMESTAMP").fetchone():
            raise PermissionError('An active first-authority bootstrap code already exists.')
        con.execute("INSERT INTO registration_codes(role,code_hash,created_by,expires_at,max_uses) VALUES('AUTHORITY',?,NULL,?,1)",
                    (_code_digest(code),expires))
    return code


def create_authority(name: str, email: str, password: str, authorization_code: str, path=None, *, authority_staff_id: str = '') -> int:
    return register_account(name,email,password,'AUTHORITY',authorization_code=authorization_code,path=path,authority_staff_id=authority_staff_id)


class RegistrationError(ValueError):
    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__(' '.join(errors.values()))


def registration_errors(name, email, password, role, *, student_id='', department='',
                        employee_id='', authority_staff_id='', confirmation=None):
    """Validate before opening a write transaction; shared by the UI and service."""
    errors = {}
    if not name.strip(): errors['name'] = 'Enter your full name.'
    address = email.strip()
    if not re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", address):
        errors['email'] = 'Enter a valid email address, for example name@example.com.'
    if len(password) < 8: errors['password'] = 'Use at least 8 characters for your password.'
    if confirmation is not None and password != confirmation:
        errors['confirmation'] = 'Passwords do not match. Re-enter your confirmation.'
    if role == 'STUDENT':
        if not student_id.strip(): errors['student_id'] = 'Enter your Student ID / USN.'
        if not department.strip(): errors['department'] = 'Choose your department.'
    if role == 'CLEANER' and not employee_id.strip() or role == 'AUTHORITY' and not authority_staff_id.strip():
        errors['staff_id'] = 'Enter your Staff ID.'
    return errors

def register_student(name, student_id, email, department, year, password, path=None) -> int:
    return register_account(name,email,password,'STUDENT',student_id,department,year,path=path)

def register_account(name: str, email: str, password: str, role: str,
                     student_id: str = '', department: str = '', year: str = '',
                     employee_id: str = '', zone: str = 'Campus', phone: str = '',
                     authorization_code: str | None = None, path=None,
                     authority_staff_id: str = '', authority_department: str = '',
                     authority_title: str = '') -> int:
    """Create an account; privileged role codes are enforced outside prototype mode."""
    role=role.strip().upper()
    if role not in {'STUDENT','CLEANER','AUTHORITY'}: raise ValueError('Choose Student, Cleaner, or College Authority.')
    if role=='CLEANER': raise PermissionError('Cleaning Staff accounts must be created by a College Administrator in Cleaner Management.')
    name=name.strip(); email=email.strip().lower()
    errors=registration_errors(name,email,password,role,student_id=student_id,department=department,
                               employee_id=employee_id,authority_staff_id=authority_staff_id)
    if errors: raise RegistrationError(errors)
    with connect(path) as con:
        errors={}
        if con.execute('SELECT 1 FROM users WHERE lower(email)=? OR lower(username)=?',(email,email)).fetchone():
            errors['email']='An account with this email already exists. Log in or use another email.'
        table,column,value,field = {
            'STUDENT':('student_profiles','student_id',student_id.strip(),'student_id'),
            'CLEANER':('cleaner_profiles','employee_id',employee_id.strip(),'staff_id'),
            'AUTHORITY':('authority_profiles','staff_id',authority_staff_id.strip(),'staff_id'),
        }[role]
        if con.execute(f'SELECT 1 FROM {table} WHERE {column}=?',(value,)).fetchone():
            errors[field]='An account with this ID already exists. Check your ID or log in.'
        if errors: raise RegistrationError(errors)
        if role=='AUTHORITY' and (not prototype_mode_enabled() or not con.execute("SELECT 1 FROM users WHERE role='AUTHORITY' AND active=1").fetchone()):
            _consume_code(con,role,authorization_code)
        cur=con.execute('INSERT INTO users(full_name,username,email,password_hash,role,must_change_password) VALUES(?,?,?,?,?,0)',
                        (name,email,email,hash_password(password),role))
        uid=cur.lastrowid
        if role=='STUDENT':
            con.execute('INSERT INTO student_profiles(user_id,student_id,department,year_of_study) VALUES(?,?,?,?)',
                        (uid,student_id.strip(),department.strip(),year.strip()))
        elif role=='CLEANER':
            con.execute("INSERT INTO cleaner_profiles(user_id,employee_id,phone,assigned_zone,requested_zone) VALUES(?,?,?,'Unassigned',?)",
                        (uid,employee_id.strip(),phone.strip() or None,None if zone.strip()=='Unassigned' else zone.strip() or None))
        elif role=='AUTHORITY':
            con.execute('INSERT INTO authority_profiles(user_id,staff_id,department,title,phone) VALUES(?,?,?,?,?)',
                        (uid,authority_staff_id.strip() or None,authority_department.strip() or None,authority_title.strip() or None,phone.strip() or None))
        return uid

def create_cleaner(name, employee_id, username, password, zone='Campus', phone=None, actor_id=None, path=None, *, actor=None) -> int:
    if not actor or not session_is_valid(actor,path):
        raise PermissionError('Only an authenticated administrator can create cleaner accounts.')
    require_role(actor,'AUTHORITY',path=path)
    actor_id=actor['id']
    errors={}
    if not name.strip(): errors['name']='Enter the cleaner full name.'
    if not employee_id.strip(): errors['staff_id']='Enter the Employee / Staff ID.'
    if not username.strip(): errors['username']='Enter a unique username.'
    if len(password) < 8: errors['password']='Initial password must be at least 8 characters.'
    if errors: raise RegistrationError(errors)
    with connect(path) as con:
        if con.execute('SELECT 1 FROM users WHERE lower(username)=lower(?)',(username.strip(),)).fetchone():
            errors['username']='This username already exists. Choose another username.'
        if con.execute('SELECT 1 FROM cleaner_profiles WHERE employee_id=?',(employee_id.strip(),)).fetchone():
            errors['staff_id']='This Employee / Staff ID already exists.'
        if errors: raise RegistrationError(errors)
        cur=con.execute("INSERT INTO users(full_name,username,email,password_hash,role,must_change_password) VALUES(?,?,NULL,?,'CLEANER',1)",
                        (name.strip(),username.strip().lower(),hash_password(password)))
        uid=cur.lastrowid
        con.execute('INSERT INTO cleaner_profiles(user_id,employee_id,phone,assigned_zone) VALUES(?,?,?,?)',
                    (uid,employee_id.strip(),phone,zone.strip()))
        if actor_id: log_audit(con,actor_id,'created cleaner','user',uid)
        return uid

def authenticate(username, password, path=None):
    with connect(path) as con:
        row=con.execute('SELECT * FROM users WHERE lower(username)=lower(?) AND active=1',(username.strip(),)).fetchone()
        if row and verify_password(password,row['password_hash']):
            user={k:row[k] for k in ('id','full_name','username','role','must_change_password')}
            user['session_epoch']=con.execute("SELECT value FROM app_meta WHERE key='session_epoch'").fetchone()[0]
            return user
    return None

def set_password(user_id, password, path=None):
    if len(password) < 8: raise ValueError('Password must be at least 8 characters.')
    with connect(path) as con:
        con.execute('UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?',(hash_password(password),user_id))


def get_profile_details(user: dict, path=None) -> dict:
    require_role(user,user['role'],path=path)
    with connect(path) as con:
        row=con.execute('SELECT full_name,username,email,role,created_at FROM users WHERE id=?',(user['id'],)).fetchone()
        details=dict(row)
        if user['role']=='STUDENT':
            profile=con.execute('SELECT student_id,department,year_of_study FROM student_profiles WHERE user_id=?',(user['id'],)).fetchone()
        elif user['role']=='CLEANER':
            profile=con.execute('SELECT employee_id,phone,assigned_zone,requested_zone FROM cleaner_profiles WHERE user_id=?',(user['id'],)).fetchone()
        else:
            profile=con.execute('SELECT staff_id,department,title,phone FROM authority_profiles WHERE user_id=?',(user['id'],)).fetchone()
        details['profile']=dict(profile) if profile else {}
        return details


def update_profile(user: dict, full_name: str, email: str = '', *, student_id: str | None = None,
                   department: str | None = None, year: str | None = None,
                   phone: str | None = None, authority_staff_id: str | None = None,
                   authority_department: str | None = None, authority_title: str | None = None,
                   path=None) -> None:
    require_role(user,user['role'],path=path)
    full_name=full_name.strip(); email=email.strip().lower()
    if not full_name: raise ValueError('Full name is required.')
    if email and '@' not in email: raise ValueError('Enter a valid email address.')
    role=user['role']
    if role=='STUDENT' and (not (student_id or '').strip() or not (department or '').strip() or not (year or '').strip()):
        raise ValueError('Student ID, department and year are required.')
    with connect(path) as con:
        if email:
            con.execute('UPDATE users SET full_name=?,email=?,username=? WHERE id=?',(full_name,email,email,user['id']))
        else:
            con.execute('UPDATE users SET full_name=? WHERE id=?',(full_name,user['id']))
        if role=='STUDENT':
            con.execute('UPDATE student_profiles SET student_id=?,department=?,year_of_study=? WHERE user_id=?',
                        ((student_id or '').strip(),(department or '').strip(),(year or '').strip(),user['id']))
        elif role=='CLEANER' and phone is not None:
            con.execute('UPDATE cleaner_profiles SET phone=? WHERE user_id=?',(phone.strip() or None,user['id']))
        elif role=='AUTHORITY':
            # Keep the Authority's staff details editable without allowing a
            # self-service change to a privileged account role.
            con.execute('INSERT INTO authority_profiles(user_id,staff_id,department,title,phone) VALUES(?,?,?,?,?) '
                        'ON CONFLICT(user_id) DO UPDATE SET staff_id=excluded.staff_id,department=excluded.department,title=excluded.title,phone=excluded.phone',
                        (user['id'],(authority_staff_id or '').strip() or None,(authority_department or '').strip() or None,
                         (authority_title or '').strip() or None,(phone or '').strip() or None))


def change_password(user: dict, current_password: str, new_password: str, path=None) -> None:
    require_role(user,user['role'],path=path)
    if len(new_password)<8: raise ValueError('Password must be at least 8 characters.')
    with connect(path) as con:
        row=con.execute('SELECT password_hash FROM users WHERE id=?',(user['id'],)).fetchone()
        if not row or not verify_password(current_password,row['password_hash']):
            raise PermissionError('Current password is incorrect.')
        con.execute('UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?',(hash_password(new_password),user['id']))


def assign_cleaner_zone(authority: dict, cleaner_id: int, zone: str, path=None) -> None:
    require_role(authority,'AUTHORITY',path=path)
    if not zone.strip(): raise ValueError('Select a campus zone or Unassigned.')
    with connect(path) as con:
        row=con.execute("SELECT role FROM users WHERE id=? AND active=1",(cleaner_id,)).fetchone()
        if not row or row['role']!='CLEANER': raise ValueError('An active Cleaner account is required.')
        con.execute('UPDATE cleaner_profiles SET assigned_zone=? WHERE user_id=?',(zone.strip(),cleaner_id))
        log_audit(con,authority['id'],'assigned cleaner campus zone','user',cleaner_id,zone.strip())

def require_role(user: dict, *roles: str, path=None):
    """Check the current stored role, not only a caller-supplied role field."""
    if not user or not user.get('id'):
        raise PermissionError('Your account is not authorized for this action.')
    with connect(path) as con:
        stored=con.execute('SELECT role,active FROM users WHERE id=?',(user['id'],)).fetchone()
        epoch=con.execute("SELECT value FROM app_meta WHERE key='session_epoch'").fetchone()[0]
    if user.get('session_epoch') is not None and user['session_epoch']!=epoch:
        raise PermissionError('Your session has expired. Please log in again.')
    if not stored or not stored['active'] or stored['role'] not in roles or user.get('role') != stored['role']:
        raise PermissionError('Your account is not authorized for this action.')


def session_is_valid(user, path=None):
    if not user or 'session_epoch' not in user: return False
    try: require_role(user,'STUDENT','CLEANER','AUTHORITY',path=path)
    except PermissionError: return False
    return True


def first_authority_needed(path=None):
    with connect(path) as con:
        return not con.execute("SELECT 1 FROM users WHERE role='AUTHORITY' AND active=1").fetchone()
