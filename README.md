# Campus WasteWise

**Report campus waste. Coordinate cleanups. Track resolution.**

Campus WasteWise is a Design Thinking Lab prototype that connects **students, cleaning staff, and college administrators** through one campus waste-management workflow. Built with **Python, Streamlit, and SQLite**, it combines location-based complaints, task assignment, resolution verification, campus maps, announcements, and Excel reports.

The project aligns with **SDG 11: Sustainable Cities and Communities**. Bin fill levels and initial campus coordinates are **illustrative or simulated**; physical sensor integration is a future extension.

## Features

| Area | Capabilities |
| --- | --- |
| Waste reporting | Location, description, optional photo, and complaint history |
| Cleanup coordination | Assignment, reassignment with reasons, and cleaner workload visibility |
| Resolution | Task acceptance, progress updates, resolution notes/photos, verification, and reopening |
| Campus visibility | Filterable map, bin monitoring, complaint charts, and collection priorities |
| Communication | Administrator announcements with priorities, scheduling, and expiry |
| Reports | Filtered Bin and Complaint reports as genuine Excel workbooks |
| Account management | Role permissions, administrator-created cleaner accounts, and editable profiles |

## User roles

| Role | Main actions | Account creation |
| --- | --- | --- |
| Student | Report issues, track own complaints, verify or reopen resolutions | Self-registration |
| Cleaning Staff | View assigned tasks, accept work, update progress, and submit resolutions | Created by a college administrator |
| College Administrator | Review complaints, assign cleaners, manage bins and staff, publish announcements, and export reports | First-administrator setup code; subsequent rules depend on prototype mode |

Cleaning staff **sign in only**; public cleaner registration is disabled. New staff accounts require an Employee/Staff ID. Staff IDs are recorded identifiers and do not establish verified institutional employment.

## Technology stack

- **Python** — application logic and simulation
- **Streamlit, HTML, and CSS** — web interface and styling
- **SQLite** — local application storage
- **Pandas and Plotly** — data processing and visualisation
- **Folium and OpenStreetMap** — campus maps
- **Python unittest** — automated testing

## Run locally on Windows

Install Python and Git, then open PowerShell:

```powershell
git clone https://github.com/apoorv2202/Campus-WasteWise.git
cd Campus-WasteWise
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run dashboard/streamlit_dashboard.py --server.headless=true --browser.gatherUsageStats=false --server.port=8501
```

Open **http://localhost:8501**. Keep the terminal running; press **Ctrl+C** to stop the server. These commands use the virtual environment directly, so activation is optional.

### Set up the first administrator

In a second terminal opened in the project folder, run:

```powershell
.\.venv\Scripts\python.exe -m services.auth_codes bootstrap-authority
```

Copy the expiring, single-use code. In the app, choose **Create an account → College Administrator** and enter your name, email, Staff ID, password, and setup code.

Then open **Cleaner Management** to create staff accounts. Cleaners sign in separately and must change their initial password. Creating a cleaner does not switch the administrator's session.

No login credentials, complaints, or announcements are automatically preloaded.

### Administrator registration modes

Prototype mode defaults to enabled and allows additional administrator registration under its existing rules after initial setup. To require administrator invitation codes for subsequent registrations, set this before launching the app:

```powershell
$env:CAMPUS_WASTEWISE_PROTOTYPE_MODE = 'false'
```

Use **Registration Codes / User Invitations** to manage administrator invitations. Cleaner accounts require administrator creation in both modes.

## Complaint workflow

```text
Student reports an issue
          ↓
Administrator reviews and assigns a cleaner
          ↓
Cleaner accepts → starts work → submits resolution
          ↓
Student verifies the resolution
          └─ If unresolved: reopen → administrator reassigns
```

Resolution attempts and complaint history remain available for follow-up. Backend checks enforce stored roles and record ownership.

## Announcements

Administrators can preview, create, edit, publish, schedule, cancel, and archive announcements. All three roles can read published notices; students and cleaning staff have no announcement editing permissions.

