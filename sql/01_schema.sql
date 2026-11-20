-- ===========================================================================
-- PHASE 1 : Final relational schema (3NF).  Used unchanged in Phases 2-5.
-- ===========================================================================
DROP DATABASE IF EXISTS payroll_db;
CREATE DATABASE payroll_db CHARACTER SET utf8mb4;
USE payroll_db;

CREATE TABLE department (
    dept_id    INT AUTO_INCREMENT PRIMARY KEY,
    dept_name  VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE employee (
    emp_id         INT AUTO_INCREMENT PRIMARY KEY,
    full_name      VARCHAR(100) NOT NULL,
    email          VARCHAR(100) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,
    role           ENUM('HR','EMPLOYEE') NOT NULL DEFAULT 'EMPLOYEE',
    designation    VARCHAR(60)  NOT NULL,
    join_date      DATE         NOT NULL,
    dept_id        INT          NOT NULL,
    CONSTRAINT fk_emp_dept FOREIGN KEY (dept_id) REFERENCES department(dept_id)
);

-- Salary structure (history kept: a raise = a new row with a later effective_from)
CREATE TABLE salary (
    salary_id       INT AUTO_INCREMENT PRIMARY KEY,
    emp_id          INT NOT NULL,
    basic           DECIMAL(10,2) NOT NULL,
    hra             DECIMAL(10,2) NOT NULL DEFAULT 0,
    allowances      DECIMAL(10,2) NOT NULL DEFAULT 0,
    effective_from  DATE NOT NULL,
    CONSTRAINT fk_sal_emp  FOREIGN KEY (emp_id) REFERENCES employee(emp_id),
    CONSTRAINT uq_sal      UNIQUE (emp_id, effective_from),
    CONSTRAINT ck_basic    CHECK (basic > 0),
    CONSTRAINT ck_hra      CHECK (hra >= 0),
    CONSTRAINT ck_allow    CHECK (allowances >= 0)
);

-- One row per employee per working day the employee actually came in.
-- (No row for a day = absent or on leave.)
CREATE TABLE attendance (
    att_id     INT AUTO_INCREMENT PRIMARY KEY,
    emp_id     INT  NOT NULL,
    att_date   DATE NOT NULL,
    check_in   TIME NOT NULL,
    check_out  TIME NULL,
    CONSTRAINT fk_att_emp FOREIGN KEY (emp_id) REFERENCES employee(emp_id),
    CONSTRAINT uq_att     UNIQUE (emp_id, att_date)          -- no duplicate entry per day
);

CREATE TABLE leave_request (
    leave_id    INT AUTO_INCREMENT PRIMARY KEY,
    emp_id      INT  NOT NULL,
    leave_type  ENUM('CASUAL','SICK','EARNED') NOT NULL,
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    status      ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
    CONSTRAINT fk_leave_emp FOREIGN KEY (emp_id) REFERENCES employee(emp_id),
    CONSTRAINT ck_leave_dates CHECK (end_date >= start_date)
);

-- Monthly payroll result (a frozen record of what was paid)
CREATE TABLE payroll (
    payroll_id     INT AUTO_INCREMENT PRIMARY KEY,
    emp_id         INT  NOT NULL,
    pay_month      DATE NOT NULL,                  -- always the 1st of the month
    working_days   INT  NOT NULL,
    days_present   INT  NOT NULL,
    leave_days     INT  NOT NULL,
    monthly_gross  DECIMAL(10,2) NOT NULL,         -- full-month salary (basic+hra+allowances)
    earned_gross   DECIMAL(10,2) NOT NULL,         -- after pro-rating for absent days
    tax            DECIMAL(10,2) NOT NULL,
    net_pay        DECIMAL(10,2) NOT NULL,
    generated_on   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_pay_emp FOREIGN KEY (emp_id) REFERENCES employee(emp_id),
    CONSTRAINT uq_pay     UNIQUE (emp_id, pay_month),         -- one payroll per month
    CONSTRAINT ck_net     CHECK (net_pay >= 0 AND tax >= 0)
);
