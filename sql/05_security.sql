-- ===========================================================================
-- PHASE 4 : Role-based access control at database level
--   hr_app  : HR / Admin  -> full access to payroll_db
--   emp_app : Employee    -> NO direct table access and NO write access; it may only
--             EXECUTE the read-only procedures below (the app passes the logged-in
--             employee's own id, so an employee only ever sees their own records).
-- ===========================================================================
CREATE USER IF NOT EXISTS 'hr_app'@'%'  IDENTIFIED BY 'hr_pass_123';
CREATE USER IF NOT EXISTS 'emp_app'@'%' IDENTIFIED BY 'emp_pass_123';
CREATE USER IF NOT EXISTS 'hr_app'@'localhost'  IDENTIFIED BY 'hr_pass_123';
CREATE USER IF NOT EXISTS 'emp_app'@'localhost' IDENTIFIED BY 'emp_pass_123';

GRANT ALL PRIVILEGES ON payroll_db.* TO 'hr_app'@'%';
GRANT ALL PRIVILEGES ON payroll_db.* TO 'hr_app'@'localhost';

GRANT EXECUTE ON PROCEDURE payroll_db.auth_get_user      TO 'emp_app'@'%';
GRANT EXECUTE ON PROCEDURE payroll_db.emp_attendance     TO 'emp_app'@'%';
GRANT EXECUTE ON PROCEDURE payroll_db.emp_leaves         TO 'emp_app'@'%';
GRANT EXECUTE ON PROCEDURE payroll_db.emp_payslips       TO 'emp_app'@'%';
GRANT EXECUTE ON PROCEDURE payroll_db.rpt_salary_slip    TO 'emp_app'@'%';
GRANT EXECUTE ON PROCEDURE payroll_db.auth_get_user      TO 'emp_app'@'localhost';
GRANT EXECUTE ON PROCEDURE payroll_db.emp_attendance     TO 'emp_app'@'localhost';
GRANT EXECUTE ON PROCEDURE payroll_db.emp_leaves         TO 'emp_app'@'localhost';
GRANT EXECUTE ON PROCEDURE payroll_db.emp_payslips       TO 'emp_app'@'localhost';
GRANT EXECUTE ON PROCEDURE payroll_db.rpt_salary_slip    TO 'emp_app'@'localhost';
FLUSH PRIVILEGES;
