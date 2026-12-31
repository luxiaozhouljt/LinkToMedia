"""Normalize share text and resolve one public or user-authorized video at a time."""
import json
import re
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import requests
from yt_dlp.extractor.bilibili import BilibiliBaseIE


_BILI = 'https://www.bilibili.com/video/'
_SPACE = 'https://space.bilibili.com/'
_DOUYIN = 'https://www.douyin.com/video/'
_NOTE = 'https://www.douyin.com/note/'
_SHORT = {'b23.tv', 'bili2233.cn', 'v.douyin.com'}
_ID = r'(?:BV1[0-9a-z]{9}|av[0-9]{1,18})'
_TOKEN = re.compile(
    r'(?:https?://|(?<![\w.])(?:(?:www|m|v|space)\.)?(?:bilibili\.com|b23\.tv|bili2233\.cn|(?:ies)?douyin\.com)/)'
    r'[a-z0-9:/?&%_.=+#@~-]+|(?<![a-z0-9])' + _ID + r'(?![a-z0-9])(?:\?p=\d+)?', re.I | re.A)
_DESKTOP = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_MOBILE = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 '
           '(KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1')


def _bili_url(bvid, page=1):
    return _BILI + bvid + (f'?p={page}' if page > 1 else '')


def _list_url(mid, sid, kind, current):
    if kind not in ('season', 'series') or not re.fullmatch(r'\d{1,20}', sid):
        return ''
    url = f'{_SPACE}{mid}/lists/{sid}?type={kind}'
    return url + (f'&bvid={current}' if re.fullmatch(r'BV1[0-9A-Za-z]{9}', current) else '')


def _normalize(token):
    if re.fullmatch(_ID + r'(?:\?p=\d+)?', token, re.I):
        token = _BILI + token
    u = urlsplit(token if '://' in token else 'https://' + token)
    host, path = u.netloc.lower(), u.path.strip('/')
    query = parse_qs(u.query)
    current = query.get('bvid', [''])[0]
    sid = query.get('sid', [''])[0]
    if host in _SHORT and re.fullmatch(r'[\w-]+', path, re.A):
        return f'https://{host}/{path}'
    if host == 'space.bilibili.com':
        if m := re.fullmatch(r'(\d+)/lists/(\d+)', path):
            return _list_url(m[1], m[2], query.get('type', ['season'])[0], current)
        if m := re.fullmatch(r'(\d+)/channel/(collection|series)detail', path):
            return _list_url(m[1], sid, 'series' if m[2] == 'series' else 'season', current)
    if host in ('bilibili.com', 'www.bilibili.com', 'm.bilibili.com'):
        if (m := re.fullmatch(r'list/(\d+)', path)) and sid:
            return _list_url(m[1], sid, query.get('type', ['series'])[0], current)
        code = path[6:] if path.lower().startswith('video/') else current
        if re.fullmatch(_ID, code, re.I):
            code = ('BV' if code[:2].lower() == 'bv' else 'av') + code[2:]
            page = query.get('p', ['1'])[0]
            if re.fullmatch(r'[1-9][0-9]{0,5}', page):
                return _bili_url(code, int(page))
    if host in ('douyin.com', 'www.douyin.com', 'iesdouyin.com', 'www.iesdouyin.com'):
        vid = query.get('modal_id', [''])[0]
        if path.startswith(('video/', 'share/video/', 'note/', 'share/note/')):
            vid = path.split('/')[-1]
        if re.fullmatch(r'\d{5,25}', vid, re.A):
            return (_NOTE if 'note/' in path else _DOUYIN) + vid
    return ''


def parse_inputs(text: str) -> list[str]:
    """Keep first occurrence; tracking parameters are not part of a video's identity."""
    links = (_normalize(m[0].rstrip('.:')) for m in _TOKEN.finditer(text or ''))
    return list(dict.fromkeys(link for link in links if link))


def _expand_short(session, url):
    for _ in range(4):
        if url.startswith(_NOTE):
            raise ValueError('这是抖音图文作品，请粘贴视频分享链接')
        if url.startswith((_BILI, _SPACE, _DOUYIN)):
            return url
        if urlsplit(url).netloc not in _SHORT:
            break
        # Only follow a redirect after checking it still targets a supported site.
        with session.get(url, timeout=(5, 12), allow_redirects=False, stream=True) as r:
            r.raise_for_status()
            if not r.is_redirect:
                break
            url = _normalize(urljoin(url, r.headers['Location']))
    raise ValueError('短链接已过期或不是视频链接，请复制作品的完整链接')


