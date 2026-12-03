import sqlite3, tempfile, unittest, zipfile
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from scripts import public_data as d

class PublicDataTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.processed=self.root/'processed';self.processed.mkdir();self.archive=self.root/'public'/'osm-demo.zip'
        for p in (patch.object(d,'PROCESSED',self.processed),patch.object(d,'ARCHIVE',self.archive)):
            p.start();self.addCleanup(p.stop)
        for name,(table,fields) in d.SCHEMAS.items():
            with closing(sqlite3.connect(self.processed/name)) as c,c:
                c.execute(f'CREATE TABLE {table}('+','.join(k+' TEXT' for k in sorted(fields))+')')
                c.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT)')
                c.execute("INSERT INTO metadata VALUES ('source_file','southern-zone-test.osm.pbf')")
                c.execute(f"INSERT INTO {table}(category) VALUES ('fixture')")
    def test_roundtrip(self):
        d.pack()
        for name in d.SCHEMAS: (self.processed/name).unlink()
        d.unpack()
        for name in d.SCHEMAS: self.assertTrue((self.processed/name).exists())
    def test_private_table_rejected(self):
        with closing(sqlite3.connect(self.processed/'infrastructure.db')) as c,c: c.execute('CREATE TABLE users(email TEXT)')
        with self.assertRaises(ValueError): d.pack()
        self.assertFalse(self.archive.exists())
    def test_path_traversal_rejected(self):
        self.archive.parent.mkdir()
        with zipfile.ZipFile(self.archive,'w') as z:z.writestr('../unwanted.txt','test')
        with self.assertRaises(ValueError):d.unpack()
        self.assertFalse((self.root/'unwanted.txt').exists())
    def test_different_snapshots_rejected(self):
        with closing(sqlite3.connect(self.processed/'route_context.db')) as c,c:c.execute("UPDATE metadata SET value='southern-zone-other.osm.pbf'")
        with self.assertRaises(ValueError):d.pack()
