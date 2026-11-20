---
title: "Payroll & Attendance System — DBMS Capstone Report"
author: "Kumari Pratibha · B.Tech CSE (Core), Section A · Roll No. 2501010123 · K.R. Mangalam University"
---

# 1. Overview

A payroll and attendance system for a mid-sized IT firm. HR/Admin staff manage employees, attendance, leave, salaries and monthly payroll; employees can only view their own records. The five phases build on one schema that was **not changed** after Phase 1. The system runs as one connected application: MySQL/MariaDB holds the rules (constraints, triggers, procedures, permissions) and a plain Flask web app is a thin layer on top.

| Phase | What was built | Where |
|---|---|---|
| 1 | ER model, 3NF, relational schema | `sql/01_schema.sql` |
| 2 | Functions, procedures, triggers, sample data | `sql/02_*.sql`, `sql/03_*.sql` |
| 3 | Reports, indexes, query-plan comparison | `sql/04_*.sql`, `perf_demo.py` |
| 4 | RBAC, transactions, 58 test cases | `sql/05_*.sql`, `tests/run_tests.py` |
| 5 | Role-based web UI, screenshots, this report | `app.py`, `templates/` |

# 2. Phase 1 — Data modelling and schema design

## 2.1 Entities and relationships

![ER diagram](docs/er_diagram.png){width=100%}

| Relationship | Cardinality | Meaning |
|---|---|---|
| Department — Employee | 1 : N | a department has many employees; each employee belongs to exactly one |
| Employee — Salary | 1 : N | salary structure history (a raise adds a row with a later `effective_from`) |
| Employee — Attendance | 1 : N | one row per day the employee came in (unique per employee per date) |
| Employee — Leave_request | 1 : N | an employee may apply for many leaves |
| Employee — Payroll | 1 : N | one payroll record per employee per month (unique) |

Each "many" side is optional: a new employee can exist with no attendance, leave or payroll yet.

## 2.2 Normalisation

Starting point: one flat sheet `(emp_id, name, email, dept_name, designation, basic, hra, date, check_in, check_out, leave_from, leave_to, tax, net_pay …)`.

* **1NF** — every column holds one atomic value and there are no repeating groups. Attendance is *one row per day*, not one column per day; salary components are separate columns.
* **2NF** — every non-key attribute depends on the whole key. Each table has a single-column surrogate primary key, and the natural composite keys (`emp_id + att_date`, `emp_id + pay_month`, `emp_id + effective_from`) are enforced as UNIQUE and all other columns depend on the full combination.
* **3NF** — no transitive dependencies. `emp_id → dept_id → dept_name` was transitive, so `dept_name` moved to its own **department** table. Salary figures changed over time and are not a property of the employee row, so they moved to **salary**. Values that can be derived (late flag, minutes late, hours worked, absent days) are **not stored**; they are computed in the view `v_attendance_detail` and in the report procedures.
* **Deliberate exception:** `payroll` stores `earned_gross`, `tax` and `net_pay`, which could be recomputed. They are kept because a payslip that has been paid is a historical record; if attendance or salary is edited later, past payslips must not change.

## 2.3 Final relational schema

| Table | Columns (PK underlined by position 1, FK noted) | Key constraints |
|---|---|---|
| department | dept_id (PK), dept_name | UNIQUE(dept_name) |
| employee | emp_id (PK), full_name, email, password_hash, role, designation, join_date, dept_id (FK) | UNIQUE(email); role in (HR, EMPLOYEE) |
| salary | salary_id (PK), emp_id (FK), basic, hra, allowances, effective_from | CHECK basic > 0, hra/allowances ≥ 0; UNIQUE(emp_id, effective_from) |
| attendance | att_id (PK), emp_id (FK), att_date, check_in, check_out | UNIQUE(emp_id, att_date) |
| leave_request | leave_id (PK), emp_id (FK), leave_type, start_date, end_date, status | CHECK end_date ≥ start_date |
| payroll | payroll_id (PK), emp_id (FK), pay_month, working_days, days_present, leave_days, monthly_gross, earned_gross, tax, net_pay, generated_on | UNIQUE(emp_id, pay_month); CHECK net_pay ≥ 0 |

