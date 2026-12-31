"""Offline smoke tests. Run in an isolated, project-local directory."""
import os
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import Qt, QCoreApplication, QThreadPool
from PySide6.QtWidgets import QApplication, QMessageBox

import app
import downloader
from storage import clean, destination


def fake_info(url, *args, **kwargs):
    num = url.split('av')[-1]
    return dict(platform='B站', id=num, author='作者', title='测试*文件', url=url,
                duration=2, formats=[dict(url='https://example.invalid/v', height=720, acodec='aac'),
                                     dict(url='https://example.invalid/v2', height=1080, acodec='aac')])


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
        cls.gui = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.root = Path(self.temp.name)
        for sub in ['data', 'cache', '下载']:
            (self.root / sub).mkdir()
        self.window = app.Window(self.root)
        self.window.show()

    def tearDown(self):
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            self.window.close()
        QThreadPool.globalInstance().waitForDone()
        self.window.shutdown()
        self.temp.cleanup()

    def wait(self, condition, timeout=5):
        until = time.monotonic() + timeout
        while not condition() and time.monotonic() < until:
            self.gui.processEvents()
            time.sleep(.01)
        self.assertTrue(condition())

    def test_windows_paths(self):
        self.assertEqual(clean('CON.txt'), '_CON.txt')
        self.assertEqual(clean('a/b*c:.  '), 'a_b_c_')
        item = dict(platform='B站', title='X', index=3, collection='合集', author='小明')
        spec = dict(kind='audio', ext='m4a')
        target = destination(self.root, item, spec, set())
        self.assertEqual(target, self.root / 'B站/音频/合集/03 - X.m4a')
        self.assertEqual(destination(self.root, item, spec, {target}).name, '03 - X (2).m4a')

    @patch('resolver.resolve', side_effect=fake_info)
    def test_queue_duplicate_upgrade_and_history(self, _):
        w = self.window
        submitted = []
        def write(info, plan, target, control, report, cookie):
            submitted.append(target)
            control.check()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'test')
            report(1.0, 1, 0)

        def run(kind, n):
            w.enqueue(w.cards, kind)
            self.assertLessEqual(sum(j.active for j in w.jobs), 2)
            self.wait(lambda: all(j.done for j in w.jobs))
            self.assertEqual(len(submitted), n)
            self.assertTrue(all(j.target and j.target.exists() for j in w.jobs))

        w.input.setPlainText('av101 av102 av103 av101')
        self.wait(lambda: len(w.cards) == 3)
        self.assertEqual(w.common.count(), 3)
        with patch('downloader.download', side_effect=write), patch.object(
                QMessageBox, 'question', return_value=QMessageBox.Yes):
            w.common.setCurrentIndex(2)
            run('video', 3)
            self.assertEqual(len(set(submitted)), 3)
            run('video', 3)
            w.common.setCurrentIndex(0)
            run('video', 6)
            run('audio', 9)
            w.format.setCurrentIndex(1)
            run('audio', 12)
            self.assertEqual({p.suffix for p in submitted}, {'.mp4', '.mp3', '.m4a'})
            w.go(2)
            self.assertEqual(len(w.library.rows()), 12)
            submitted[-1].unlink()
            run('audio', 13)
            w.clear_history()
            self.assertFalse(w.library.rows())
            self.assertTrue(submitted[0].is_file())

    def test_episode_and_stale_result(self):
        w = self.window
        def parts(url, *args):
            info = fake_info(url)
            info['collection'] = '演示'
            info['entries'] = [
                dict(id=str(i), index=i, title=f'第{i}集', selected=i == 2, url=f'https://www.bilibili.com/video/av{i}')
                for i in range(1, 4)]
            return info
        with patch('resolver.resolve', side_effect=parts):
            w.input.setPlainText('av2')
            self.wait(lambda: len(w.cards) == 1)
            card = w.cards[0]
            self.assertEqual([p['index'] for p in card.selected()], [2])
            card.select_all(True)
            self.assertEqual(len(card.selected()), 3)
            card.select_all(False)
            self.assertEqual(card.selected(), [])
            version = w.version
            w.input.clear()
            w.resolved(version, 0, 'av2', parts('av2'))
            self.assertFalse(w.cards)

    def test_refresh_stops_before_saving_marked_source(self):
        w = self.window
        info = fake_info('https://www.douyin.com/video/730112345')
        info.update(platform='抖音', watermark='none', id='730112345')
        marked = dict(info, watermark='yes')
        with patch('resolver.resolve', side_effect=[info, marked]) as resolver, patch(
                'downloader.download', side_effect=downloader.LinkExpired()) as transfer, patch.object(
                QMessageBox, 'question', return_value=QMessageBox.No) as confirm:
            w.input.setPlainText(info['url'])
            self.wait(lambda: bool(w.cards))
            w.enqueue(w.cards, 'video')
            self.wait(lambda: w.jobs[0].done)
            self.assertEqual(resolver.call_count, 2)
            self.assertEqual(transfer.call_count, 1)
            confirm.assert_not_called()
            self.assertEqual(w.jobs[0].state.text(), '下载失败')
            self.assertIn('无水印', w.jobs[0].detail.value)
            self.assertFalse(w.library.rows())

    def test_batch_ignores_watermarked_and_unknown(self):
        w = self.window
        infos = [dict(fake_info('av'+str(i)), platform='抖音', watermark=mark)
                 for i, mark in enumerate(('none', 'yes', 'unknown'))]
        from views import Preview
        cards = [Preview(info, w.enqueue) for info in infos]
        with patch.object(QMessageBox, 'information') as message, patch.object(w, 'pump'):
            w.enqueue(cards, 'video')
            self.assertEqual([j.key for j in w.jobs], [('抖音', '0', 'video')])
            message.assert_called_once()
            w.enqueue(cards, 'audio')
            self.assertEqual(len(w.jobs), 4)

    def test_old_video_does_not_hide_watermark_free_copy(self):
        lib = self.window.library
        key = ('抖音', '111', 'video')
        target = self.root / 'old.mp4'
        target.write_bytes(b'old')
        lib.db.execute('INSERT INTO records(platform,uid,kind,path) VALUES(?,?,?,?)', (*key, str(target)))
        self.assertIsNone(lib.existing(key))
        new_path = self.root / 'new.mp4'
        new_path.write_bytes(b'new')
        lib.record(dict(platform='抖音', id='111', title='test', url='test'), dict(kind='video',quality='自动画质'), new_path)
        self.assertEqual(lib.absolute(lib.existing(key)), new_path)
