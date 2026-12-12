CREATE DATABASE IF NOT EXISTS carbravo
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE carbravo;

CREATE TABLE IF NOT EXISTS vehicles (
  vin VARCHAR(17) NOT NULL,
  year SMALLINT NULL,
  make VARCHAR(80) NULL,
  model VARCHAR(120) NULL,
  series VARCHAR(160) NULL,
  brand VARCHAR(80) NULL,
  category VARCHAR(80) NULL,
  price DECIMAL(12, 2) NULL,
  mileage INT NULL,
  distance_miles DECIMAL(8, 1) NULL,
  address VARCHAR(255) NULL,
  dealer_name VARCHAR(160) NULL,
  status VARCHAR(255) NULL,
  url TEXT NULL,
  title VARCHAR(255) NULL,
  extra_json JSON NULL,
  first_seen DATETIME NOT NULL,
  last_seen DATETIME NOT NULL,
  last_price DECIMAL(12, 2) NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (vin),
  KEY idx_vehicles_active_price (is_active, price),
  KEY idx_vehicles_make_model (make, model)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS price_history (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  vin VARCHAR(17) NOT NULL,
  old_price DECIMAL(12, 2) NULL,
  new_price DECIMAL(12, 2) NULL,
  changed_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  KEY idx_price_history_vin (vin, changed_at),
  CONSTRAINT fk_price_history_vin FOREIGN KEY (vin) REFERENCES vehicles (vin)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS snapshots (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  run_at DATETIME NOT NULL,
  listing_count INT NOT NULL,
  added_count INT NOT NULL,
  removed_count INT NOT NULL,
  price_change_count INT NOT NULL,
  notes VARCHAR(255) NULL,
  PRIMARY KEY (id),
  KEY idx_snapshots_run_at (run_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS alerts (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  created_at DATETIME NOT NULL,
  event_type ENUM('added', 'removed', 'price_change') NOT NULL,
  vin VARCHAR(17) NULL,
  title VARCHAR(255) NULL,
  message TEXT NOT NULL,
  telegram_sent TINYINT(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  KEY idx_alerts_created (created_at)
) ENGINE=InnoDB;