def _bili_data(session, endpoint, params):
    r = session.get('https://api.bilibili.com/x/' + endpoint, params=params,
                    timeout=(5, 12), allow_redirects=False)
    r.raise_for_status()
    body = r.json()
    code = body.get('code')
    if code in (-404, 62002):
        raise ValueError('B站找不到这个视频，作品可能已删除')
    if code in (-412, -352, -509, -799):
        raise ValueError('B站暂时限制了访问，请稍后重试')
    if code or not body.get('data'):
        raise ValueError('B站未提供作品信息，请登录并确认有播放权限')
    return body['data']


def _bili_parts(view, page):
    """A multi-part upload shares a BV number. Each season episode has its own."""
    parts = []
    bvid = view['bvid']
    if len(view['pages']) > 1:
        for p in view['pages']:
            parts.append((bvid, int(p['page']), p.get('part')))
        name = view['title']
    else:
        season = view.get('ugc_season') or {}
        name = season.get('title')
        seen = set()
        for section in season.get('sections') or []:
            for episode in section.get('episodes') or []:
                code = episode.get('bvid') or (episode.get('arc') or {}).get('bvid')
                if code and code not in seen:
                    parts.append((code, 1, episode.get('title')))
                    seen.add(code)
        if bvid not in seen:
            return '', []
    if len(parts) < 2:
        return '', []
    entries = [dict(id=f'{code}_p{num}', title=title or f'第 {index} 集', index=index,
                    url=_bili_url(code, num), selected=(code == bvid and num == page))
               for index, (code, num, title) in enumerate(parts, 1)]
    return name or view['title'], entries


def _bili_collection(session, url, expand):
    u = urlsplit(url)
    _, mid, _, sid = u.path.split('/')
    query = parse_qs(u.query)
    selected = query.get('bvid', [''])[0]
    series = query['type'][0] == 'series'
    session.headers['Referer'] = url
    name = ''
    if series:
        name = _bili_data(session, 'series/series', {'series_id': sid})['meta']['name']
    episodes = {}
    page = 1
    while True:
        if series:
            data = _bili_data(session, 'series/archives', dict(mid=mid, series_id=sid, pn=page, ps=30))
        else:
            data = _bili_data(session, 'polymer/web-space/seasons_archives_list', dict(
                mid=mid, season_id=sid, page_num=page, page_size=30))
            name = data['meta']['name']
        for item in data.get('archives') or []:
            if item.get('bvid'):
                episodes[item['bvid']] = item.get('title')
        if page * 30 >= data['page']['total'] or not data.get('archives') or not expand:
            break
        page += 1
    if not episodes:
        raise ValueError('这个 B站合集没有可播放的作品')
    code = selected if selected in episodes else next(iter(episodes))
    info = _bilibili(session, _bili_url(code), False)
    if expand:
        info['collection'] = name
        info['entries'] = [dict(id=f'{bv}_p1', index=i, title=title or f'第 {i} 集',
                                url=_bili_url(bv), selected=bv == code)
                           for i, (bv, title) in enumerate(episodes.items(), 1)]
        info['index'] = list(episodes).index(code) + 1
    return info


def _bilibili(session, url, expand):
    code = urlsplit(url).path.split('/')[-1]
    page = int(parse_qs(urlsplit(url).query).get('p', ['1'])[0])
    referer = 'https://www.bilibili.com/'
    session.headers['Referer'] = referer
    key = {'aid': code[2:]} if code.startswith('av') else {'bvid': code}
    view = _bili_data(session, 'web-interface/view', key)
    part = next((item for item in view['pages'] if item['page'] == page), None)
    if not part:
        raise ValueError('B站没有该分集，请检查链接中的分集编号')
    bvid = view['bvid']
    play = _bili_data(session, 'player/playurl', dict(
        bvid=bvid, cid=part['cid'], fnval=4048, qn=127, fourk=1))
    if play.get('is_preview') or play.get('is_drm'):
        raise ValueError('当前作品仅限试看或受保护，无法保存完整视频')
    # Only ask yt-dlp to decode tracks supplied by the site's player. Report
    # unavailable qualities in the GUI instead of emitting CLI diagnostics.
    tracks = BilibiliBaseIE().extract_formats({**play, 'support_formats': []})
    labels = dict(zip(play.get('accept_quality') or [], play.get('accept_description') or []))
    formats = []
    for f in tracks:
        if not f.get('url') or f.get('fragments') or f.get('has_drm'):
            continue
        if not f.get('height') and f.get('quality') in labels:
            # Older uploads expose only a combined track and label such as “高清 720P”.
            height = re.search(r'(\d+)\s*[pP]', labels[f['quality']])
            if height:
                f['height'] = int(height[1])
        f['protocol'] = urlsplit(f['url']).scheme
        f['http_headers'] = {'User-Agent': _DESKTOP, 'Referer': referer}
        formats.append(f)
    available = max((f.get('quality') or 0 for f in formats if f.get('vcodec') != 'none'), default=0)
    if not formats or not any(f.get('vcodec') != 'none' for f in formats):
        raise ValueError('B站未提供可下载的视频，请登录并确认有播放权限')
    collection, entries = _bili_parts(view, page) if expand else ('', [])
    current = next((p for p in entries if p['selected']), {})
    title = part.get('part') if len(view['pages']) > 1 else None
    return dict(platform='B站', id=f'{bvid}_p{page}', title=title or view['title'],
                author=(view.get('owner') or {}).get('name') or '未知作者',
                duration=part.get('duration') or view.get('duration') or 0,
                cover=view.get('pic') or '', url=_bili_url(bvid, page), formats=formats,
                collection=collection, entries=entries, index=current.get('index', page),
                login_hint=max(play.get('accept_quality') or [0]) > available,
                watermark='unknown')