Full DDL is in `sql/01_schema.sql`.

# 3. Phase 2 — Procedural implementation

**Functions**

| Function | Purpose |
|---|---|
| `working_days(start, end)` | Monday–Friday days in a range |
| `leave_days(emp, start, end)` | weekdays covered by *approved* leave |
| `calc_tax(gross)` | progressive monthly slabs: 0% to 25,000 · 5% to 50,000 · 10% to 1,00,000 · 20% above |

**Procedures** — `generate_payroll(emp, month)` and `update_salary(emp, basic, hra, allowances, date)` (both transactional, see Phase 4), plus `validate_attendance` and `validate_leave` called by the triggers.

**Salary calculation.** `monthly gross = basic + HRA + allowances` (structure in force at month-end). `paid days = min(present + approved leave, working days)`. `earned gross = gross × paid days ÷ working days` (absent days unpaid). `tax = calc_tax(earned gross)`; `net = earned − tax`. Example, Rohan, Aug 2026: 105,000 × 19/21 = 95,000; tax = 1,250 + 4,500 = 5,750; net = 89,250.

**Triggers** (BEFORE INSERT and BEFORE UPDATE on `attendance` and `leave_request`)

| Rule | Enforced by |
|---|---|
| No duplicate attendance for an employee/day | UNIQUE key |
| Attendance not in the future, not on a weekend, not before the joining date | trigger |
| Check-out must be after check-in | trigger |
| No attendance on a day of approved leave | trigger |
| Leave end ≥ start | trigger + CHECK |
| **Leave may not overlap an approved leave** (pending/approved requests; rejected ones are ignored) | trigger |
| A leave cannot be approved for a day that already has attendance | trigger |

**Sample data.** 12 employees in 4 departments (1 HR, 11 staff), 733 attendance rows for Aug–Oct 2026, 7 leave requests (approved, pending, rejected), a mid-period raise, and 36 payroll records generated by calling `generate_payroll`. All data is synthetic.

# 4. Phase 3 — Query and report development

Reports are stored procedures so the web app and SQL users share one definition.

| Report | Procedure | Screenshot |
|---|---|---|
| Monthly attendance summary | `rpt_monthly_attendance(month)` | Figure 1 |
| Late-marks report (arrival after 09:30) | `rpt_late_marks(month)` | Figure 2 |
| Salary slip per employee | `rpt_salary_slip(emp, month)` | Figure 3 |

![Figure 1 — Monthly attendance summary (October 2026)](screenshots/04_report_monthly_attendance.png){width=90%}

![Figure 2 — Late-marks report](screenshots/05_report_late_marks.png){width=90%}

![Figure 3 — Salary slip](screenshots/07_salary_slip.png){width=75%}

**Indexes**

| Index | Used by |
|---|---|
| `idx_att_date_checkin (att_date, check_in)` on attendance | late-marks report, monthly summary (date-range filters) |
| `idx_leave_lookup (emp_id, status, start_date, end_date)` on leave_request | `leave_days()` and the overlap trigger |
| `idx_payroll_month (pay_month)` on payroll | payroll listing per month |
| existing UNIQUE keys `(emp_id, att_date)`, `(emp_id, pay_month)` | per-employee attendance and salary slip |

**Query-plan improvement.** The 700-row sample is too small for the optimizer to prefer an index, so `perf_demo.py` loads a throw-away copy of the attendance table with 95,600 rows (200 employees × 22 months) and runs the late-marks query before and after creating the index:

