-- ==========================================================
-- AI-Based Women's Safety Risk Prediction and Alert System
-- Database Schema (MySQL Compatible)
-- ==========================================================

CREATE DATABASE IF NOT EXISTS womens_safety_db;
USE womens_safety_db;

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) DEFAULT 'user',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS auth_sessions (
 token_hash CHAR(64) PRIMARY KEY,
 user_id INT NOT NULL,
 expires_at DATETIME NOT NULL,
 FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- 2. Historical Safety Incidents Table (Public / Open Data)
CREATE TABLE IF NOT EXISTS incidents (
    incident_id INT AUTO_INCREMENT PRIMARY KEY,
    type VARCHAR(100) NOT NULL,
    latitude DECIMAL(10, 7) NOT NULL,
    longitude DECIMAL(10, 7) NOT NULL,
    severity INT NOT NULL, -- 1: Low, 2: Moderate, 3: High, 4: Critical
    date DATE NOT NULL,
    time TIME NOT NULL,
    description TEXT,
    source VARCHAR(100) DEFAULT 'Historical Public Safety Records (OSINT)',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for fast spatial & temporal filtering
CREATE INDEX idx_incidents_lat_lng ON incidents (latitude, longitude);
CREATE INDEX idx_incidents_datetime ON incidents (date, time);

-- 3. Pre-computed or Defined Risk Zones
CREATE TABLE IF NOT EXISTS risk_zones (
    zone_id INT AUTO_INCREMENT PRIMARY KEY,
    zone_name VARCHAR(150) NOT NULL,
    latitude DECIMAL(10, 7) NOT NULL,
    longitude DECIMAL(10, 7) NOT NULL,
    radius DECIMAL(6, 2) NOT NULL, -- in kilometers
    risk_score INT NOT NULL,       -- 0 to 100
    risk_level VARCHAR(20) NOT NULL, -- 'LOW', 'MEDIUM', 'HIGH'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. User's Trusted Contacts
CREATE TABLE IF NOT EXISTS trusted_contacts (
    contact_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    contact VARCHAR(100) NOT NULL,
    relationship VARCHAR(50) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contacts_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- 5. SOS Alerts
CREATE TABLE IF NOT EXISTS sos_alerts (
    alert_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    latitude DECIMAL(10, 7) NOT NULL,
    longitude DECIMAL(10, 7) NOT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(50) DEFAULT 'TRIGGERED', -- TRIGGERED, ACKNOWLEDGED, RESOLVED, CANCELLED
    address_hint VARCHAR(255),
    CONSTRAINT fk_sos_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- 6. User-Reported Incidents (Citizen Reporting)
CREATE TABLE IF NOT EXISTS incident_reports (
    report_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    incident_type VARCHAR(100) NOT NULL,
    severity INT NOT NULL,
    latitude DECIMAL(10, 7) NOT NULL,
    longitude DECIMAL(10, 7) NOT NULL,
    date DATE NOT NULL,
    time TIME NOT NULL,
    description TEXT,
    status VARCHAR(50) DEFAULT 'Pending', -- 'Pending', 'Reviewed', 'Verified', 'Rejected'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_reports_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

-- 7. Machine Learning Model Evaluation Benchmarks
CREATE TABLE IF NOT EXISTS model_evaluations (
    eval_id INT AUTO_INCREMENT PRIMARY KEY,
    algorithm VARCHAR(100) NOT NULL,
    accuracy DECIMAL(6, 4) NOT NULL,
    precision_score DECIMAL(6, 4) NOT NULL,
    recall_score DECIMAL(6, 4) NOT NULL,
    f1_score DECIMAL(6, 4) NOT NULL,
    is_selected BOOLEAN DEFAULT FALSE,
    trained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
