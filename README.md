# Payroll & Attendance System (DBMS Capstone)

A small full-lifecycle database application for an IT firm: schema (3NF), stored functions/procedures,
triggers, reports with indexes, role-based access, transactions, tests, and a plain role-based web UI.
Stack: **MySQL / MariaDB** + **Python Flask** (plain HTML, no JavaScript framework).

## Folder layout (one file per phase)
| Phase | Files |
|---|---|
| 1. Schema / ER / 3NF | `sql/01_schema.sql`, `docs/er_diagram.png` |
| 2. Procedures, triggers, sample data | `sql/02_procedures_triggers.sql`, `sql/03_sample_data.sql` (12 employees, Aug-Oct 2026), `generate_sample_data.py` |
| 3. Reports + indexes | `sql/04_reports_indexes.sql`, `perf_demo.py`, `docs/query_plan_comparison.txt` |
| 4. RBAC, transactions, tests | `sql/05_security.sql`, `tests/run_tests.py`, `docs/TEST_RESULTS.md` |
| 5. UI + report | `app.py`, `templates/`, `screenshots/`, `REPORT.pdf` |

## How to run
1. Install Python 3.9+ and MySQL 8 (or MariaDB 10.5+). Make sure the MySQL server is running.
2. `pip install -r requirements.txt`
3. Build the database (creates `payroll_db`, tables, procedures, triggers, sample data, and the two DB users):
   ```
   # Windows PowerShell
   $env:DB_ROOT_PASSWORD = "your_mysql_root_password"
   python setup_db.py
   ```
   (Linux/macOS: `DB_ROOT_PASSWORD=... python setup_db.py`.  If you skip the variable you are prompted.)
4. Start the web app: `python app.py` and open http://127.0.0.1:5000
5. Optional: `python tests/run_tests.py` (58 tests, rebuilds the DB afterwards) and `python perf_demo.py`.

## Demo logins
| Role | Email | Password |
|---|---|---|
| HR / Admin | hr@techcorp.com | admin123 |
| Employee | rohan@techcorp.com (also anita@, karan@, sneha@ ... `@techcorp.com`) | emp123 |

## Login not working?
* Type the password by hand (browsers sometimes auto-fill an old saved password). Or run `python reset_demo_passwords.py` to reset HR to `admin123` and employees to `emp123`.
* "Database not reachable" means MySQL is not running - start the MySQL service, then run `python setup_db.py` once.

## Roles
* **HR/Admin** (database user `hr_app`, full access): manage employees, mark attendance, approve/reject leaves, revise salaries, generate payroll, run reports, view any salary slip.
* **Employee** (database user `emp_app`, read-only, no direct table access, can only run 5 read procedures): see **own** attendance, leaves and salary slips. Every HR page returns 403.

## Notes
* Business rules live in the database (triggers, procedures, CHECK/UNIQUE constraints), so they apply no matter how the data is entered.
* Environment variables (optional): `DB_HOST`, `DB_PORT`, `DB_ROOT_USER`, `DB_ROOT_PASSWORD`, `HR_DB_USER/PASS`, `EMP_DB_USER/PASS`, `SECRET_KEY`.
* Sample data is synthetic and generated with a fixed seed.
