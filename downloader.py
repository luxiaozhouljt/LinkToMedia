"""Select accessible streams, download locally and atomically publish a playable file."""
import re
import shutil
import subprocess
import tempfile
import threading
import time
from http.cookiejar import MozillaCookieJar
from pathlib import Path

import requests


class Cancelled(Exception):
    pass


class LinkExpired(ValueError):
    pass


class Control:
    def __init__(self):
        self.running = threading.Event()
        self.running.set()
        self.stopped = threading.Event()

    def pause(self):
        self.running.clear()

    def resume(self):
        self.running.set()

    def cancel(self):
        self.stopped.set()
        self.running.set()

    def check(self):
        while not self.stopped.is_set():
            if self.running.wait(0.1) and not self.stopped.is_set():
                return
        raise Cancelled()


def _streams(info):
    for f in info.get('formats') or []:
        if f.get('has_drm') or not (f.get('url') or '').startswith(('https://', 'http://')):
            continue
        if f.get('protocol') not in ('http', 'https', None) or f.get('fragments'):
            continue
        if f.get('ext') not in ('html', 'mhtml', 'm3u8', 'mpd'):
            yield f


def _video_choices(info):
    # IDs describe picture quality, not provider-specific stream IDs, so they
    # remain meaningful for the next episode and after a URL refresh.
    choices = {}
    for f in _streams(info):
        if f.get('vcodec') == 'none':
            continue
        height = int(f.get('height') or 0)
        width = int(f.get('width') or 0)
        if width and width < height:
            height = width
        fps = round(float(f.get('fps') or 0))
        hdr = str(f.get('dynamic_range') or '').upper()
        key = str(height) if height else 'auto'
        label = f'{height}P' if height else '自动画质'
        if fps > 30:
            key += f'-{fps}'
            label += f' {fps}帧'
        if hdr and hdr != 'SDR':
            key += f'-{hdr}'
            label += f' {hdr}'
        rank = (height, fps, f.get('tbr') or f.get('vbr') or 0, f.get('filesize') or 0)
        if key not in choices or rank > choices[key][0]:
            choices[key] = (rank, label, f)
    return dict(sorted(choices.items(), key=lambda item: item[1][0], reverse=True))


def video_allowed(info):
    return info.get('platform') != '抖音' or info.get('watermark') == 'none'


def qualities(info):
    if not video_allowed(info):
        return []
    return [(key, label) for key, (_, label, _) in _video_choices(info).items()]


def _audio_ext(stream):
    codec = str(stream.get('acodec') or '').lower()
    for name in ('flac', 'opus', 'mp3', 'eac3', 'ac3', 'vorbis'):
        if codec.startswith(name):
            return 'ogg' if name == 'vorbis' else name
    ext = stream.get('ext')
    return ext if ext in ('flac', 'mp3', 'opus', 'ogg', 'wav') else 'm4a'


def plan(info, kind, quality=''):
    choices = _video_choices(info)
    audio = [s for s in _streams(info) if s.get('vcodec') == 'none' and s.get('acodec') != 'none']
    best = max(audio, key=lambda s: s.get('abr') or s.get('tbr') or 0, default=None)
    height = 0
    fps = 0.0
    if kind == 'video':
        if not video_allowed(info):
            raise ValueError('未找到可用的无水印播放源，已停止视频下载')
        if not choices:
            raise ValueError('没有可下载的视频，请重新解析')
        if quality and quality not in choices:
            raise ValueError('当前视频没有所选画质，请重新选择')
        rank, label, video = choices[quality or next(iter(choices))]
        height, fps, ext = rank[0], float(video.get('fps') or 0), 'mp4'
        streams = [video]
        if video.get('acodec') == 'none' and best:
            streams.append(best)
    elif kind in ('audio', 'mp3'):
        if not best:
            best = next((s for _, _, s in choices.values() if s.get('acodec') != 'none'), None)
        if not best:
            raise ValueError('没有可提取的音轨')
        streams = [best]
        ext = 'mp3' if kind == 'mp3' else _audio_ext(best)
        label = 'MP3' if kind == 'mp3' else '原始音轨'
    else:
        raise ValueError('不支持的下载类型')
    return dict(kind=kind, streams=streams, height=height, fps=fps, quality=label, ext=ext)


