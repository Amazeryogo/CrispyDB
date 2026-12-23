import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, ROOT)

from src.core.collection import Collection
from src.core.db import DB
from src.core.storage import CorruptDataError
from src.core.table import Table

# Inserts forever, so the parent can kill it in the middle of a write
WRITER = """
import sys
from src.core.collection import Collection
c = Collection(sys.argv[1], 'users')
print('ready', flush=True)
while True:
    c.insert({'n': 1})
"""


class StorageTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.file = os.path.join(self.dir, 'users.json')

    def on_disk(self):
        with open(self.file) as f:
            return json.load(f)


class TestCrashSafety(StorageTestCase):
    def test_killed_during_writes_keeps_data(self):
        Collection(self.dir, 'users').insert([{'i': i, 'pad': 'x' * 50} for i in range(5000)])
        for delay in (0.03, 0.06, 0.09, 0.12, 0.15):
            writer = subprocess.Popen([sys.executable, '-c', WRITER, self.dir],
                                      cwd=ROOT, stdout=subprocess.PIPE)
            writer.stdout.readline()
            time.sleep(delay)
            writer.kill()
            writer.wait()
            writer.stdout.close()
            self.assertGreaterEqual(len(Collection(self.dir, 'users').data), 5000)

    def test_failed_write_keeps_old_file(self):
        coll = Collection(self.dir, 'users')
        coll.insert({'_id': '1'})
        with self.assertRaises(TypeError):
            coll.insert({'_id': '2', 'bad': object()})
        self.assertEqual(self.on_disk(), [{'_id': '1'}])
        self.assertEqual(os.listdir(self.dir), ['users.json'])

    def test_corrupt_file_is_reported_and_untouched(self):
        broken = '[{"_id": "1"}, {"_id"'
        with open(self.file, 'w') as f:
            f.write(broken)
        for cls, args in ((Collection, (self.dir, 'users')), (Table, ('users', self.dir))):
            with self.subTest(cls.__name__), self.assertRaises(CorruptDataError):
                cls(*args)
        with open(self.file) as f:
            self.assertEqual(f.read(), broken)

    def test_corrupt_collection_does_not_block_the_others(self):
        with open(self.file, 'w') as f:
            f.write('[')
        with self.assertLogs('src.core.db', 'WARNING'):
            db = DB(self.dir)
        self.assertEqual(db.collection('orders').insert({'a': 1}), 1)
        with self.assertRaises(CorruptDataError):
            db.collection('users')


class TestConcurrency(StorageTestCase):
    def run_threads(self, *targets):
        threads = [threading.Thread(target=t) for t in targets]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    def test_writes_do_not_overlap(self):
        coll = Collection(self.dir, 'users')
        coll.insert([{'_id': f'old{i}'} for i in range(5)])
        real_save, saving, overlaps = coll.save, [], []

        def slow_save():
            if saving:
                overlaps.append(1)
            saving.append(1)
            time.sleep(0.005)
            real_save()
            saving.pop()

        coll.save = slow_save

        def insert():
            for _ in range(5):
                coll.insert({'new': True})

        def update():
            for i in range(5):
                coll.update({'new': True}, {'$set': {'i': i}}, multi=True)

        def remove():
            for i in range(5):
                coll.remove({'_id': f'old{i}'})

        self.run_threads(insert, insert, insert, update, remove)
        self.assertEqual(overlaps, [])
        self.assertEqual(len(self.on_disk()), 15)
        self.assertEqual(self.on_disk(), coll.data)

    def test_simultaneous_first_use_shares_one_collection(self):
        db = DB(self.dir)

        def slow_open(**kwargs):
            time.sleep(0.02)
            return Collection(**kwargs)

        opened = []
        with mock.patch('src.core.db.Collection', side_effect=slow_open):
            self.run_threads(*[lambda: opened.append(db.collection('users'))] * 4)
        self.assertEqual(len(opened), 4)
        self.assertEqual(len({id(c) for c in opened}), 1)

    def test_search_results_are_copies(self):
        coll = Collection(self.dir, 'users')
        coll.insert({'_id': '1', 'age': 30})
        result = coll.search({'_id': '1'})[0]
        coll.update({'_id': '1'}, {'$set': {'age': 31}})
        self.assertEqual(result['age'], 30)


if __name__ == '__main__':
    unittest.main()
