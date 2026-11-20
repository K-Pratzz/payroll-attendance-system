"""Builds the whole database by running the sql/ files in order (works on MySQL 8 and MariaDB).
Usage:  python setup_db.py          (set DB_ROOT_PASSWORD if your root user has one)"""
import glob, os, re, sys, getpass
import pymysql

def split_sql(text):
    """Tiny splitter that understands DELIMITER lines (needed for procedures/triggers)."""
    delim, buf, out = ";", [], []
    for line in text.splitlines():
        line = re.sub(r"\s--\s.*$", "", line)          # drop trailing "-- comment"
        s = line.strip()
        if s.upper().startswith("DELIMITER "):
            delim = s.split()[1]; continue
        if not s or s.startswith("--"):
            continue
        buf.append(line)
        if s.endswith(delim):
            stmt = "\n".join(buf).rstrip()
            out.append(stmt[: -len(delim)].rstrip()); buf = []
    return out

def run_setup(verbose=True):
    pw = os.environ.get("DB_ROOT_PASSWORD")
    if pw is None:
        pw = getpass.getpass("MySQL root password (Enter if none): ") if sys.stdin.isatty() else ""
    con = pymysql.connect(host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", 3306)),
                          user=os.environ.get("DB_ROOT_USER", "root"), password=pw, autocommit=True)
    cur = con.cursor()
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql")
    for path in sorted(glob.glob(os.path.join(base, "*.sql"))):
        stmts = split_sql(open(path, encoding="utf-8").read())
        for st in stmts:
            cur.execute(st)
        if verbose: print(f"ran {os.path.basename(path)} ({len(stmts)} statements)")
    con.close()

if __name__ == "__main__":
    run_setup()
    print("Database ready.")
