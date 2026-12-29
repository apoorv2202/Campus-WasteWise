# Campus WasteWise

Streamlit + SQLite campus waste reporting, assignment, resolution, and verification.
The dark green interface includes consistent role navigation, native sortable tables,
illustrative monitoring, campus maps, announcements, and genuine Excel reports.

## Run

From this project folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run dashboard/streamlit_dashboard.py --browser.gatherUsageStats false
```

Open http://localhost:8501. The optional independent CSV simulator runs with
`.\.venv\Scripts\python.exe main.py`. Stop it with Ctrl+C.

## First administrator after a reset

No accounts, credentials, complaints, or announcements are created automatically.
Run this local command once to obtain an expiring, single-use setup code:

```powershell
.\.venv\Scripts\python.exe -m services.auth_codes bootstrap-authority
```

Open **Create an account**, select **College Administrator**, and enter your own
full name, email, Staff ID, password/confirmation, and setup code. Successful
registration opens your administrator dashboard. No institutional Staff ID format
is imposed; entering an ID does not verify employment.

Students can self-register. Cleaning Staff cannot self-register in either mode:
use **College Administrator > Cleaner Management** to create their full name,
Employee / Staff ID, unique username, and initial password. The administrator stays
signed in; the cleaner signs in separately and must change the initial password.
Existing cleaner usernames continue to work. Profiles remain editable.

The existing prototype mode defaults to true: after first-administrator setup,
additional administrators can register under that mode's existing rules. For
administrator invitations on subsequent registrations, set
`$env:CAMPUS_WASTEWISE_PROTOTYPE_MODE='false'` before starting the server. An
administrator can then use **Registration Codes / User Invitations**. Cleaner
accounts always require administrator creation; cleaner invitations are no longer
issued. Password recovery for a locally administered existing administrator is
available through `python -m services.auth_codes recover-authority --username NAME`.
It prompts securely for new passwords; it does not reveal the old password.

## Operational workflow

1. A student reports an issue with location, description, and optional photo.
2. An administrator opens **All Complaints**, reviews history and active staff
   workload, and assigns or reassigns a cleaner. Reassignment requires a reason.
3. The assigned cleaner accepts, starts work, and submits resolution notes/photo.
4. The reporting student verifies the resolution or reopens it with feedback.
   Resolution attempts, reviews, and history remain part of this workflow.

**Collection Planning** retains the existing deterministic priority calculation
(fill, unresolved reports, urgency, age, overdue status). It does not optimize
vehicle routes. Maps retain filters, marker popups, attribution, and a bin-table
fallback when external tiles are unavailable. Campus coordinates are illustrative.

## Announcements

All roles read the currently published in-app feed. Only authenticated College
Administrators can preview, create, edit, schedule, cancel, or archive notices.
Draft, Scheduled, Published, Expired, and Archived states are calculated from the
stored lifecycle and timestamps. A cancelled schedule is archived with an audit
entry and cannot publish later. Priority order is Urgent, Important, Normal, then
newest publication. The feed refreshes every 60 seconds and has a manual refresh.

SQLite stores announcement times in UTC; the interface uses Asia/Kolkata (IST).
Publication and expiry timestamps control visibility on every read, independently
of an administrator visit. Expiry must follow publication and the current time.
Announcement text is escaped before rendering. There is no email or push delivery.
The former Notifications and prototype feedback pages are removed. Existing
complaint-update writes use an internal compatibility journal, separate from the
announcement feed; resolution verification and reopening remain intact.

## Monitoring, tables, and exports

CSV sensor telemetry and database bin readings are independent sources; the app
does not synchronize them. Both are simulated. CSV timestamps are sorted; invalid
timestamps and invalid readings are excluded from display. A time-range control
(relative to the latest reading) and optional mean aggregation improve dense
histories without changing stored values. Source simulator timestamps without a
timezone are interpreted as IST. Thresholds remain Normal below 50%, Moderate
from 50% to below 80%, Critical at 80% or above.

Complaint activity is aggregated into calendar days in IST with whole-number
count ticks, including single-day charts. Tables keep native sorting, column
controls, search/download, and horizontal scrolling. Missing cleaner assignments
appear as Unassigned. The static segregation guide follows category labels, not
invented campus-specific color rules.

**Reports** provides Bin Report and Complaint Report cards with filters and real
`.xlsx` downloads. Workbooks include export time, selected filters, source notes,
formatted UTC dates, frozen headers, filters, readable widths, and text cells that
cannot execute user-entered spreadsheet formulas. Credential hashes, invitation
codes, and unnecessary account details are excluded. Empty selections show a
message rather than a misleading download.

## Inspect, back up, reset, and restore data

See [BACKEND_GUIDE.md](BACKEND_GUIDE.md) for exact paths and commands. Startup only
initializes the schema and illustrative bins; it never invokes the reset utility.
Passwords are stored as salted PBKDF2 hashes, not viewable plaintext.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use isolated temporary SQLite databases. They cover public cleaner signup
rejection, authenticated administrator creation, stored-role and ownership checks,
legacy login, validation, announcement visibility and permission boundaries,
formula-safe workbooks, telemetry/date aggregation, backup/reset/restore, stale
sessions, retained pages, and report-assignment-resolution-verification/reopening.

After changing imported Python services during development, restart the Streamlit
process so all modules use the new code. Diagnose persistent Connecting states
from server/browser connection errors separately from input validation messages.
