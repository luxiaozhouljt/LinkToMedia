"""Portable settings, history and Windows-safe destinations."""
import os
import re
import sqlite3
from pathlib import Path


def clean(text, limit=100):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '_', str(text or '')).strip()[:limit].rstrip(' .')
    if re.match(r'^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)', value, re.I):
        value = '_' + value
    return value or '未命名'


def destination(folder, item, spec, reserved):
    path = folder / item['platform'] / ('视频' if spec['kind'] == 'video' else '音频')
    if item.get('collection'):
        path /= clean(item['collection'], 55)
        prefix = str(item['index']).zfill(item.get('digits', 2))
    else:
        prefix = clean(item.get('author') or '未知作者', 40)
    title = clean(prefix + ' - ' + item['title'], max(40, min(105, 225 - len(str(path)))))
    suffix = '.' + spec['ext']
    candidate = path / (title + suffix)
    n = 2
    while candidate in reserved or candidate.exists():
        candidate = path / f'{title} ({n}){suffix}'
        n += 1
    return candidate


def rank(spec):
    return (int(spec.get('height') or 0), float(spec.get('fps') or 0))


def _history_id(platform, uid, kind):
    # Legacy Douyin records may describe watermarked downloads.
    return f'clean:{uid}' if platform == '抖音' and kind == 'video' else uid


class Library:
    def __init__(self, root):
        self.root = root
        self.db = sqlite3.connect(root / 'data' / 'history.db')
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS records(
                platform TEXT, uid TEXT, title TEXT, kind TEXT, quality TEXT,
                height INTEGER, fps REAL, path TEXT UNIQUE, url TEXT,
                created TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS by_item ON records(platform,uid,kind);
            CREATE TABLE IF NOT EXISTS settings(folder TEXT);
        """)
        pref = self.db.execute('SELECT folder FROM settings').fetchone()
        self.folder = self.root / '下载'
        if pref and Path(pref[0]).drive.upper() != 'C:':
            self.folder = Path(pref[0])

    def set_folder(self, directory):
        directory = Path(directory).resolve()
        if directory.drive.upper() == 'C:':
            raise ValueError('按你的存储要求，请选择 C 盘以外的文件夹。')
        if not directory.is_dir() or not os.access(directory, os.W_OK):
            raise ValueError('此文件夹不可写，请选择其他位置。')
        with self.db:
            self.db.execute('DELETE FROM settings')
            if directory != self.root / '下载':
                self.db.execute('INSERT INTO settings VALUES(?)', (str(directory),))
        self.folder = directory

    def existing(self, key):
        key = key[0], _history_id(*key), key[2]
        for row in self.db.execute('''SELECT * FROM records WHERE platform=? AND uid=? AND kind=?
                                    ORDER BY height DESC, fps DESC, rowid DESC''', key):
            if self.absolute(row).is_file():
                return dict(row)
        return None

    def absolute(self, row):
        return self.root / row['path']

    def record(self, item, spec, path):
        stored = path.relative_to(self.root) if path.is_relative_to(self.root) else path
        with self.db:
            self.db.execute('''INSERT OR REPLACE INTO records
               (platform,uid,title,kind,quality,height,fps,path,url) VALUES(?,?,?,?,?,?,?,?,?)''',
                (item['platform'], _history_id(item['platform'], item['id'], spec['kind']),
                 item['title'], spec['kind'], spec['quality'],
                 *rank(spec), str(stored), item['url']))

    def rows(self):
        return self.db.execute('SELECT * FROM records ORDER BY rowid DESC').fetchall()

    def clear(self):
        with self.db:
            self.db.execute('DELETE FROM records')
