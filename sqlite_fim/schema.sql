PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE IF NOT EXISTS monitored_files (
    file_id INTEGER PRIMARY KEY,
    file_name TEXT NOT NULL CHECK(length(file_name)>0),
    file_path TEXT NOT NULL UNIQUE CHECK(substr(file_path,1,1) IN ('/','\')
        OR file_path GLOB '[a-zA-Z]:[\/]*'),
    file_size INTEGER NOT NULL CHECK(typeof(file_size)='integer' AND file_size>=0),
    extension TEXT NOT NULL,
    modified_at TEXT NOT NULL CHECK(julianday(modified_at) IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS file_hashes (
    hash_id INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES monitored_files(file_id),
    sha256 TEXT NOT NULL CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'
        AND instr(sha256,char(0))=0),
    calculated_at TEXT NOT NULL CHECK(julianday(calculated_at) IS NOT NULL),
    UNIQUE(file_id,hash_id,sha256)
);

CREATE TABLE IF NOT EXISTS baseline_records (
    baseline_id INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES monitored_files(file_id),
    hash_id INTEGER NOT NULL,
    original_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL CHECK(julianday(created_at) IS NOT NULL),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','retired')),
    FOREIGN KEY(file_id,hash_id,original_sha256)
        REFERENCES file_hashes(file_id,hash_id,sha256)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON baseline_records(file_id)
    WHERE status='active';
CREATE TRIGGER IF NOT EXISTS preserve_baseline
BEFORE UPDATE ON baseline_records
WHEN NEW.baseline_id<>OLD.baseline_id OR NEW.file_id<>OLD.file_id
  OR NEW.hash_id<>OLD.hash_id OR NEW.original_sha256<>OLD.original_sha256
  OR NEW.created_at<>OLD.created_at OR NEW.status<>'retired'
BEGIN
    SELECT RAISE(ABORT,'Only retirement is allowed');
END;

-- One entry per logical file change. New and vanished paths may lack a file_id.
CREATE TABLE IF NOT EXISTS event_log (
    event_id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL CHECK(julianday(timestamp) IS NOT NULL),
    file_path TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK(event_type IN ('Created','Modified','Deleted','Moved')),
    previous_path TEXT,
    detection_status TEXT NOT NULL CHECK(detection_status IN ('Detected','Processed','Failed')),
    detail TEXT NOT NULL,
    baseline_sha256 TEXT,
    current_sha256 TEXT,
    CHECK ((event_type = 'Moved') = (previous_path IS NOT NULL))
);

CREATE VIEW IF NOT EXISTS integrity_report AS
SELECT f.*, h.hash_id,h.sha256,h.calculated_at,
       b.baseline_id,b.original_sha256,b.created_at,
       CASE WHEN b.baseline_id IS NULL THEN 'UNBASELINED'
            WHEN h.sha256=b.original_sha256 THEN 'MATCH'
            ELSE 'CHANGED' END AS result
FROM monitored_files f
JOIN file_hashes h ON h.hash_id=(
    SELECT max(x.hash_id) FROM file_hashes x WHERE x.file_id=f.file_id)
LEFT JOIN baseline_records b ON b.file_id=f.file_id AND b.status='active';
COMMIT;