- Priorities: **Urgent, Important, Normal**
- Publication and optional expiry control visibility
- Times are stored in UTC and displayed in **Asia/Kolkata (IST)**
- The feed refreshes every 60 seconds and supports manual refresh
- Scheduled visibility is evaluated when the feed is read

Announcements are delivered inside the app. Email, SMS, and push delivery are not implemented.

## Monitoring and collection planning

The application displays two independent simulated data sources:

1. **CSV telemetry** from the virtual ultrasonic sensor simulator.
2. **Database bin readings** used by campus monitoring and maps.

These sources are not automatically synchronised. The optional CSV simulator runs separately:

```powershell
.\.venv\Scripts\python.exe main.py
```

It writes to `data/bin_telemetry_log.csv`. Stop it with **Ctrl+C**. Complaint reporting works without it.

Dashboard fill thresholds are **Normal below 50%**, **Moderate from 50% to below 80%**, and **Critical at 80% or above**. Historical charts support time filtering and optional aggregation without changing stored values.

Collection Planning uses a deterministic ranking based on fill levels and complaint factors such as urgency, age, and overdue status. It supports collection decisions; vehicle-route optimisation is not implemented.

Map tiles require an internet connection. A bin-table fallback remains available when external tiles cannot load. Initial coordinates are illustrative, not a surveyed bin inventory.

## Excel reports

The **Reports** page provides filtered **Bin Report** and **Complaint Report** downloads in `.xlsx` format. Workbooks include export details, source notes, readable columns, filters, and frozen headers. User-entered text is handled as text to prevent spreadsheet formula execution.

Exports exclude password hashes and invitation codes. Empty selections show an explanatory message.

## Local data and maintenance

| Location | Contents |
| --- | --- |
| `data/campus_wastewise.db` | Accounts, profiles, complaints, tasks, bins, and announcements |
| `data/uploads/` | Complaint and resolution photos |
| `data/bin_telemetry_log.csv` | Generated sensor telemetry |
| `backups/` | Local maintenance backups |

Preview current application data:

```powershell
.\.venv\Scripts\python.exe -m services.presentation_data --dry-run
```

For backup, reset, restore, and administrator recovery, see **[BACKEND_GUIDE.md](BACKEND_GUIDE.md)**. Stop the app and simulator before maintenance. Resetting removes application accounts and records, including administrator access; it is never performed automatically at startup.

Passwords are stored as salted PBKDF2 hashes and cannot be viewed as plaintext. Keep databases, uploads, backups, invitation codes, and secrets out of version control.

## Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use isolated temporary databases and cover registration, permissions, complaint workflows, announcement scheduling, report generation, telemetry handling, and maintenance operations. Test results apply to the version tested; run the suite after changes.

## Troubleshooting

- **Port 8501 unavailable:** Stop the existing app instance, or launch with `--server.port=8502` and open that port instead.
- **Connection lost:** Check the server terminal and restart Streamlit if it stopped.
- **Missing imported function after edits:** Fully restart the Streamlit process so updated service modules load.
- **Empty analytics:** Submit complaints; charts are generated from stored complaint records.
- **Email validation error:** Enter a valid email address rather than a username.

## Future scope

- Physical ESP32 and ultrasonic sensor integration
- Institutional identity verification
- Offline/mobile reporting and push notifications
- Overflow prediction and collection-route optimisation
- Campus deployment studies and sensor-accuracy evaluation

## Team

**Apoorv Anand · Atharv Dixit · Advaya Mishra**  
Department of Computer Science and Engineering, R.V. College of Engineering

## Source acknowledgment

The project builds on the virtual waste-monitoring and simulation foundation in **Arshdeep Kaur's [Smart Waste Management Bin-Level Detection System](https://github.com/arshkaur2405/Smart-Waste-Management-Bin-Level-Detection-System)**. Campus WasteWise extends that foundation with campus-specific role workflows, complaint assignment and verification, account management, announcements, and reporting.

Retain applicable upstream license notices when distributing reused material. This README does not grant additional rights to upstream code or assets.