```
Late-marks report on 95,600 attendance rows (200 employees x 22 months)

Query:
  SELECT emp_id, att_date, check_in FROM attendance WHERE att_date BETWEEN '2026-10-01' AND '2026-10-31' AND check_in > '09:30:00' ORDER BY emp_id, att_date

BEFORE index (full table scan expected)
  access type : ALL
  index used  : None
  rows examined (estimate): 95680
  Extra       : Using where; Using filesort
  result rows : 1912
  median runtime over 15 runs: 27.62 ms

AFTER  CREATE INDEX idx_att_date_checkin ON attendance (att_date, check_in)
  access type : range
  index used  : idx_att_date_checkin
  rows examined (estimate): 4287
  Extra       : Using index condition; Using filesort
  result rows : 1912
  median runtime over 15 runs: 13.24 ms

Improvement: rows examined 95,680 -> 4,287  (22.3x fewer), runtime 27.62 ms -> 13.24 ms (2.1x faster)
```

The plan changes from a full table scan (`ALL`) to an index range scan, so about 22× fewer rows are examined. Wall-clock time improved about 2× (it is a small table that fits in memory, so the gap would widen as data grows). Timings vary by machine.

# 5. Phase 4 — Security, access control and testing

**RBAC (database level)** — `sql/05_security.sql`

| DB account | Used for | Privileges |
|---|---|---|
| `hr_app` | HR/Admin pages | ALL on `payroll_db` |
| `emp_app` | Employee pages and login lookup | **No table privileges at all.** May only EXECUTE: `auth_get_user`, `emp_attendance`, `emp_leaves`, `emp_payslips`, `rpt_salary_slip` |

**RBAC (application level).** `@hr_required` returns 403 on every HR route for an employee. Employee pages take the employee id from the login session and ignore any id in the URL; the salary-slip route returns 403 if an employee requests anyone else's slip. Passwords are stored as salted scrypt hashes and all queries are parameterised.

**Transactions.** `generate_payroll` and `update_salary` use `START TRANSACTION … COMMIT` with an `EXIT HANDLER` that does `ROLLBACK` and re-raises the error. `update_salary` inserts the new structure and then refuses a cut of more than 50%, showing the rollback of a half-finished change. The "add employee" page inserts the employee and the first salary in one transaction, so a bad salary leaves no half-created employee.

**Test results.** `python tests/run_tests.py` runs valid, invalid, boundary, transaction and security cases against the real database and the web app, and includes an independent Python recomputation of all 36 payroll rows.

**Result**: 58/58 passed

