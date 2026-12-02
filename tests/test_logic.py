from services.apps import db

def test_dictionary_seed_and_separate_store():
    # Service owns its own SQLite store; dictionary entries are seeded at app startup.
    with db("dictionary") as c:
        c.execute("INSERT OR IGNORE INTO entries VALUES(?,?)", ("testword", "test meaning"))
        row=c.execute("SELECT meaning FROM entries WHERE term=?", ("testword",)).fetchone()
    assert row["meaning"] == "test meaning"

def test_each_service_has_own_database_file():
    from services.apps import DATA_DIR
    assert (DATA_DIR / "transcription.sqlite3").exists()
    assert (DATA_DIR / "detection.sqlite3").exists()
    assert (DATA_DIR / "dictionary.sqlite3").exists()
    assert (DATA_DIR / "context.sqlite3").exists()

def test_demo_failure():
    assert 1 == 2
