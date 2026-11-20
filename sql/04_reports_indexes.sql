-- ===========================================================================
-- PHASE 3 : Reports (as stored procedures) and indexes
-- ===========================================================================
USE payroll_db;

-- Convenience view: one row per attendance day with lateness (office starts 09:00, grace till 09:30)
CREATE OR REPLACE VIEW v_attendance_detail AS
SELECT att_id, emp_id, att_date, check_in, check_out,
       (check_in > '09:30:00') AS is_late,
       CASE WHEN check_in > '09:30:00' THEN TIMESTAMPDIFF(MINUTE, '09:30:00', check_in) ELSE 0 END AS minutes_late,
       CASE WHEN check_out IS NULL THEN NULL ELSE ROUND(TIMESTAMPDIFF(MINUTE, check_in, check_out) / 60, 2) END AS hours_worked
FROM attendance;

DELIMITER //

-- login lookup
CREATE PROCEDURE auth_get_user(IN p_email VARCHAR(100))
BEGIN
    SELECT emp_id, full_name, role, password_hash FROM employee WHERE email = p_email;
END//

-- REPORT 1: monthly attendance summary for everybody
CREATE PROCEDURE rpt_monthly_attendance(IN p_month DATE)
BEGIN
    DECLARE s DATE DEFAULT DATE_FORMAT(p_month, '%Y-%m-01');
    SELECT e.emp_id, e.full_name, d.dept_name,
           working_days(s, LAST_DAY(s))                       AS working_days,
           COALESCE(a.days_present, 0)                        AS days_present,
           leave_days(e.emp_id, s, LAST_DAY(s))               AS leave_days,
           working_days(s, LAST_DAY(s)) - COALESCE(a.days_present, 0)
               - leave_days(e.emp_id, s, LAST_DAY(s))         AS days_absent,
           COALESCE(a.late_marks, 0)                          AS late_marks
    FROM employee e
    JOIN department d ON d.dept_id = e.dept_id
    LEFT JOIN (SELECT emp_id, COUNT(*) AS days_present, SUM(is_late) AS late_marks
               FROM v_attendance_detail
               WHERE att_date BETWEEN s AND LAST_DAY(s)
               GROUP BY emp_id) a ON a.emp_id = e.emp_id
    WHERE e.join_date <= LAST_DAY(s)
    ORDER BY e.emp_id;
END//

-- REPORT 2: late-marks report (every late arrival in the month)
CREATE PROCEDURE rpt_late_marks(IN p_month DATE)
BEGIN
    DECLARE s DATE DEFAULT DATE_FORMAT(p_month, '%Y-%m-01');
    SELECT e.emp_id, e.full_name, a.att_date, a.check_in, a.minutes_late
    FROM v_attendance_detail a
    JOIN employee e ON e.emp_id = a.emp_id
    WHERE a.att_date BETWEEN s AND LAST_DAY(s) AND a.check_in > '09:30:00'
    ORDER BY e.emp_id, a.att_date;
END//

-- REPORT 3: salary slip of one employee for one month
CREATE PROCEDURE rpt_salary_slip(IN p_emp INT, IN p_month DATE)
BEGIN
    DECLARE s DATE DEFAULT DATE_FORMAT(p_month, '%Y-%m-01');
    SELECT e.emp_id, e.full_name, e.designation, d.dept_name, p.pay_month,
           p.working_days, p.days_present, p.leave_days,
           (p.working_days - p.days_present - p.leave_days) AS days_absent,
           sal.basic, sal.hra, sal.allowances, p.monthly_gross,
           p.earned_gross, p.tax, p.net_pay
    FROM payroll p
    JOIN employee e   ON e.emp_id = p.emp_id
    JOIN department d ON d.dept_id = e.dept_id
    JOIN salary sal   ON sal.emp_id = p.emp_id
         AND sal.effective_from = (SELECT MAX(effective_from) FROM salary
                                   WHERE emp_id = p.emp_id AND effective_from <= LAST_DAY(s))
    WHERE p.emp_id = p_emp AND p.pay_month = s;
END//

-- Per-employee read helpers (used by the Employee role)
CREATE PROCEDURE emp_attendance(IN p_emp INT, IN p_month DATE)
BEGIN
    DECLARE s DATE DEFAULT DATE_FORMAT(p_month, '%Y-%m-01');
    SELECT att_date, check_in, check_out, hours_worked, IF(is_late, 'Late', '') AS remark
    FROM v_attendance_detail
    WHERE emp_id = p_emp AND att_date BETWEEN s AND LAST_DAY(s)
    ORDER BY att_date;
END//

CREATE PROCEDURE emp_leaves(IN p_emp INT)
BEGIN
    SELECT leave_id, leave_type, start_date, end_date, status
    FROM leave_request WHERE emp_id = p_emp ORDER BY start_date DESC;
END//

CREATE PROCEDURE emp_payslips(IN p_emp INT)
BEGIN
    SELECT pay_month, earned_gross, tax, net_pay FROM payroll WHERE emp_id = p_emp ORDER BY pay_month DESC;
END//

DELIMITER ;

-- Indexes on the columns the reports filter / join on
CREATE INDEX idx_att_date_checkin ON attendance (att_date, check_in);       -- late-marks + monthly summary
CREATE INDEX idx_leave_lookup     ON leave_request (emp_id, status, start_date, end_date);  -- leave_days(), overlap trigger
CREATE INDEX idx_payroll_month    ON payroll (pay_month);                    -- payroll listing per month
