"""Offline tests: in-memory HTTP responses and synthetic colour bars + pink noise."""
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import requests

from downloader import Cancelled, Control, download, plan, qualities


class ChoicesTest(unittest.TestCase):
    def test_select(self):
        streams = [
            dict(url='https://example.invalid/a', vcodec='none', acodec='mp4a.40.2'),
            dict(url='https://example.invalid/v', height=1920, width=1080, acodec='none'),
            dict(url='https://example.invalid/v60', height=1080, fps=59.94, acodec='none'),
            dict(url='https://example.invalid/low', height=720),
            dict(url='https://example.invalid/private', height=2160, has_drm=True),
            dict(url='file:///local', height=4320),
        ]
        info = {'formats': streams}
        self.assertEqual([k for k, _ in qualities(info)], ['1080-60', '1080', '720'])
        self.assertEqual(plan(info, 'video')['streams'], [streams[2], streams[0]])
        self.assertEqual(plan(info, 'video')['fps'], 59.94)
        self.assertEqual(plan(info, 'video', '720')['streams'], [streams[3]])
        self.assertEqual(plan(info, 'audio')['ext'], 'm4a')
        self.assertEqual(plan(info, 'mp3')['ext'], 'mp3')
        with self.assertRaises(ValueError):
            plan(info, 'video', '2160')
        with self.assertRaises(ValueError):
            plan({'formats': streams[1:3]}, 'audio')


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
class DownloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        subprocess.run([
            'ffmpeg', '-nostdin', '-loglevel', 'error',
            '-f', 'lavfi', '-i', 'testsrc2=size=160x90:duration=1',
            '-f', 'lavfi', '-i', 'anoisesrc=color=pink:duration=1:seed=2',
            '-map', '0:v', '-map', '1:a', '-c:v', 'mpeg4', '-c:a', 'aac', 'mixed.mp4',
            '-map', '0:v', '-c:v', 'mpeg4', 'video.mp4',
            '-map', '1:a', '-c:a', 'aac', 'audio.m4a',
        ], cwd=cls.root, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        cls.data = {path.stem: path.read_bytes() for path in cls.root.iterdir()}
        base = 'https://example.invalid'
        cls.info = {'http_headers': {'Referer': 'https://example.invalid/'}, 'formats': [
            dict(url=base + '/video', height=90, acodec='none',
                 downloader_options={'http_chunk_size': 16384}),
            dict(url=base + '/audio', vcodec='none', acodec='mp4a.40.2'),
            dict(url=base + '/mixed', height=72, downloader_options={'http_chunk_size': 4000}),
        ]}

    def setUp(self):
        self.calls = []
        mock = patch.object(requests.Session, 'get', side_effect=self.respond)
        mock.start()
        self.addCleanup(mock.stop)

    def respond(self, url, headers, **kwargs):
        self.assertEqual(headers.get('Referer'), 'https://example.invalid/')
        name = url.rsplit('/', 1)[1]
        self.calls.append((name, headers.get('Range')))
        if len(self.calls) == 1:
            raise requests.ConnectionError('模拟网络中断')
        data = self.data[name]
        r = requests.Response()
        match = re.fullmatch(r'bytes=(\d+)-(\d+)', headers.get('Range', ''))
        if match and name != 'mixed':
            lo, hi = int(match[1]), min(int(match[2]), len(data) - 1)
            r.status_code = 206
            r.headers['Content-Range'] = f'bytes {lo}-{hi}/{len(data)}'
            data = data[lo:hi + 1]
        else:
            r.status_code = 200
        r.headers['Content-Length'] = str(len(data))
        r.raw = io.BytesIO(data)
        return r

    def test_streams(self):
        for kind, mixed, expected in [
                ('video', False, ['mpeg4', 'aac']), ('audio', False, ['aac']),
                ('video', True, ['mpeg4', 'aac']), ('mp3', True, ['mp3'])]:
            info = self.info
            if mixed:
                info = {**info, 'formats': info['formats'][2:]}
            spec = plan(info, kind)
            out = self.root / f"测试 {kind}-{mixed}.{spec['ext']}"
            events = []
            download(info, spec, out, Control(), lambda *a: events.append(a[0]))
            self.assertEqual(events[-1], 1)
            probe = subprocess.check_output([
                'ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name',
                '-of', 'json', str(out)], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.assertEqual([s['codec_name'] for s in json.loads(probe)['streams']], expected)
            with self.assertRaises(FileExistsError):
                download(info, spec, out, Control(), lambda *a: None)
        self.assertIn(('video', 'bytes=16384-32767'), self.calls)

    def test_pause_cancel_cleanup(self):
        control = Control()
        control.pause()
        target = self.root / 'cancel.mp4'
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(download, self.info, plan(self.info, 'video'), target,
                              control, lambda *args: control.cancel())
            self.assertFalse(job.done())
            control.resume()
            with self.assertRaises(Cancelled):
                job.result(timeout=8)
        self.assertFalse(target.exists())
        self.assertFalse(list(self.root.glob('.video-*')))

    def test_douyin_rejects_redirect_back_to_marked_file(self):
        info = dict(self.info, platform='抖音', watermark='none')
        target = self.root / 'redirect.mp4'
        redirect = requests.Response()
        redirect.status_code = 302
        redirect.url = info['formats'][0]['url']
        redirect.headers['Location'] = 'https://example.invalid/aweme/v1/playwm/?video_id=testmovie'
        redirect.raw = io.BytesIO()
        with patch.object(requests.Session, 'get', lambda s, url, **kw: s.request('GET', url, **kw)), patch(
                'requests.adapters.HTTPAdapter.send', return_value=redirect) as send:
            with self.assertRaisesRegex(ValueError, '带水印'):
                download(info, plan(info, 'video'), target, Control(), lambda *a: None)
            send.assert_called_once()
        self.assertFalse(target.exists())
