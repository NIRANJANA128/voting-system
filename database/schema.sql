-- ============================================================================
-- SecureVote – Email-Based Online Voting Management System
-- MySQL 8.0 Database Schema
-- ============================================================================
-- Note: Educational internship demonstration project.
-- Enforces one participation record per voter per election via UNIQUE KEY,
-- and separates voter participation (vote_receipts) from ballot records (votes).
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `securevote_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `securevote_db`;

-- ----------------------------------------------------------------------------
-- 1. admins
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `admins` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `username` VARCHAR(80) NOT NULL,
    `email` VARCHAR(255) NOT NULL,
    `full_name` VARCHAR(150) NOT NULL,
    `password_hash` VARCHAR(255) NOT NULL,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_admins_username` (`username`),
    UNIQUE KEY `uq_admins_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. voters
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `voters` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `full_name` VARCHAR(150) NOT NULL,
    `voter_id` VARCHAR(64) NOT NULL,
    `email` VARCHAR(255) NOT NULL,
    `phone_number` VARCHAR(30) NOT NULL,
    `password_hash` VARCHAR(255) NOT NULL,
    `is_eligible` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_voters_voter_id` (`voter_id`),
    UNIQUE KEY `uq_voters_email` (`email`),
    KEY `idx_voters_eligible` (`is_eligible`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. elections
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `elections` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `title` VARCHAR(200) NOT NULL,
    `description` TEXT NOT NULL,
    `voting_instructions` TEXT NOT NULL,
    `start_date` DATETIME NOT NULL,
    `end_date` DATETIME NOT NULL,
    `is_active` TINYINT(1) NOT NULL DEFAULT 0,
    `created_by` INT NULL,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_elections_active_dates` (`is_active`, `start_date`, `end_date`),
    CONSTRAINT `fk_elections_created_by`
        FOREIGN KEY (`created_by`) REFERENCES `admins` (`id`)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT `chk_elections_date_range`
        CHECK (`end_date` > `start_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. candidates
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `candidates` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `candidate_code` VARCHAR(64) NOT NULL,
    `election_id` INT NOT NULL,
    `full_name` VARCHAR(150) NOT NULL,
    `party_name` VARCHAR(150) NULL,
    `description` TEXT NOT NULL,
    `profile_image` VARCHAR(255) NULL,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_candidates_code_election` (`election_id`, `candidate_code`),
    KEY `idx_candidates_election` (`election_id`),
    CONSTRAINT `fk_candidates_election`
        FOREIGN KEY (`election_id`) REFERENCES `elections` (`id`)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 5. votes (Confidential ballot records - intentionally excludes voter_id)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `votes` (
    `id` BIGINT NOT NULL AUTO_INCREMENT,
    `election_id` INT NOT NULL,
    `candidate_id` INT NOT NULL,
    `cast_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_votes_election_candidate` (`election_id`, `candidate_id`),
    CONSTRAINT `fk_votes_election`
        FOREIGN KEY (`election_id`) REFERENCES `elections` (`id`)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT `fk_votes_candidate`
        FOREIGN KEY (`candidate_id`) REFERENCES `candidates` (`id`)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 6. vote_receipts (Voter participation records - no candidate_id stored)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `vote_receipts` (
    `id` BIGINT NOT NULL AUTO_INCREMENT,
    `election_id` INT NOT NULL,
    `voter_id` INT NOT NULL,
    `reference_number` VARCHAR(64) NOT NULL,
    `submitted_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_one_vote_per_voter_election` (`election_id`, `voter_id`),
    UNIQUE KEY `uq_vote_receipts_reference` (`reference_number`),
    KEY `idx_vote_receipts_voter` (`voter_id`),
    CONSTRAINT `fk_vote_receipts_election`
        FOREIGN KEY (`election_id`) REFERENCES `elections` (`id`)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT `fk_vote_receipts_voter`
        FOREIGN KEY (`voter_id`) REFERENCES `voters` (`id`)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 7. notifications
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `notifications` (
    `id` BIGINT NOT NULL AUTO_INCREMENT,
    `election_id` INT NULL,
    `voter_id` INT NULL,
    `recipient_email` VARCHAR(255) NOT NULL,
    `notification_type` ENUM('INVITATION', 'VOTE_CONFIRMATION') NOT NULL,
    `subject` VARCHAR(255) NOT NULL,
    `status` ENUM('SENT', 'FAILED', 'SUPPRESSED') NOT NULL DEFAULT 'SENT',
    `error_message` TEXT NULL,
    `sent_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_notifications_election` (`election_id`),
    KEY `idx_notifications_voter` (`voter_id`),
    KEY `idx_notifications_type_status` (`notification_type`, `status`),
    CONSTRAINT `fk_notifications_election`
        FOREIGN KEY (`election_id`) REFERENCES `elections` (`id`)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT `fk_notifications_voter`
        FOREIGN KEY (`voter_id`) REFERENCES `voters` (`id`)
        ON DELETE SET NULL
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
