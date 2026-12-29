# Backend operations

Project root: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main`

This is a local SQLite application. The running presentation server was checked
and uses the following paths (no external/cloud database connection):

- Database: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\data\campus_wastewise.db`
- Complaint photos: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\data\uploads\complaints`
- Resolution photos: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\data\uploads\resolutions`
- Independent simulated sensor CSV: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\data\bin_telemetry_log.csv`
- Timestamped backup directories: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\backups`
- Streamlit theme: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\.streamlit\config.toml`

The database path can be overridden with CAMPUS_WASTEWISE_DB. The reset utility
prints the actual resolved paths and refuses database paths outside this project.
Upload and telemetry reset targets are restricted to the paths above. Older
reference assets, OUTPUTS, source code, dependencies, and existing backup folders
are left intact. Simulator output uses an absolute project-local CSV path.

## Safe inspection

Create a backup, then open a **copy** of its campus_wastewise.db in a SQLite viewer
such as DB Browser for SQLite, using read-only mode where available. Inspect
Browse Data / table structure, and avoid saving changes to the live database.
A backup also contains uploads/, bin_telemetry_log.csv, and manifest.json, which
records original paths, counts, and backup time. Treat backups as private: they
contain account details, password hashes, and possibly uploaded photos. Passwords
cannot be viewed as plaintext; a hash is used only to check an entered password.

## Routine maintenance commands

Run these in PowerShell from the project root. **Stop the project Streamlit server
and simulator first** with Ctrl+C (or stop their specific project processes).
This keeps the SQLite snapshot, photos, and CSV consistent across the backup.

Preview only; this is also the default when no argument is given:

```powershell
.\.venv\Scripts\python.exe -m services.presentation_data --dry-run
```

Create a timestamped backup without resetting:

```powershell
.\.venv\Scripts\python.exe -m services.presentation_data --backup
```

Explicit reset (creates and integrity-checks a backup before deleting any data):

```powershell
.\.venv\Scripts\python.exe -m services.presentation_data --reset --confirm RESET-PROJECT-LOCAL-DATA
```

The reset clears local accounts, profiles, complaints, attachments, assignments,
complaint/resolution history, resolution feedback, legacy notification journal,
prototype feedback records, invitations, announcements, audit records, and old
DB sensor readings. It removes associated local test uploads and rewrites the
CSV to its required header. Eight clearly illustrative bins remain with 0% fill;
there are no old accounts or sample complaints. A new session generation
invalidates old authenticated sessions even if a future account reuses an ID.
No reset is run on ordinary app startup.

Restore a chosen backup directory; substitute its real timestamped folder name:

```powershell
.\.venv\Scripts\python.exe -m services.presentation_data --restore "backups/TIMESTAMP-ID" --confirm RESET-PROJECT-LOCAL-DATA
```

Restore first makes a safety backup of the current state, verifies the source,
restores the database/photos/CSV, and invalidates sessions. Keep the app stopped
until it finishes. Prefer this utility to copying an open SQLite file; it uses
SQLite's backup API and checks database integrity. If an operation is interrupted,
keep the app stopped and restore the complete pre-operation backup. A failed
backup prevents the reset from starting.

## Start clean and create your administrator

```powershell
.\.venv\Scripts\python.exe -m services.auth_codes bootstrap-authority
.\.venv\Scripts\python.exe -m streamlit run dashboard/streamlit_dashboard.py --browser.gatherUsageStats false
```

The first command prints only an expiring setup code, never a password. At
http://localhost:8501 open Create an account, select College Administrator,
and enter your own credentials, mandatory Staff ID, and setup code. The bootstrap
code expires after one hour and is single-use. It cannot be issued after an
active administrator exists. Students may then register; create cleaners from
Cleaner Management. No default passwords or test accounts are installed.

## Presentation verification record

The final backup path and post-reset counts are recorded in
PRESENTATION_RESET_RESULT.json when the presentation reset is performed. Automated
verification uses temporary databases and must run before the presentation reset.
Do not register test users in the final presentation database after resetting.

## Completed presentation reset

Reset completed: `2026-12-29T15:28:13.725150+00:00`.

Verified pre-reset backup: `C:\Users\APOORV\OneDrive\Desktop\3rd Sem\DTL\Smart-Waste-Management-Bin-Level-Detection-System-main\backups\20261229T152813Z-574a41e2`.

The backup includes the consistent SQLite snapshot, all 10 affected upload files, and the old telemetry CSV. Database integrity and upload/telemetry content checks passed. The clean database has 0 users, 0 complaints, 0 announcements, 0 invitations, empty upload folders, a header-only telemetry CSV, and 8 illustrative bins at 0% fill. Sessions were invalidated. Startup and first-administrator form checks created no test accounts or invitation codes.

Final automated result: **40 tests passed** (55.557 seconds), including the explicit temporary-database binding added to the UI test class. Saved telemetry corrections were visually verified before continuation: sparse integer count ticks and the full Moderate metric label. New browser download capture was unavailable in the continuation; both Excel workbook generation and filtered-report contents passed automated checks.

To restore this exact pre-reset backup, stop the app and simulator, then run:

```powershell
.\.venv\Scripts\python.exe -m services.presentation_data --restore "backups/20261229T152813Z-574a41e2" --confirm RESET-PROJECT-LOCAL-DATA
```
