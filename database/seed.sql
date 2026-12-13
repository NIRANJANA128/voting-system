-- ============================================================================
-- SecureVote - Sample Seed Data for Demonstration & Testing
-- ============================================================================
-- Run AFTER schema.sql.
-- Note: For realistic password hashes, prefer running scripts/create_admin.py
-- and scripts/seed_sample_data.py, which generate real Werkzeug scrypt/pbkdf2
-- hashes for sample accounts.
-- ============================================================================

USE `securevote_db`;

-- Sample Elections (1 active, 1 upcoming, 1 closed for testing results)
INSERT INTO `elections` (`title`, `description`, `voting_instructions`, `start_date`, `end_date`, `is_active`)
SELECT
    'Student Council Executive Election 2026',
    'Annual campus-wide election to select the Student Council President for the upcoming academic year.',
    'Review each candidate profile carefully. You may cast exactly one vote. Once confirmed, your ballot cannot be changed.',
    DATE_SUB(NOW(), INTERVAL 2 DAY),
    DATE_ADD(NOW(), INTERVAL 7 DAY),
    1
WHERE NOT EXISTS (
    SELECT 1 FROM `elections` WHERE `title` = 'Student Council Executive Election 2026'
);

INSERT INTO `elections` (`title`, `description`, `voting_instructions`, `start_date`, `end_date`, `is_active`)
SELECT
    'Engineering Society Board Election 2026',
    'Select the chairperson for the Engineering & Innovation Society.',
    'Select one candidate from the list and confirm your choice on the confirmation screen.',
    DATE_ADD(NOW(), INTERVAL 3 DAY),
    DATE_ADD(NOW(), INTERVAL 14 DAY),
    1
WHERE NOT EXISTS (
    SELECT 1 FROM `elections` WHERE `title` = 'Engineering Society Board Election 2026'
);

INSERT INTO `elections` (`title`, `description`, `voting_instructions`, `start_date`, `end_date`, `is_active`)
SELECT
    'Campus Sustainability Committee Referendum',
    'Completed election for the Campus Sustainability Committee Lead.',
    'Cast one vote for your preferred committee lead candidate.',
    DATE_SUB(NOW(), INTERVAL 20 DAY),
    DATE_SUB(NOW(), INTERVAL 3 DAY),
    0
WHERE NOT EXISTS (
    SELECT 1 FROM `elections` WHERE `title` = 'Campus Sustainability Committee Referendum'
);
