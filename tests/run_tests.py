"""Phase 4 test suite: valid / invalid / boundary / security cases against the real database and web app.
Run:  python tests/run_tests.py     (rebuilds the database first and again at the end)
Writes docs/TEST_RESULTS.md"""
import os, sys, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pymysql
from setup_db import run_setup
import app as webapp

run_setup(verbose=False)
results = []

def connect(user, pw):
    return pymysql.connect(host=os.environ.get("DB_HOST", "localhost"), user=user, password=pw, database="payroll_db",
                           autocommit=True, cursorclass=pymysql.cursors.DictCursor)
HR = connect("hr_app", "hr_pass_123"); EMP = connect("emp_app", "emp_pass_123")

def sql(con, q, a=()):
    with con.cursor() as c:
        c.execute(q, a); return c.fetchall()
def call(con, p, a=()):
    with con.cursor() as c:
        c.callproc(p, a); return c.fetchall()
def scalar(q, a=()):
    return list(sql(HR, q, a)[0].values())[0]

def rec(tid, kind, desc, expected, ok, actual):
    results.append((tid, kind, desc, expected, "PASS" if ok else "FAIL", str(actual).replace("|", "/").replace("\n", " ")[:110]))
def t_ok(tid, kind, desc, fn, check=None):
    try:
        r = fn(); good = True if check is None else check(r)
        rec(tid, kind, desc, "Accepted", good, "Accepted" if good else f"Unexpected result {r}")
    except Exception as e: rec(tid, kind, desc, "Accepted", False, e)
def t_err(tid, kind, desc, fn, contains):
    try: fn(); rec(tid, kind, desc, f"Rejected ({contains})", False, "No error raised")
    except pymysql.MySQLError as e: rec(tid, kind, desc, f"Rejected ({contains})", contains.lower() in str(e.args[1]).lower(), e.args[1])

def new_emp(name, join="2025-01-06", salary=True):
    sql(HR, "INSERT INTO employee (full_name,email,password_hash,role,designation,join_date,dept_id) VALUES (%s,%s,'x','EMPLOYEE','Tester',%s,1)",
        (name, name.lower().replace(" ", ".") + "@t.com", join))
    e = scalar("SELECT MAX(emp_id) FROM employee")
    if salary: sql(HR, "INSERT INTO salary (emp_id,basic,hra,allowances,effective_from) VALUES (%s,40000,10000,0,%s)", (e, join))
    return e