def _douyin_item(session, vid):
    if session.cookies:
        # Use only the user's own in-app session. Do not forward it to a parser service.
        r = session.get('https://www.douyin.com/aweme/v1/web/aweme/detail/',
                        params={'aweme_id': vid}, timeout=(5, 12), allow_redirects=False)
        if r.ok and 'json' in r.headers.get('Content-Type', ''):
            item = r.json().get('aweme_detail')
            if item and str(item.get('aweme_id')) == vid:
                return item
    session.headers['User-Agent'] = _MOBILE
    r = session.get(f'https://www.iesdouyin.com/share/video/{vid}/',
                    timeout=(5, 12), allow_redirects=False)
    r.raise_for_status()
    html = r.content.decode('utf-8', errors='replace')
    marker = re.search(r'window\._ROUTER_DATA\s*=\s*', html)
    if marker:
        state = json.JSONDecoder().raw_decode(html, marker.end())[0]
        for row in state.get('loaderData', {}).values():
            response = (row or {}).get('videoInfoRes') or {}
            for item in response.get('item_list') or []:
                if str(item.get('aweme_id')) == vid:
                    return item
            if response.get('filter_list'):
                raise ValueError('抖音当前限制此作品的分享播放，无法解析')
    raise ValueError('抖音未返回视频信息，请登录后重试，或检查作品是否公开')


def _playback_source(session, video):
    """Validate the normal player for the same public video, without fetching its body."""
    addr = video.get('play_addr') or {}
    media_id = addr.get('uri') or ''
    if not re.fullmatch(r'[a-zA-Z0-9_-]{6,128}', media_id):
        return
    # Only handle the platform's standard share entry. Never rewrite signed CDN URLs.
    for src in addr.get('url_list') or []:
        u = urlsplit(src)
        if (u.hostname == 'aweme.snssdk.com' and u.path == '/aweme/v1/playwm/' and
                parse_qs(u.query).get('video_id') == [media_id]):
            break
    else:
        return
    headers = {'Referer': 'https://www.douyin.com/', 'User-Agent': session.headers['User-Agent']}
    short_side = min(int(video.get('height') or 0), int(video.get('width') or 0))
    ratios = ('1080p', '720p') if short_side >= 1080 else ('720p',)
    for ratio in ratios:
        url = 'https://aweme.snssdk.com/aweme/v1/play/?' + urlencode(
            {'video_id': media_id, 'ratio': ratio, 'line': 0})
        try:
            with session.head(url, headers=headers, timeout=(4, 7), allow_redirects=False) as r:
                if not r.is_redirect:
                    if r.status_code in (401, 403, 429):
                        return
                    continue
                source = r.headers['Location']
            parsed = urlsplit(source)
            if (parsed.scheme != 'https' or not (parsed.hostname or '').endswith('.douyinvod.com')
                    or _marked_url(source)):
                continue
            with session.head(source, headers=headers, timeout=(4, 7), allow_redirects=False) as r:
                if r.status_code in (401, 403, 429):
                    return
                if r.status_code != 200 or not r.headers.get('Content-Type', '').lower().startswith('video/'):
                    continue
                size = int(r.headers.get('Content-Length') or 0)
                if size > 0:
                    # Different requested ratios can resolve to the very same file.
                    return dict(url=source, protocol='https', ext='mp4', format_id='douyin-player',
                                filesize=size, http_headers=headers)
        except (requests.RequestException, ValueError):
            continue


