"""Resets the demo logins: HR -> admin123, all other employees -> emp123.  Run: python reset_demo_passwords.py"""
import os, sys, getpass, pymysql
from werkzeug.security import generate_password_hash
pw = os.environ.get("DB_ROOT_PASSWORD")
if pw is None: pw = getpass.getpass("MySQL root password (Enter if none): ")
con = pymysql.connect(host=os.environ.get("DB_HOST", "localhost"), user=os.environ.get("DB_ROOT_USER", "root"), password=pw, database="payroll_db", autocommit=True)
cur = con.cursor()
cur.execute("UPDATE employee SET password_hash=%s WHERE role='HR'", (generate_password_hash("admin123"),))
cur.execute("UPDATE employee SET password_hash=%s WHERE role='EMPLOYEE'", (generate_password_hash("emp123"),))
cur.execute("SELECT email, role FROM employee WHERE role='HR'"); print("HR accounts:", cur.fetchall())
print("Done. HR password = admin123, employees = emp123")
