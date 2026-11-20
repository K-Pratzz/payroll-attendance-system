"""Phase 3: EXPLAIN + timing of the late-marks report BEFORE and AFTER adding the index.
Uses a throw-away database payroll_perf (same attendance table structure, ~100k rows) so the effect is visible."""
import os, time, random, datetime as dt, pymysql

pw = os.environ.get("DB_ROOT_PASSWORD", "")
con = pymysql.connect(host=os.environ.get("DB_HOST", "localhost"), user=os.environ.get("DB_ROOT_USER", "root"),
                      password=pw, autocommit=True)
cur = con.cursor()
cur.execute("DROP DATABASE IF EXISTS payroll_perf"); cur.execute("CREATE DATABASE payroll_perf"); cur.execute("USE payroll_perf")
cur.execute("CREATE TABLE attendance LIKE payroll_db.attendance")      # copies columns + unique key (no FK, no triggers)
cur.execute("DROP INDEX idx_att_date_checkin ON attendance")           # start in the 'before' state

rnd = random.Random(5); rows = []; d = dt.date(2025, 1, 1)
while d <= dt.date(2026, 10, 31):
    if d.weekday() < 5:
        for e in range(1, 201):
            m = rnd.randint(530, 590) if rnd.random() > .15 else rnd.randint(571, 600)
            rows.append((e, d, f"{m // 60:02d}:{m % 60:02d}:00", "18:00:00"))
    d += dt.timedelta(days=1)
cur.executemany("INSERT INTO attendance (emp_id, att_date, check_in, check_out) VALUES (%s,%s,%s,%s)", rows)
cur.execute("ANALYZE TABLE attendance")
cur.fetchall()

Q = ("SELECT emp_id, att_date, check_in FROM attendance "
     "WHERE att_date BETWEEN '2026-10-01' AND '2026-10-31' AND check_in > '09:30:00' ORDER BY emp_id, att_date")
def measure(label):
    cur.execute("EXPLAIN " + Q); cols = [c[0] for c in cur.description]; plan = dict(zip(cols, cur.fetchone()))
    t = []
    for _ in range(15):
        s = time.perf_counter(); cur.execute(Q); n = len(cur.fetchall()); t.append((time.perf_counter() - s) * 1000)
    t.sort(); med = t[len(t) // 2]
    plan['rows'] = int(plan['rows'] or 0)
    return (f"{label}\n  access type : {plan['type']}\n  index used  : {plan['key']}\n  rows examined (estimate): {plan['rows']}\n"
            f"  Extra       : {plan['Extra']}\n  result rows : {n}\n  median runtime over 15 runs: {med:.2f} ms\n"), plan['rows'], med

b, r1, t1 = measure("BEFORE index (full table scan expected)")
cur.execute("CREATE INDEX idx_att_date_checkin ON attendance (att_date, check_in)"); cur.execute("ANALYZE TABLE attendance"); cur.fetchall()
a, r2, t2 = measure("AFTER  CREATE INDEX idx_att_date_checkin ON attendance (att_date, check_in)")
txt = (f"Late-marks report on {len(rows):,} attendance rows (200 employees x 22 months)\n\nQuery:\n  {Q}\n\n{b}\n{a}\n"
       f"Improvement: rows examined {r1:,} -> {r2:,}  ({r1 / max(r2, 1):.1f}x fewer), runtime {t1:.2f} ms -> {t2:.2f} ms ({t1 / t2:.1f}x faster)\n")
open("docs/query_plan_comparison.txt", "w").write(txt); print(txt)
cur.execute("DROP DATABASE payroll_perf")