def _marked_url(url):
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    return '/playwm/' in parsed.path.lower() or any(
        v.lower() not in ('0', 'false', 'none') for k in ('watermark', 'wm', 'is_watermark', 'watermark_type')
        for v in query.get(k, []))


def _douyin(session, url):
    vid = url.split('/')[-1]
    item = _douyin_item(session, vid)
    video = item.get('video') or {}
    if item.get('images') or not video:
        raise ValueError('该作品不是普通视频，暂不支持图文或直播')
    # Keep a marked source for audio extraction only.
    choices = {'none': [], 'unknown': [], 'yes': []}
    for variant in [video, *(video.get('bit_rate') or [])]:
        addr = variant.get('play_addr') or {}
        for src in addr.get('url_list') or []:
            if not src.startswith(('https://', 'http://')):
                continue
            path = urlsplit(src).path
            flag = variant.get('has_watermark', addr.get('has_watermark'))
            if _marked_url(src) or flag in (True, 1, '1', 'true'):
                mark = 'yes'
            elif '/play/' in path or flag in (False, 0, '0', 'false'):
                mark = 'none'
            else:
                mark = 'unknown'
            formats = choices[mark]
            formats.append(dict(url=src, protocol=urlsplit(src).scheme, ext='mp4',
                                format_id=f'douyin-{len(formats)}',
                                width=addr.get('width') or variant.get('width') or video.get('width'),
                                height=addr.get('height') or variant.get('height') or video.get('height'),
                                fps=variant.get('FPS'), tbr=(variant.get('bit_rate') or 0) / 1000
                                if variant is not video else 0,
                                http_headers={'User-Agent': session.headers['User-Agent'],
                                              'Referer': 'https://www.douyin.com/'}))
    if not choices['none']:
        playback = _playback_source(session, video)
        if playback:
            choices['none'].append(playback)
    for mark, formats in choices.items():
        if formats:
            break
    else:
        raise ValueError('抖音未提供可用的播放地址，请登录并确认有播放权限')
    covers = (video.get('cover') or {}).get('url_list') or []
    return dict(platform='抖音', id=vid, title=(item.get('desc') or '').strip() or f'抖音视频 {vid}',
                author=(item.get('author') or {}).get('nickname') or '未知作者',
                duration=(video.get('duration') or item.get('duration') or 0) / 1000,
                cover=covers[0] if covers else '', url=url, formats=formats, entries=[],
                collection='', login_hint=False, watermark=mark)


def resolve(url: str, cookiefile: str = '', expand: bool = True) -> dict:
    links = parse_inputs(url)
    if len(links) != 1:
        raise ValueError('请提供一条有效的抖音或 B站视频链接')
    try:
        with requests.Session() as session:
            session.headers['User-Agent'] = _DESKTOP
            url = _expand_short(session, links[0])
            if cookiefile and Path(cookiefile).is_file():
                jar = MozillaCookieJar(cookiefile)
                jar.load(ignore_discard=True)
                session.cookies.update(jar)
            if url.startswith(_SPACE):
                return _bili_collection(session, url, expand)
            return _bilibili(session, url, expand) if url.startswith(_BILI) else _douyin(session, url)
    except requests.Timeout:
        raise ValueError('连接平台超时，请检查网络后重试') from None
    except requests.HTTPError as exc:
        status = exc.response.status_code
        if status in (412, 429):
            raise ValueError('平台限制了访问频率，请稍后重试') from None
        if status in (401, 403):
            raise ValueError('平台拒绝访问，请登录后重试') from None
        raise ValueError(f'平台请求失败（HTTP {status}），请检查链接或稍后重试') from None
    except (requests.exceptions.JSONDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise ValueError('平台返回的作品信息不完整，请稍后重试') from None
    except requests.exceptions.ProxyError:
        raise ValueError('无法连接系统代理，请检查代理服务是否正常运行') from None
    except requests.exceptions.SSLError:
        raise ValueError('HTTPS 证书验证失败，请检查系统时间和证书设置') from None
    except requests.RequestException as exc:
        cause = exc
        while cause is not None:
            if isinstance(cause, FileNotFoundError):
                raise ValueError('缺少 HTTPS 组件，请检查软件目录中的 components 文件夹') from None
            if getattr(cause, 'winerror', None) == 10013:
                raise ValueError('系统禁止此程序联网，请检查网络访问权限') from None
            cause = cause.__context__
        raise ValueError('无法连接平台，请检查网络后重试') from None
    except FileNotFoundError:
        raise ValueError('无法找到本地文件，请检查软件组件和登录状态') from None
    except OSError:
        raise ValueError('无法读取当前登录信息，请重新登录') from None
