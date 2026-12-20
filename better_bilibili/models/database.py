import sqlite3


def connect(root):
    db = sqlite3.connect(root / "app.db")
    db.executescript("""
 PRAGMA journal_mode=WAL;
 PRAGMA foreign_keys=ON;
 CREATE TABLE IF NOT EXISTS Creator(uid INTEGER PRIMARY KEY,name TEXT,avatar TEXT,signature TEXT,followers INTEGER);
 CREATE TABLE IF NOT EXISTS Video(bvid TEXT PRIMARY KEY,uid INTEGER REFERENCES Creator(uid),title TEXT,cover TEXT,published INTEGER);
 CREATE TABLE IF NOT EXISTS DownloadTask(id INTEGER PRIMARY KEY,bvid TEXT REFERENCES Video(bvid),quality TEXT,status TEXT DEFAULT 'waiting',path TEXT,progress REAL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS Notification(id INTEGER PRIMARY KEY,message TEXT,created INTEGER DEFAULT (unixepoch()),is_read INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS AppConfig(key TEXT PRIMARY KEY,value TEXT);
 """)
    with db:
        db.execute("BEGIN IMMEDIATE")
        migrate_rules(db)
        for table, fields in {
            "Notification": {"uid": "INTEGER", "path": "TEXT"},
            "Video": {
                "detected_at": "INTEGER",
                "local_path": "TEXT",
                "source": "TEXT DEFAULT 'manual'",
            },
            "DownloadTask": {
                "completed_at": "INTEGER",
                "size_bytes": "INTEGER",
                "options": "TEXT DEFAULT '{}'",
                "error": "TEXT DEFAULT ''",
            },
        }.items():
            existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            for name, spec in fields.items():
                if name not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {spec}")
        db.execute(
            "UPDATE DownloadTask SET options=? WHERE options='{}'",
            ('{"part":1,"cover":true,"subtitles":false}',),
        )
    return db


def migrate_rules(db):
    columns = {r[1] for r in db.execute("PRAGMA table_info(MonitorRule)")}
    if "interval_minutes" in columns:
        return
    if columns:
        db.execute("ALTER TABLE MonitorRule RENAME TO old_rules")
    db.execute("""CREATE TABLE MonitorRule(
        uid INTEGER PRIMARY KEY REFERENCES Creator(uid),
        name TEXT NOT NULL DEFAULT '',avatar TEXT,
        interval_minutes INTEGER NOT NULL DEFAULT 15 CHECK(interval_minutes BETWEEN 5 AND 60),
        quality TEXT NOT NULL DEFAULT '1080p',
        auto_download INTEGER NOT NULL DEFAULT 1,
        enabled INTEGER NOT NULL DEFAULT 1,
        last_check_time INTEGER,last_seen_bvid TEXT,
        last_time INTEGER NOT NULL DEFAULT 0,
        same_time_bvids TEXT NOT NULL DEFAULT '[]',
        download_latest INTEGER NOT NULL DEFAULT 0,
        error TEXT DEFAULT '')""")
    if not columns:
        return
    # Support both the initial six-table database and later monitor builds.
    for name, definition in [
        ("quality", "TEXT DEFAULT '1080p'"),
        ("checked", "INTEGER"),
        ("last_time", "INTEGER DEFAULT 0"),
        ("error", "TEXT DEFAULT ''"),
        ("history", "INTEGER DEFAULT 0"),
    ]:
        if name not in columns:
            db.execute(f"ALTER TABLE old_rules ADD COLUMN {name} {definition}")
    db.execute("""INSERT INTO MonitorRule(uid,name,avatar,interval_minutes,quality,
        auto_download,enabled,last_check_time,last_seen_bvid,last_time,error,download_latest)
        SELECT r.uid,coalesce(c.name,cast(r.uid AS TEXT)),c.avatar,coalesce(r.interval,15),
        coalesce(r.quality,'1080p'),coalesce(r.auto_download,0),coalesce(r.enabled,1),
        r.checked,r.last_bvid,coalesce(r.last_time,0),r.error,
        CASE WHEN r.last_bvid IS NULL AND r.auto_download=1 THEN coalesce(r.history,0) ELSE 0 END
        FROM old_rules r JOIN Creator c USING(uid)""")
    db.execute("DROP TABLE old_rules")
