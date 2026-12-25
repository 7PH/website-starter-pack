-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
--
-- Failed sign-ins by code used to log a hash of what was typed. A code is short enough to be found back from it.
-- Rollback: none, the hashes are gone.

UPDATE event_logs SET details = details - 'code_hash' WHERE action = 'user.login_code_fail' AND details ? 'code_hash';
