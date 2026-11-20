-- ===========================================================================
-- PHASE 2 : Functions, stored procedures and triggers
-- (run after 01_schema.sql; DELIMITER // is used so bodies can contain ;)
-- ===========================================================================
USE payroll_db;
DELIMITER //

-- ---------- helper functions ------------------------------------------------
-- Mon-Fri days between two dates (weekends only; no holiday calendar)
CREATE FUNCTION working_days(p_start DATE, p_end DATE) RETURNS INT DETERMINISTIC
BEGIN
    DECLARE d DATE DEFAULT p_start;
    DECLARE n INT  DEFAULT 0;
    WHILE d <= p_end DO
        IF DAYOFWEEK(d) NOT IN (1, 7) THEN SET n = n + 1; END IF;
        SET d = DATE_ADD(d, INTERVAL 1 DAY);
    END WHILE;
    RETURN n;
END//

-- Weekdays covered by APPROVED leave inside [p_start, p_end]
CREATE FUNCTION leave_days(p_emp INT, p_start DATE, p_end DATE) RETURNS INT READS SQL DATA
BEGIN
    DECLARE d DATE DEFAULT p_start;
    DECLARE n INT  DEFAULT 0;
    WHILE d <= p_end DO
        IF DAYOFWEEK(d) NOT IN (1, 7) AND EXISTS (
               SELECT 1 FROM leave_request
               WHERE emp_id = p_emp AND status = 'APPROVED'
                 AND d BETWEEN start_date AND end_date) THEN
            SET n = n + 1;
        END IF;
        SET d = DATE_ADD(d, INTERVAL 1 DAY);
    END WHILE;
    RETURN n;
END//

-- Progressive monthly tax slabs:
--   up to 25,000 : 0%   25,000-50,000 : 5%   50,000-1,00,000 : 10%   above : 20%
CREATE FUNCTION calc_tax(p_gross DECIMAL(10,2)) RETURNS DECIMAL(10,2) DETERMINISTIC
BEGIN
    DECLARE t DECIMAL(12,4) DEFAULT 0;
    IF p_gross < 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Gross salary cannot be negative';
    END IF;
    IF p_gross > 25000  THEN SET t = t + 0.05 * (LEAST(p_gross, 50000)  - 25000); END IF;
    IF p_gross > 50000  THEN SET t = t + 0.10 * (LEAST(p_gross, 100000) - 50000); END IF;
    IF p_gross > 100000 THEN SET t = t + 0.20 * (p_gross - 100000); END IF;
    RETURN ROUND(t, 2);
END//

-- ---------- validation procedures (called from the triggers) ---------------
CREATE PROCEDURE validate_attendance(IN p_emp INT, IN p_date DATE, IN p_in TIME, IN p_out TIME)
BEGIN
    DECLARE v_join DATE;
    SELECT join_date INTO v_join FROM employee WHERE emp_id = p_emp;
    IF p_date > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Attendance date cannot be in the future';
    END IF;
    IF DAYOFWEEK(p_date) IN (1, 7) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Attendance cannot be marked on a weekend';
    END IF;
    IF v_join IS NOT NULL AND p_date < v_join THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Attendance date is before the employee joining date';
    END IF;
    IF p_out IS NOT NULL AND p_out <= p_in THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Check-out time must be after check-in time';
    END IF;
    IF EXISTS (SELECT 1 FROM leave_request
               WHERE emp_id = p_emp AND status = 'APPROVED' AND p_date BETWEEN start_date AND end_date) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Employee is on approved leave on this date';
    END IF;
END//

CREATE PROCEDURE validate_leave(IN p_id INT, IN p_emp INT, IN p_start DATE, IN p_end DATE, IN p_status VARCHAR(10))
BEGIN
    IF p_end < p_start THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Leave end date cannot be before start date';
    END IF;
    -- a pending or approved request may not overlap an already APPROVED leave
    IF p_status <> 'REJECTED' AND EXISTS (
           SELECT 1 FROM leave_request
           WHERE emp_id = p_emp AND status = 'APPROVED' AND leave_id <> p_id
             AND start_date <= p_end AND end_date >= p_start) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Leave dates overlap an already approved leave';
    END IF;
    -- cannot approve leave on a day the employee already has attendance
    IF p_status = 'APPROVED' AND EXISTS (
           SELECT 1 FROM attendance
           WHERE emp_id = p_emp AND att_date BETWEEN p_start AND p_end) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Attendance already recorded within these leave dates';
    END IF;
END//

-- ---------- triggers ---------------------------------------------------------
CREATE TRIGGER trg_att_bi BEFORE INSERT ON attendance FOR EACH ROW
BEGIN CALL validate_attendance(NEW.emp_id, NEW.att_date, NEW.check_in, NEW.check_out); END//

CREATE TRIGGER trg_att_bu BEFORE UPDATE ON attendance FOR EACH ROW
BEGIN CALL validate_attendance(NEW.emp_id, NEW.att_date, NEW.check_in, NEW.check_out); END//

CREATE TRIGGER trg_leave_bi BEFORE INSERT ON leave_request FOR EACH ROW
BEGIN CALL validate_leave(0, NEW.emp_id, NEW.start_date, NEW.end_date, NEW.status); END//

CREATE TRIGGER trg_leave_bu BEFORE UPDATE ON leave_request FOR EACH ROW
BEGIN CALL validate_leave(OLD.leave_id, NEW.emp_id, NEW.start_date, NEW.end_date, NEW.status); END//

-- ---------- salary calculation (transaction with COMMIT / ROLLBACK) --------
CREATE PROCEDURE generate_payroll(IN p_emp INT, IN p_month DATE)
BEGIN
    DECLARE v_start DATE;
    DECLARE v_end DATE;
    DECLARE v_join DATE;
    DECLARE v_gross DECIMAL(10,2);
    DECLARE v_wd INT;
    DECLARE v_present INT;
    DECLARE v_leave INT;
    DECLARE v_paid INT;
    DECLARE v_earned DECIMAL(10,2);
    DECLARE v_tax DECIMAL(10,2);
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;          -- any failure undoes the whole payroll entry
        RESIGNAL;          -- and reports the original error to the caller
    END;

    SET v_start = DATE_FORMAT(p_month, '%Y-%m-01');
    SET v_end   = LAST_DAY(v_start);
    IF v_start > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cannot generate payroll for a future month';
    END IF;

    START TRANSACTION;
    SELECT join_date INTO v_join FROM employee WHERE emp_id = p_emp;
    IF v_join IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Employee does not exist';
    END IF;
    IF v_join > v_end THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Employee had not joined in this month';
    END IF;

    -- salary structure in force at the end of the month
    SELECT basic + hra + allowances INTO v_gross FROM salary
    WHERE emp_id = p_emp AND effective_from <= v_end
    ORDER BY effective_from DESC LIMIT 1;
    IF v_gross IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No salary structure defined for this employee';
    END IF;

    SET v_wd = working_days(v_start, v_end);
    SELECT COUNT(*) INTO v_present FROM attendance
    WHERE emp_id = p_emp AND att_date BETWEEN v_start AND v_end;
    SET v_leave  = leave_days(p_emp, v_start, v_end);
    SET v_paid   = LEAST(v_present + v_leave, v_wd);            -- approved leave is paid
    SET v_earned = ROUND(v_gross * v_paid / v_wd, 2);           -- absent days are unpaid
    SET v_tax    = calc_tax(v_earned);

    INSERT INTO payroll (emp_id, pay_month, working_days, days_present, leave_days,
                         monthly_gross, earned_gross, tax, net_pay)
    VALUES (p_emp, v_start, v_wd, v_present, v_leave, v_gross, v_earned, v_tax, v_earned - v_tax);
    COMMIT;
END//

-- Salary revision: inserts the new structure, then refuses an unreasonable cut
CREATE PROCEDURE update_salary(IN p_emp INT, IN p_basic DECIMAL(10,2), IN p_hra DECIMAL(10,2),
                               IN p_allow DECIMAL(10,2), IN p_effective DATE)
BEGIN
    DECLARE v_old DECIMAL(10,2);
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
    SELECT basic + hra + allowances INTO v_old FROM salary
    WHERE emp_id = p_emp ORDER BY effective_from DESC LIMIT 1;

    INSERT INTO salary (emp_id, basic, hra, allowances, effective_from)
    VALUES (p_emp, p_basic, p_hra, p_allow, p_effective);

    IF v_old IS NOT NULL AND (p_basic + p_hra + p_allow) < 0.5 * v_old THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Salary cut of more than 50 percent is not allowed';
    END IF;
    COMMIT;
END//

DELIMITER ;
