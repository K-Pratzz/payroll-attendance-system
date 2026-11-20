# Test results: 58/58 passed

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