def _fetch(session, stream, path, headers, control, report):
    """Resume partial HTTP responses only if Content-Range confirms the offset."""
    headers = {**headers, 'Accept-Encoding': 'identity'}
    chunk_size = (stream.get('downloader_options') or {}).get('http_chunk_size') or 0
    failures = 0
    validator = ''
    while True:
        control.check()
        offset = path.stat().st_size if path.exists() else 0
        if offset or chunk_size:
            end = offset + chunk_size - 1 if chunk_size else ''
            headers['Range'] = f'bytes={offset}-{end}'
        if offset and validator:
            headers['If-Range'] = validator
        try:
            with session.get(stream['url'], headers=headers, stream=True, timeout=(6, 10)) as r:
                r.raise_for_status()
                total = int(r.headers.get('Content-Length') or 0)
                if r.status_code == 206:
                    match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', r.headers.get('Content-Range', ''))
                    if not match or int(match[1]) != offset:
                        raise requests.RequestException('分段位置不符')
                    total = int(match[3])
                else:
                    # Some CDNs ignore Range. Never append a full copy.
                    offset = 0
                validator = r.headers.get('ETag') or r.headers.get('Last-Modified')
                last = offset
                with path.open('ab' if offset else 'wb') as out:
                    for block in r.iter_content(64 * 1024):
                        control.check()
                        last += out.write(block)
                        report(last, total)
                if last == offset or (r.status_code == 206 and last != int(match[2]) + 1):
                    raise requests.RequestException('下载不完整')
                if not total or last == total:
                    return
                if last > total or r.status_code != 206:
                    raise requests.RequestException('文件长度不符')
        except requests.RequestException as exc:
            control.check()
            status = exc.response.status_code if exc.response is not None else 0
            if status in (401, 403, 404, 410):
                raise LinkExpired('下载地址已过期或没有权限，请重新解析') from None
            if failures >= 2:
                raise ValueError('下载失败，请检查网络后重试') from None
            failures += 1
            control.stopped.wait(0.5 * failures)


def _convert(paths, spec, output, control):
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise ValueError('未找到 FFmpeg，请检查软件组件')
    args = [ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-xerror']
    # A CDN response is a media file, never a playlist or a list of local paths.
    containers = 'mov,mp4,m4a,3gp,3g2,mj2,flv,matroska,webm,mpegts,aac,ac3,eac3,flac,mp3,ogg,wav'
    for path in paths:
        args += ['-protocol_whitelist', 'file', '-format_whitelist', containers, '-i', str(path)]
    if spec['kind'] == 'video':
        args += ['-map', '0:v:0', '-map', '1:a:0' if len(paths) == 2 else '0:a:0?', '-c', 'copy']
    else:
        args += ['-map', '0:a:0']
        if spec['kind'] == 'mp3' and _audio_ext(spec['streams'][0]) != 'mp3':
            args += ['-c:a', 'libmp3lame', '-q:a', '2']
        else:
            args += ['-c:a', 'copy']
    args.append(str(output))
    while True:
        control.check()
        with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as proc:
            while proc.poll() is None:
                if control.stopped.wait(0.1) or not control.running.is_set():
                    proc.kill()
                    break
            else:
                if proc.returncode or not output.is_file() or not output.stat().st_size:
                    raise ValueError('音视频处理失败，请检查磁盘空间或更换画质重试')
                return
        # Pausing during a remux only restarts this local step, not the download.


def download(info, plan, target, control, progress, cookiefile=''):
    target = Path(target).absolute()
    control.check()
    if target.exists():
        raise FileExistsError('文件已存在，已保留原文件')
    target.parent.mkdir(parents=True, exist_ok=True)
    streams = plan['streams']
    with tempfile.TemporaryDirectory(prefix='.video-', dir=target.parent) as temp, requests.Session() as session:
        # Honor the same Windows network settings as the metadata and cover requests.
        if info.get('platform') == '抖音' and plan['kind'] == 'video':
            from resolver import _marked_url
            def check_watermark(response, **kwargs):
                if _marked_url(response.url) or _marked_url(response.headers.get('Location', '')):
                    response.close()
                    raise ValueError('播放地址指向带水印版本，已停止下载')
            session.hooks['response'].append(check_watermark)
        if cookiefile and Path(cookiefile).is_file():
            jar = MozillaCookieJar(cookiefile)
            jar.load(ignore_discard=True)
            session.cookies.update(jar)
        paths = []
        weights = [s.get('filesize') or s.get('filesize_approx') or 0 for s in streams]
        if not all(weights):
            weights = [s.get('tbr') or s.get('abr') or s.get('vbr') or 0 for s in streams]
        if not all(weights):
            weights = [1] * len(streams)
        for i, stream in enumerate(streams):
            last_time, last_size = time.monotonic(), 0

            def report(size, total):
                nonlocal last_time, last_size
                now = time.monotonic()
                if now - last_time < 0.2 and size != total:
                    return
                speed = max(0, (size - last_size) / (now - last_time or 1))
                ratio = min(1, size / total) if total else 0
                fraction = (sum(weights[:i]) + weights[i] * ratio) / sum(weights)
                remaining = total * (1 + sum(weights[i + 1:]) / weights[i]) - size
                eta = int(remaining / speed) if remaining > 0 and speed else 0
                progress(0.96 * fraction, speed, eta)
                last_time, last_size = now, size

            path = Path(temp, str(i))
            headers = {**(info.get('http_headers') or {}), **(stream.get('http_headers') or {})}
            _fetch(session, stream, path, headers, control, report)
            paths.append(path)
        progress(0.96, 0, 0)
        output = Path(temp, 'result.' + plan['ext'])
        _convert(paths, plan, output, control)
        control.check()
        if target.exists():
            raise FileExistsError('文件已存在，已保留原文件')
        output.rename(target)
    progress(1.0, 0, 0)