| ID | Type | Test case | Expected | Result | Actual output |
|---|---|---|---|---|---|
| T01 | Valid | Mark attendance for a working day | Accepted | PASS | Accepted |
| T02 | Invalid | Duplicate attendance entry (same employee, same day) | Rejected (Duplicate) | PASS | Duplicate entry '3-2026-11-02' for key 'uq_att' |
| T03 | Invalid | Check-out earlier than check-in | Rejected (after check-in) | PASS | Check-out time must be after check-in time |
| T04 | Boundary | Check-out equal to check-in | Rejected (after check-in) | PASS | Check-out time must be after check-in time |
| T05 | Invalid | Attendance in the future | Rejected (future) | PASS | Attendance date cannot be in the future |
| T06 | Invalid | Attendance on a Saturday | Rejected (weekend) | PASS | Attendance cannot be marked on a weekend |
| T07 | Boundary | Attendance the day before the employee joined (Arjun joined 2025-07-14) | Rejected (joining date) | PASS | Attendance date is before the employee joining date |
| T08 | Invalid | Attendance on a day of approved leave (Rohan, 2026-08-17) | Rejected (approved leave) | PASS | Employee is on approved leave on this date |
| T09 | Boundary | Attendance with no check-out yet (open entry) | Accepted | PASS | Accepted |
| T10 | Invalid | Leave end date before start date | Rejected (before start) | PASS | Leave end date cannot be before start date |
| T11 | Invalid | New leave overlapping an approved leave (Anita 8-10 Sep, new 10-12 Sep) | Rejected (overlap) | PASS | Leave dates overlap an already approved leave |
| T12 | Boundary | Single-day leave exactly on the last day of an approved leave | Rejected (overlap) | PASS | Leave dates overlap an already approved leave |
| T13 | Boundary | Single-day leave the day after an approved leave (start = end) | Accepted | PASS | Accepted |
| T14 | Valid | Overlap with a REJECTED leave is allowed (Pooja's rejected 24 Aug request) | Accepted | PASS | Accepted |
| T15 | Invalid | Approve a leave on a day that already has attendance | Rejected (Attendance already recorded) | PASS | Attendance already recorded within these leave dates |
| T16 | Invalid | Negative basic salary | Rejected (ck_basic) | PASS | CONSTRAINT `ck_basic` failed for `payroll_db`.`salary` |
| T17 | Boundary | Zero basic salary | Rejected (ck_basic) | PASS | CONSTRAINT `ck_basic` failed for `payroll_db`.`salary` |
| T18 | Boundary | Smallest positive basic salary (0.01) | Accepted | PASS | Accepted |
| T19 | Invalid | Negative HRA | Rejected (ck_hra) | PASS | CONSTRAINT `ck_hra` failed for `payroll_db`.`salary` |
| T20 | Transaction | Salary cut of more than 50% is refused | Rejected (50 percent) | PASS | Salary cut of more than 50 percent is not allowed |
| T21 | Transaction | ROLLBACK check: the refused salary row was NOT left behind | Row count unchanged | PASS | rows before=1, after=1 |
| T22 | Invalid | Two salary structures with the same effective date | Rejected (Duplicate) | PASS | Duplicate entry '2-2026-10-01' for key 'uq_sal' |
| T23 | Valid | Tax on monthly gross 0 | 0 | PASS | 0.0 |
| T24 | Boundary | Tax on monthly gross 25,000 | 0 | PASS | 0.0 |
| T25 | Valid | Tax on monthly gross 25,001 | 0.05 | PASS | 0.05 |
| T26 | Boundary | Tax on monthly gross 50,000 | 1250 | PASS | 1250.0 |
| T27 | Boundary | Tax on monthly gross 100,000 | 6250 | PASS | 6250.0 |
| T28 | Valid | Tax on monthly gross 120,000 | 10250 | PASS | 10250.0 |
| T29 | Invalid | Tax on a negative gross | Rejected (negative) | PASS | Gross salary cannot be negative |
| T30 | Invalid | Generate payroll twice for the same employee/month | Rejected (Duplicate) | PASS | Duplicate entry '2-2026-08-01' for key 'uq_pay' |
| T31 | Transaction | ROLLBACK check: duplicate attempt added no payroll row | Row count unchanged | PASS | unchanged |
| T32 | Invalid | Payroll for an employee that does not exist | Rejected (does not exist) | PASS | Employee does not exist |
| T33 | Invalid | Payroll for a future month | Rejected (future) | PASS | Cannot generate payroll for a future month |
| T34 | Invalid | Payroll for an employee with no salary structure | Rejected (No salary) | PASS | No salary structure defined for this employee |
| T35 | Boundary | Payroll for a month before the employee joined | Rejected (not joined) | PASS | Employee had not joined in this month |
| T36 | Boundary | Payroll for the joining month (pro-rated, all days unpaid -> 0 net) | Accepted | PASS | Accepted |
| T37 | Valid | Independent Python recomputation of all 36 sample payroll rows (gross, tax, net) | 0 mismatches | PASS | 0 mismatches |
| T38 | Security | Employee account tries to INSERT attendance | Rejected (denied) | PASS | INSERT command denied to user 'emp_app'@'localhost' for table `payroll_db`.`attendance` |
| T39 | Security | Employee account tries to UPDATE a salary | Rejected (denied) | PASS | UPDATE command denied to user 'emp_app'@'localhost' for table `payroll_db`.`salary` |
| T40 | Security | Employee account tries to DELETE payroll | Rejected (denied) | PASS | DELETE command denied to user 'emp_app'@'localhost' for table `payroll_db`.`payroll` |
| T41 | Security | Employee account tries to read the employee table directly | Rejected (denied) | PASS | SELECT command denied to user 'emp_app'@'localhost' for table `payroll_db`.`employee` |
| T42 | Security | Employee account tries to run generate_payroll | Rejected (denied) | PASS | execute command denied to user 'emp_app'@'localhost' for routine 'payroll_db.generate_payroll' |
| T43 | Valid | Employee account may read payslip list through the allowed procedure | Accepted | PASS | Accepted |
| T44 | Security | Not logged in: open /hr | Redirect to login | PASS | 302 -> /login |
| T45 | Invalid | Login with wrong password | Error message, no session | PASS | message shown |
| T46 | Security | SQL-injection text in login form | Login fails | PASS | login refused (parameterised query) |
| T47 | Security | Employee opens HR page /hr/employees | 403 | PASS | 403 |
| T48 | Security | Employee opens HR report /hr/reports/late | 403 | PASS | 403 |
| T49 | Security | Employee tries to approve a leave (POST) | 403 | PASS | 403 |
| T50 | Security | Employee (Rohan) opens another employee's slip (/slip/3/...) | 403 | PASS | 403 |
| T51 | Valid | Employee opens own slip | 200 with own name only | PASS | 200 |
| T52 | Security | Employee adds ?emp_id=3 to own page to see someone else's data | Same own data returned | PASS | id taken from session, parameter ignored |
| T53 | Valid | HR opens any employee's slip | 200 | PASS | 200 |
| T54 | Transaction | HR adds employee with negative salary: whole insert rolled back | Error shown, employee NOT created | PASS | no employee row left |
| T55 | Valid | HR adds a valid employee (employee + salary committed together) | Created with salary | PASS | committed |
| T56 | Invalid | HR adds employee with an email that already exists | Duplicate message | PASS | message shown |
| T57 | Invalid | HR adds leave overlapping approved leave through the UI | Trigger message shown | PASS | message shown |
| T58 | Valid | HR runs 'generate payroll' again for a month already done | No duplicates created | PASS | 12 records, none duplicated |


# 6. Phase 5 — Integration, UI and demonstration

The web UI is deliberately plain: a navigation bar, tables and simple forms. HR pages: Employees, Attendance, Leaves (approve/reject), Salary, Payroll (generate for all), Attendance report, Late marks. Employee pages: My attendance, My leaves, My salary slips.

![Login](screenshots/01_login.png){width=60%}

![HR — payroll for October 2026](screenshots/06_hr_payroll.png){width=85%}

![HR — a database trigger rejecting an overlapping leave; the message comes from the trigger](screenshots/08_trigger_error_overlap_leave.png){width=85%}

![Employee — own attendance only](screenshots/09_employee_my_attendance.png){width=85%}

![Employee tries to open an HR page → 403](screenshots/11_employee_blocked_403.png){width=60%}

![Employee tries to open someone else's salary slip → 403](screenshots/12_employee_other_slip_403.png){width=60%}

# 7. Real-world use and scaling

* **Where it fits:** a company with a few hundred staff can use this as is for monthly payroll runs, leave tracking and attendance reporting.
* **Larger firm:** import attendance from biometric/swipe systems through a batch job instead of manual entry; partition `attendance` by month; keep reports on a read replica; run payroll as a background job per department.
* **Rules as data:** move tax slabs, the 09:30 late cut-off and a public-holiday calendar into tables so HR can change them without editing procedures.
* **More roles:** add a Manager role (approve leave for own team), and an audit-log table filled by triggers for every salary change.
* **Row-level security:** MySQL has no built-in row-level security, so "own records only" is enforced by the application using the session id. At scale this can be strengthened with per-user views or an API layer that never exposes raw tables.

# 8. Limitations (honest notes)

* Working days are Monday–Friday only; there is no holiday calendar. Tax slabs are a simplified teaching model, not actual income-tax law.
* The employee-role database account can run the allowed procedures for any employee id; the restriction to *own* records is applied by the application layer.
* No CSRF protection, HTTPS or login rate-limiting; Flask's development server is used. These would be needed in production.
* Tested on MariaDB 10.11 (MySQL-compatible). The SQL uses standard MySQL 8 syntax, but it has not been run on a MySQL 8 server here.
