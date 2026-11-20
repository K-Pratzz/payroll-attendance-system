"""Payroll & Attendance - plain role-based web interface (Flask).
HR/Admin pages use the 'hr_app' database account; Employee pages use the read-only 'emp_app' account.
All business logic (validation, payroll, tax, reports) lives in the database (Phases 1-4)."""
import os, re, datetime as dt
from functools import wraps
import pymysql
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

DB = dict(host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", 3306)), database="payroll_db")
ACCOUNTS = {"hr": (os.environ.get("HR_DB_USER", "hr_app"), os.environ.get("HR_DB_PASS", "hr_pass_123")),
            "emp": (os.environ.get("EMP_DB_USER", "emp_app"), os.environ.get("EMP_DB_PASS", "emp_pass_123"))}


def connect(role, autocommit=True):
    user, pw = ACCOUNTS[role]
    return pymysql.connect(user=user, password=pw, cursorclass=pymysql.cursors.DictCursor, autocommit=autocommit, **DB)


def query(role, sql, args=()):
    con = connect(role)
    try:
        with con.cursor() as cur:
            cur.execute(sql, args); return cur.fetchall()
    finally:
        con.close()


def call(role, proc, args=()):
    con = connect(role)
    try:
        with con.cursor() as cur:
            cur.callproc(proc, args); return cur.fetchall()
    finally:
        con.close()


def nice_error(e):
    code, msg = (e.args + ("", ""))[:2]
    if code == 1062: return "Duplicate entry: a record for this already exists."
    if code in (3819, 4025): return "Value rejected by a check rule (e.g. salary must be positive, end date after start date)."
    if code == 1452: return "Referenced employee/department does not exist."
    if code in (1142, 1370, 1044): return "Access denied: your account is not allowed to do that."
    return msg


# ----------------------------------------------------------------- helpers
def month_arg():
    m = request.values.get("month", "")
    if not re.fullmatch(r"\d{4}-\d{2}", m):
        today = dt.date.today().replace(day=1); m = (today - dt.timedelta(days=1)).strftime("%Y-%m")
    try: dt.date.fromisoformat(m + "-01")
    except ValueError: abort(400)
    return m


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "emp_id" not in session: return redirect(url_for("login"))
        return f(*a, **k)
    return w


def hr_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if session.get("role") != "HR": abort(403)        # employees can never reach HR pages
        return f(*a, **k)
    return w


def page(title, columns, rows, **kw):
    return render_template("page.html", title=title, columns=columns, rows=rows, **kw)


def run_hr(action, ok_msg):
    """Run a write on the HR account; show the database's own error text if a trigger/constraint rejects it."""
    try:
        action(); flash(ok_msg, "ok")
    except pymysql.MySQLError as e:
        flash(nice_error(e), "error")


def employees_list():
    return query("hr", "SELECT emp_id, full_name FROM employee ORDER BY emp_id")


# ----------------------------------------------------------------- auth
@app.route("/")
def index():
    if "emp_id" not in session: return redirect(url_for("login"))
    return redirect(url_for("hr_home" if session["role"] == "HR" else "my_attendance"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        rows = call("emp", "auth_get_user", (request.form["email"].strip().lower(),))
        if rows and check_password_hash(rows[0]["password_hash"], request.form["password"]):
            session.clear(); session.update(emp_id=rows[0]["emp_id"], name=rows[0]["full_name"], role=rows[0]["role"])
            return redirect(url_for("index"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))


# ----------------------------------------------------------------- HR / Admin
@app.route("/hr")
@hr_required
def hr_home():
    counts = query("hr", "SELECT (SELECT COUNT(*) FROM employee) AS employees, (SELECT COUNT(*) FROM leave_request WHERE status='PENDING') AS pending_leaves, "
                         "(SELECT COUNT(*) FROM payroll) AS payroll_records")[0]
    return render_template("home.html", counts=counts)


@app.route("/hr/employees", methods=["GET", "POST"])
@hr_required
def hr_employees():
    if request.method == "POST":
        f = request.form
        def add():
            con = connect("hr", autocommit=False)               # one transaction: employee + first salary
            try:
                with con.cursor() as cur:
                    cur.execute("INSERT INTO employee (full_name,email,password_hash,role,designation,join_date,dept_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                                (f["full_name"], f["email"], generate_password_hash(f["password"]), f["role"], f["designation"], f["join_date"], f["dept_id"]))
                    cur.execute("INSERT INTO salary (emp_id,basic,hra,allowances,effective_from) VALUES (%s,%s,%s,%s,%s)",
                                (cur.lastrowid, f["basic"], f["hra"] or 0, f["allowances"] or 0, f["join_date"]))
                con.commit()
            except Exception:
                con.rollback(); raise                           # nothing is saved if either insert fails
            finally:
                con.close()
        run_hr(add, "Employee added.")
        return redirect(url_for("hr_employees"))
    rows = query("hr", "SELECT e.emp_id, e.full_name, e.email, e.role, e.designation, d.dept_name, e.join_date FROM employee e JOIN department d USING(dept_id) ORDER BY e.emp_id")
    cols = [("emp_id", "ID"), ("full_name", "Name"), ("email", "Email"), ("role", "Role"), ("designation", "Designation"), ("dept_name", "Department"), ("join_date", "Joined")]
    return page("Employees", cols, rows, form_tpl="f_employee.html", depts=query("hr", "SELECT * FROM department"))


@app.route("/hr/attendance", methods=["GET", "POST"])
@hr_required
def hr_attendance():
    if request.method == "POST":
        f = request.form
        run_hr(lambda: query("hr", "INSERT INTO attendance (emp_id,att_date,check_in,check_out) VALUES (%s,%s,%s,%s)",
                             (f["emp_id"], f["att_date"], f["check_in"], f["check_out"] or None)), "Attendance saved.")
        return redirect(url_for("hr_attendance", month=f["att_date"][:7]))
    m = month_arg()
    rows = query("hr", "SELECT e.full_name, a.att_date, a.check_in, a.check_out, a.hours_worked, IF(a.is_late,'Late','') AS remark "
                       "FROM v_attendance_detail a JOIN employee e USING(emp_id) WHERE a.att_date BETWEEN %s AND LAST_DAY(%s) ORDER BY a.att_date DESC, e.emp_id", (m + "-01", m + "-01"))
    cols = [("full_name", "Employee"), ("att_date", "Date"), ("check_in", "Check-in"), ("check_out", "Check-out"), ("hours_worked", "Hours"), ("remark", "Remark")]
    return page("Attendance", cols, rows, form_tpl="f_attendance.html", employees=employees_list(), month=m, show_month=True)


@app.route("/hr/leaves", methods=["GET", "POST"])
@hr_required
def hr_leaves():
    if request.method == "POST":
        f = request.form
        run_hr(lambda: query("hr", "INSERT INTO leave_request (emp_id,leave_type,start_date,end_date,status) VALUES (%s,%s,%s,%s,%s)",
                             (f["emp_id"], f["leave_type"], f["start_date"], f["end_date"], f["status"])), "Leave request saved.")
        return redirect(url_for("hr_leaves"))
    rows = query("hr", "SELECT l.leave_id, e.full_name, l.leave_type, l.start_date, l.end_date, l.status FROM leave_request l JOIN employee e USING(emp_id) ORDER BY l.start_date DESC")
    cols = [("full_name", "Employee"), ("leave_type", "Type"), ("start_date", "From"), ("end_date", "To"), ("status", "Status"), ("_leave", "Action")]
    return page("Leave requests", cols, rows, form_tpl="f_leave.html", employees=employees_list())


@app.route("/hr/leaves/<int:leave_id>/<action>", methods=["POST"])
@hr_required
def hr_leave_action(leave_id, action):
    if action not in ("approve", "reject"): abort(400)
    status = "APPROVED" if action == "approve" else "REJECTED"
    run_hr(lambda: query("hr", "UPDATE leave_request SET status=%s WHERE leave_id=%s", (status, leave_id)), f"Leave {status.lower()}.")
    return redirect(url_for("hr_leaves"))


@app.route("/hr/salary", methods=["GET", "POST"])
@hr_required
def hr_salary():
    if request.method == "POST":
        f = request.form
        run_hr(lambda: call("hr", "update_salary", (f["emp_id"], f["basic"], f["hra"] or 0, f["allowances"] or 0, f["effective_from"])), "Salary structure saved.")
        return redirect(url_for("hr_salary"))
    rows = query("hr", "SELECT e.full_name, s.basic, s.hra, s.allowances, s.basic+s.hra+s.allowances AS total, s.effective_from FROM salary s JOIN employee e USING(emp_id) "
                       "WHERE s.effective_from = (SELECT MAX(effective_from) FROM salary WHERE emp_id = s.emp_id) ORDER BY e.emp_id")
    cols = [("full_name", "Employee"), ("basic", "Basic"), ("hra", "HRA"), ("allowances", "Allowances"), ("total", "Monthly gross"), ("effective_from", "Effective from")]
    return page("Salary structures (current)", cols, rows, form_tpl="f_salary.html", employees=employees_list())


@app.route("/hr/payroll", methods=["GET", "POST"])
@hr_required
def hr_payroll():
    m = month_arg()
    if request.method == "POST":
        done, skipped = 0, []
        for e in employees_list():
            try:
                call("hr", "generate_payroll", (e["emp_id"], m + "-01")); done += 1
            except pymysql.MySQLError as ex:
                if ex.args[0] != 1062: skipped.append(f"{e['full_name']}: {nice_error(ex)}")   # already generated is not an error here
        flash(f"Payroll generated for {done} employee(s) for {m}." + (" Skipped: " + "; ".join(skipped) if skipped else ""), "ok")
        return redirect(url_for("hr_payroll", month=m))
    rows = query("hr", "SELECT p.emp_id, e.full_name, p.working_days, p.days_present, p.leave_days, p.earned_gross, p.tax, p.net_pay "
                       "FROM payroll p JOIN employee e USING(emp_id) WHERE p.pay_month=%s ORDER BY p.emp_id", (m + "-01",))
    for r in rows: r["month"] = m
    cols = [("full_name", "Employee"), ("working_days", "Working days"), ("days_present", "Present"), ("leave_days", "Leave"),
            ("earned_gross", "Gross earned"), ("tax", "Tax"), ("net_pay", "Net pay"), ("_slip", "Slip")]
    return page("Payroll", cols, rows, form_tpl="f_payroll.html", month=m, show_month=True)


@app.route("/hr/reports/attendance")
@hr_required
def rpt_attendance():
    m = month_arg()
    rows = call("hr", "rpt_monthly_attendance", (m + "-01",))
    cols = [("full_name", "Employee"), ("dept_name", "Department"), ("working_days", "Working days"), ("days_present", "Present"),
            ("leave_days", "Leave"), ("days_absent", "Absent"), ("late_marks", "Late marks")]
    return page("Monthly attendance summary", cols, rows, month=m, show_month=True)


@app.route("/hr/reports/late")
@hr_required
def rpt_late():
    m = month_arg()
    rows = call("hr", "rpt_late_marks", (m + "-01",))
    cols = [("full_name", "Employee"), ("att_date", "Date"), ("check_in", "Check-in"), ("minutes_late", "Minutes late (after 09:30)")]
    return page("Late-marks report", cols, rows, month=m, show_month=True)


# ----------------------------------------------------------------- salary slip (HR: anyone, Employee: only own)
@app.route("/slip/<int:emp_id>/<month>")
@login_required
def slip(emp_id, month):
    if session["role"] != "HR" and emp_id != session["emp_id"]: abort(403)
    if not re.fullmatch(r"\d{4}-\d{2}", month): abort(400)
    role = "hr" if session["role"] == "HR" else "emp"
    rows = call(role, "rpt_salary_slip", (emp_id, month + "-01"))
    if not rows: abort(404)
    return render_template("slip.html", s=rows[0], month=month)


# ----------------------------------------------------------------- Employee (read-only, own records only)
@app.route("/me")
@login_required
def my_attendance():
    m = month_arg()
    rows = call("emp", "emp_attendance", (session["emp_id"], m + "-01"))      # id always comes from the session
    cols = [("att_date", "Date"), ("check_in", "Check-in"), ("check_out", "Check-out"), ("hours_worked", "Hours"), ("remark", "Remark")]
    return page("My attendance", cols, rows, month=m, show_month=True)


@app.route("/me/leaves")
@login_required
def my_leaves():
    rows = call("emp", "emp_leaves", (session["emp_id"],))
    cols = [("leave_type", "Type"), ("start_date", "From"), ("end_date", "To"), ("status", "Status")]
    return page("My leaves", cols, rows)


@app.route("/me/payslips")
@login_required
def my_payslips():
    rows = call("emp", "emp_payslips", (session["emp_id"],))
    for r in rows: r["emp_id"] = session["emp_id"]; r["month"] = r["pay_month"].strftime("%Y-%m")
    cols = [("month", "Month"), ("earned_gross", "Gross earned"), ("tax", "Tax"), ("net_pay", "Net pay"), ("_slip", "Slip")]
    return page("My salary slips", cols, rows)


@app.errorhandler(pymysql.err.OperationalError)
def db_down(e):
    return render_template("page.html", title="Database not reachable", columns=[], rows=[],
        note="Cannot connect to the database. Check that MySQL is running and that you ran 'python setup_db.py' (details: %s)" % (e.args[1] if len(e.args) > 1 else e)), 500


@app.errorhandler(403)
def forbidden(e):
    return render_template("page.html", title="403 - Access denied", columns=[], rows=[], note="You are not allowed to view this page."), 403


if __name__ == "__main__":
    app.run(debug=False, port=5000)