# ---------------------------------------------------------------- Attendance triggers
t_ok("T01", "Valid", "Mark attendance for a working day", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in,check_out) VALUES (3,'2026-11-02','09:10','18:00')"))
t_err("T02", "Invalid", "Duplicate attendance entry (same employee, same day)", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (3,'2026-11-02','09:00')"), "Duplicate")
t_err("T03", "Invalid", "Check-out earlier than check-in", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in,check_out) VALUES (3,'2026-11-03','10:00','09:00')"), "after check-in")
t_err("T04", "Boundary", "Check-out equal to check-in", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in,check_out) VALUES (3,'2026-11-03','10:00','10:00')"), "after check-in")
t_err("T05", "Invalid", "Attendance in the future", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (3,'2027-01-04','09:00')"), "future")
t_err("T06", "Invalid", "Attendance on a Saturday", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (3,'2026-11-07','09:00')"), "weekend")
t_err("T07", "Boundary", "Attendance the day before the employee joined (Arjun joined 2025-07-14)", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (8,'2025-07-11','09:00')"), "joining date")
t_err("T08", "Invalid", "Attendance on a day of approved leave (Rohan, 2026-08-17)", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (2,'2026-08-17','09:00')"), "approved leave")
t_ok("T09", "Boundary", "Attendance with no check-out yet (open entry)", lambda: sql(HR, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (3,'2026-11-04','09:00')"))
# ---------------------------------------------------------------- Leave triggers
t_err("T10", "Invalid", "Leave end date before start date", lambda: sql(HR, "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date) VALUES (3,'CASUAL','2026-11-10','2026-11-09')"), "before start")
t_err("T11", "Invalid", "New leave overlapping an approved leave (Anita 8-10 Sep, new 10-12 Sep)", lambda: sql(HR, "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date) VALUES (3,'CASUAL','2026-09-10','2026-09-12')"), "overlap")
t_err("T12", "Boundary", "Single-day leave exactly on the last day of an approved leave", lambda: sql(HR, "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date) VALUES (3,'CASUAL','2026-09-10','2026-09-10')"), "overlap")
t_ok("T13", "Boundary", "Single-day leave the day after an approved leave (start = end)", lambda: sql(HR, "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date) VALUES (3,'CASUAL','2026-09-11','2026-09-11')"))
t_ok("T14", "Valid", "Overlap with a REJECTED leave is allowed (Pooja's rejected 24 Aug request)", lambda: sql(HR, "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date) VALUES (7,'CASUAL','2026-08-24','2026-08-24')"))
d = scalar("SELECT MIN(att_date) FROM attendance WHERE emp_id=4 AND att_date >= '2026-10-01'")
t_err("T15", "Invalid", "Approve a leave on a day that already has attendance", lambda: (sql(HR, "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date,status) VALUES (4,'SICK',%s,%s,'PENDING')", (d, d)),
      sql(HR, "UPDATE leave_request SET status='APPROVED' WHERE leave_id=(SELECT MAX(l.leave_id) FROM (SELECT leave_id FROM leave_request) l)")), "Attendance already recorded")
# ---------------------------------------------------------------- Salary & transactions
e1 = new_emp("Test One", salary=False)
t_err("T16", "Invalid", "Negative basic salary", lambda: call(HR, "update_salary", (e1, -5000, 0, 0, "2026-01-01")), "ck_basic")
t_err("T17", "Boundary", "Zero basic salary", lambda: call(HR, "update_salary", (e1, 0, 0, 0, "2026-01-01")), "ck_basic")
t_ok("T18", "Boundary", "Smallest positive basic salary (0.01)", lambda: call(HR, "update_salary", (e1, 0.01, 0, 0, "2026-01-01")))
t_err("T19", "Invalid", "Negative HRA", lambda: call(HR, "update_salary", (2, 70000, -1, 0, "2026-12-01")), "ck_hra")
before = scalar("SELECT COUNT(*) FROM salary WHERE emp_id=5")
t_err("T20", "Transaction", "Salary cut of more than 50% is refused", lambda: call(HR, "update_salary", (5, 10000, 1000, 0, "2026-12-01")), "50 percent")
after = scalar("SELECT COUNT(*) FROM salary WHERE emp_id=5")
rec("T21", "Transaction", "ROLLBACK check: the refused salary row was NOT left behind", "Row count unchanged", before == after, f"rows before={before}, after={after}")
t_err("T22", "Invalid", "Two salary structures with the same effective date", lambda: call(HR, "update_salary", (2, 80000, 0, 0, "2026-10-01")), "Duplicate")
# tax boundaries
for tid, g, exp in [("T23", 0, 0), ("T24", 25000, 0), ("T25", 25001, 0.05), ("T26", 50000, 1250), ("T27", 100000, 6250), ("T28", 120000, 10250)]:
    v = float(scalar("SELECT calc_tax(%s)", (g,)))
    rec(tid, "Boundary" if g in (25000, 50000, 100000) else "Valid", f"Tax on monthly gross {g:,}", f"{exp}", abs(v - exp) < 0.005, v)
t_err("T29", "Invalid", "Tax on a negative gross", lambda: sql(HR, "SELECT calc_tax(-1)"), "negative")
# ---------------------------------------------------------------- Payroll
cnt = scalar("SELECT COUNT(*) FROM payroll")
t_err("T30", "Invalid", "Generate payroll twice for the same employee/month", lambda: call(HR, "generate_payroll", (2, "2026-08-01")), "Duplicate")
rec("T31", "Transaction", "ROLLBACK check: duplicate attempt added no payroll row", "Row count unchanged", cnt == scalar("SELECT COUNT(*) FROM payroll"), "unchanged")
t_err("T32", "Invalid", "Payroll for an employee that does not exist", lambda: call(HR, "generate_payroll", (9999, "2026-10-01")), "does not exist")
t_err("T33", "Invalid", "Payroll for a future month", lambda: call(HR, "generate_payroll", (2, "2027-03-01")), "future")
e2 = new_emp("Test Two", salary=False)
t_err("T34", "Invalid", "Payroll for an employee with no salary structure", lambda: call(HR, "generate_payroll", (e2, "2026-10-01")), "No salary")
e3 = new_emp("Test Three", join="2026-10-20")
t_err("T35", "Boundary", "Payroll for a month before the employee joined", lambda: call(HR, "generate_payroll", (e3, "2026-09-01")), "not joined")
t_ok("T36", "Boundary", "Payroll for the joining month (pro-rated, all days unpaid -> 0 net)", lambda: call(HR, "generate_payroll", (e3, "2026-10-01")),
     lambda r: float(scalar("SELECT net_pay FROM payroll WHERE emp_id=%s AND pay_month='2026-10-01'", (e3,))) == 0.0)
# independent recomputation of every sample payroll row
bad = 0
for p in sql(HR, "SELECT * FROM payroll WHERE emp_id <= 12"):
    s, e = p["pay_month"], (p["pay_month"] + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    wd = sum(1 for i in range((e - s).days + 1) if (s + dt.timedelta(i)).weekday() < 5)
    pres = scalar("SELECT COUNT(*) FROM attendance WHERE emp_id=%s AND att_date BETWEEN %s AND %s", (p["emp_id"], s, e))
    lv = 0
    for i in range((e - s).days + 1):
        day = s + dt.timedelta(i)
        if day.weekday() < 5 and scalar("SELECT COUNT(*) FROM leave_request WHERE emp_id=%s AND status='APPROVED' AND %s BETWEEN start_date AND end_date", (p["emp_id"], day)): lv += 1
    g = float(scalar("SELECT basic+hra+allowances FROM salary WHERE emp_id=%s AND effective_from<=%s ORDER BY effective_from DESC LIMIT 1", (p["emp_id"], e)))
    earned = round(g * min(pres + lv, wd) / wd + 1e-9, 2)
    tax = 0.05 * (min(earned, 50000) - 25000) if earned > 25000 else 0
    tax += 0.10 * (min(earned, 100000) - 50000) if earned > 50000 else 0
    tax += 0.20 * (earned - 100000) if earned > 100000 else 0
    if abs(float(p["earned_gross"]) - earned) > 0.011 or abs(float(p["tax"]) - round(tax, 2)) > 0.011 or abs(float(p["net_pay"]) - (earned - round(tax, 2))) > 0.011: bad += 1
rec("T37", "Valid", "Independent Python recomputation of all 36 sample payroll rows (gross, tax, net)", "0 mismatches", bad == 0, f"{bad} mismatches")
# ---------------------------------------------------------------- Database RBAC
t_err("T38", "Security", "Employee account tries to INSERT attendance", lambda: sql(EMP, "INSERT INTO attendance (emp_id,att_date,check_in) VALUES (3,'2026-11-05','09:00')"), "denied")
t_err("T39", "Security", "Employee account tries to UPDATE a salary", lambda: sql(EMP, "UPDATE salary SET basic=999999 WHERE emp_id=3"), "denied")
t_err("T40", "Security", "Employee account tries to DELETE payroll", lambda: sql(EMP, "DELETE FROM payroll"), "denied")
t_err("T41", "Security", "Employee account tries to read the employee table directly", lambda: sql(EMP, "SELECT * FROM employee"), "denied")
t_err("T42", "Security", "Employee account tries to run generate_payroll", lambda: call(EMP, "generate_payroll", (2, "2026-10-01")), "denied")
t_ok("T43", "Valid", "Employee account may read payslip list through the allowed procedure", lambda: call(EMP, "emp_payslips", (2,)), lambda r: len(r) == 3)
# ---------------------------------------------------------------- Web application
def client(email=None, pw=None):
    c = webapp.app.test_client()
    if email: c.post("/login", data=dict(email=email, password=pw))
    return c
c = client(); r = c.get("/hr")
rec("T44", "Security", "Not logged in: open /hr", "Redirect to login", r.status_code == 302 and "/login" in r.location, f"{r.status_code} -> {r.location}")
r = c.post("/login", data=dict(email="hr@techcorp.com", password="wrong"), follow_redirects=True)
rec("T45", "Invalid", "Login with wrong password", "Error message, no session", b"Invalid email or password" in r.data, "message shown")
r = c.post("/login", data=dict(email="' OR '1'='1", password="x' OR '1'='1"), follow_redirects=True)
rec("T46", "Security", "SQL-injection text in login form", "Login fails", b"Invalid email or password" in r.data, "login refused (parameterised query)")
emp = client("rohan@techcorp.com", "emp123")
rec("T47", "Security", "Employee opens HR page /hr/employees", "403", emp.get("/hr/employees").status_code == 403, emp.get("/hr/employees").status_code)
rec("T48", "Security", "Employee opens HR report /hr/reports/late", "403", emp.get("/hr/reports/late").status_code == 403, emp.get("/hr/reports/late").status_code)
rec("T49", "Security", "Employee tries to approve a leave (POST)", "403", emp.post("/hr/leaves/6/approve").status_code == 403, emp.post("/hr/leaves/6/approve").status_code)
rec("T50", "Security", "Employee (Rohan) opens another employee's slip (/slip/3/...)", "403", emp.get("/slip/3/2026-10").status_code == 403, emp.get("/slip/3/2026-10").status_code)
r = emp.get("/slip/2/2026-10")
rec("T51", "Valid", "Employee opens own slip", "200 with own name only", r.status_code == 200 and b"Rohan Verma" in r.data, r.status_code)
a, b = emp.get("/me/payslips").data, emp.get("/me/payslips?emp_id=3").data
rec("T52", "Security", "Employee adds ?emp_id=3 to own page to see someone else's data", "Same own data returned", a == b, "id taken from session, parameter ignored")
hr = client("hr@techcorp.com", "admin123")
rec("T53", "Valid", "HR opens any employee's slip", "200", hr.get("/slip/3/2026-10").status_code == 200, 200)
n0 = scalar("SELECT COUNT(*) FROM employee")
r = hr.post("/hr/employees", data=dict(full_name="Bad Pay", email="bad@t.com", password="p", role="EMPLOYEE", designation="X", dept_id=1, join_date="2026-11-01", basic="-100", hra="0", allowances="0"), follow_redirects=True)
rec("T54", "Transaction", "HR adds employee with negative salary: whole insert rolled back", "Error shown, employee NOT created", b"check rule" in r.data and scalar("SELECT COUNT(*) FROM employee") == n0, "no employee row left")
r = hr.post("/hr/employees", data=dict(full_name="Good Hire", email="good@t.com", password="p", role="EMPLOYEE", designation="X", dept_id=1, join_date="2026-11-01", basic="30000", hra="0", allowances="0"), follow_redirects=True)
rec("T55", "Valid", "HR adds a valid employee (employee + salary committed together)", "Created with salary", b"Employee added" in r.data and scalar("SELECT COUNT(*) FROM salary s JOIN employee e USING(emp_id) WHERE e.email='good@t.com'") == 1, "committed")
r = hr.post("/hr/employees", data=dict(full_name="Dup", email="good@t.com", password="p", role="EMPLOYEE", designation="X", dept_id=1, join_date="2026-11-01", basic="30000"), follow_redirects=True)
rec("T56", "Invalid", "HR adds employee with an email that already exists", "Duplicate message", b"Duplicate entry" in r.data, "message shown")
r = hr.post("/hr/leaves", data=dict(emp_id=3, leave_type="CASUAL", start_date="2026-09-09", end_date="2026-09-09", status="PENDING"), follow_redirects=True)
rec("T57", "Invalid", "HR adds leave overlapping approved leave through the UI", "Trigger message shown", b"overlap" in r.data, "message shown")
r = hr.post("/hr/payroll?month=2026-10", follow_redirects=True)
rec("T58", "Valid", "HR runs 'generate payroll' again for a month already done", "No duplicates created", scalar("SELECT COUNT(*) FROM payroll WHERE pay_month='2026-10-01' AND emp_id<=12") == 12, "12 records, none duplicated")

# ---------------------------------------------------------------- write results
passed = sum(1 for r in results if r[4] == "PASS")
os.makedirs("docs", exist_ok=True)
with open("docs/TEST_RESULTS.md", "w", encoding="utf-8") as f:
    f.write(f"# Test results: {passed}/{len(results)} passed\n\n| ID | Type | Test case | Expected | Result | Actual output |\n|---|---|---|---|---|---|\n")
    for r in results: f.write("| " + " | ".join(r) + " |\n")
for r in results: print(r[0], r[4], "-", r[2], "->", r[5][:70])
print(f"\n{passed}/{len(results)} passed")
run_setup(verbose=False)          # restore clean sample data
sys.exit(0 if passed == len(results) else 1)
