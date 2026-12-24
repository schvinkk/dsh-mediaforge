import sqlite3
import tempfile
import unittest
from pathlib import Path

from mediaforge.storage import Database, SCHEMA


class StorageMigrationTests(unittest.TestCase):
    def test_existing_database_backfills_source_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.sqlite3"
            connection = sqlite3.connect(path)
            connection.executescript(SCHEMA)
            # Simulate a database created before the source-association table existed.
            connection.execute("DROP TABLE content_item_sources")
            cursor = connection.execute(
                "INSERT INTO sources(name,url) VALUES(?,?)",
                ("Legacy publisher", "https://legacy.example/feed.xml"),
            )
            source_id = cursor.lastrowid
            connection.execute(
                """INSERT INTO content_items
                   (source_id,title,url,canonical_url,summary,author,published_at,
                    fetched_at,content_hash)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    source_id, "Legacy story", "https://legacy.example/story",
                    "https://legacy.example/story", "Old excerpt", "Author",
                    "2026-12-25T10:00:00Z", "2026-12-25T10:05:00Z", "legacy-hash",
                ),
            )
            connection.commit()
            connection.close()

            upgraded = Database(path)
            items = upgraded.list_items()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["title"], "Legacy story")
            self.assertEqual(items[0]["source_ids"], [source_id])
            self.assertEqual(items[0]["source_count"], 1)


if __name__ == "__main__":
    unittest.main()
