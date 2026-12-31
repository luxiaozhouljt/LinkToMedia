import json
import unittest
from unittest.mock import patch

import requests

import resolver
import downloader


def response(data='', location=None):
    r = requests.Response()
    r.status_code = 302 if location else 200
    if location:
        r.headers['Location'] = location
    if isinstance(data, dict):
        data = json.dumps(data)
    r._content = data.encode()
    r._content_consumed = True
    return r


class ResolverTests(unittest.TestCase):
    def test_mixed_shares(self):
        text = ('3.41 复制 https://v.douyin.com/Ab_4d-/，打开抖音。'
                'BV1vL411G7N7  https://m.bilibili.com/video/BV1vL411G7N7/?p=1&share=foo '
                'BV1vL411G7N7?p=2 AV2341234\n[b站](https://b23.tv/foo) '
                'https://www.douyin.com/discover?modal_id=1234567890123456789 '
                'https://www.iesdouyin.com/share/video/1234567890123456789/?foo=2')
        self.assertEqual(resolver.parse_inputs(text), [
            'https://v.douyin.com/Ab_4d-', 'https://www.bilibili.com/video/BV1vL411G7N7',
            'https://www.bilibili.com/video/BV1vL411G7N7?p=2',
            'https://www.bilibili.com/video/av2341234', 'https://b23.tv/foo',
            'https://www.douyin.com/video/1234567890123456789'])

    def test_other_sites_never_requested(self):
        self.assertEqual(resolver.parse_inputs(
            'https://b23.tv.example.org/id https://www.douyin.com@host/video/123456 '
            'https://example.org/BV1vL411G7N7 XAV1234Y'), [])
        with patch('requests.Session.get', return_value=response(location='https://other.example/')) as get:
            with self.assertRaisesRegex(ValueError, '短链接'):
                resolver.resolve('https://b23.tv/id')
            self.assertEqual(get.call_count, 1)

    def test_douyin_note_messages(self):
        target = 'https://www.iesdouyin.com/share/note/1234567890123456789/'
        canonical = 'https://www.douyin.com/note/1234567890123456789'
        self.assertEqual(resolver.parse_inputs(f'{target} {canonical}'), [canonical])
        for url in (target, canonical, 'https://v.douyin.com/Example/', 'https://v.douyin.com/Example'):
            with self.subTest(url=url), patch('requests.Session.get', return_value=response(location=target)) as get:
                with self.assertRaisesRegex(ValueError, '这是抖音图文作品，请粘贴视频分享链接'):
                    resolver.resolve(url)
                self.assertEqual(get.call_count, int('v.douyin' in url))

    def test_share_page(self):
        target = 'https://www.iesdouyin.com/share/video/6543210/?share=123'
        source = 'https://cdn.example.org/playwm/?id=demo'
        item = {'aweme_id': '6543210', 'desc': '标题', 'author': {'nickname': '作者'},
                'video': {'width': 720, 'height': 1280, 'duration': 15450,
                          'play_addr': {'url_list': [source]}}}
        data = {'loaderData': {'empty': None, 'post': {'videoInfoRes': {'item_list': [item]}}}}
        html = '<script>window._ROUTER_DATA = ' + json.dumps(data) + ';</script>'
        with patch('requests.Session.get', side_effect=[response(location=target), response(html)]):
            info = resolver.resolve('https://v.douyin.com/abc/')
        self.assertEqual(info['watermark'], 'yes')
        self.assertEqual(info['duration'], 15.45)
        self.assertEqual(info['formats'][0]['url'], source)
        self.assertEqual(info['author'], '作者')

    def test_prefer_explicit_watermark_free_variant(self):
        video = {'play_addr': {'url_list': ['https://a.example/playwm/?id=1']},
                 'bit_rate': [{'play_addr': {'url_list': ['https://a.example/play/?id=1']}}]}
        with patch('resolver._douyin_item', return_value={'video': video}):
            info = resolver.resolve('https://www.douyin.com/video/6543210')
        self.assertEqual(info['watermark'], 'none')
        self.assertEqual([f['url'] for f in info['formats']], ['https://a.example/play/?id=1'])

    def test_normal_player_checked_before_selecting(self):
        share = 'https://aweme.snssdk.com/aweme/v1/playwm/?video_id=testmovie&ratio=720p&line=0'
        video = dict(width=1080, height=1920, play_addr=dict(uri='testmovie', url_list=[share]))
        normal = 'https://v5.douyinvod.com/media/movie'
        good = response()
        good.headers.update({'Content-Type': 'video/mp4', 'Content-Length': '81234'})
        with patch('resolver._douyin_item', return_value={'video':video}), patch(
                'requests.Session.head',side_effect=[response(location=normal),good]) as head:
            info = resolver.resolve('https://www.douyin.com/video/6543210')
            self.assertIn('/play/?video_id=testmovie', head.call_args_list[0].args[0])
            self.assertEqual(info['watermark'], 'none')
            self.assertEqual(downloader.plan(info,'video')['streams'][0]['url'], normal)
            self.assertEqual(downloader.qualities(info), [('auto','自动画质')])

    def test_no_silent_watermark_fallback(self):
        share = 'https://aweme.snssdk.com/aweme/v1/playwm/?video_id=testmovie&ratio=720p&line=0'
        video = {'play_addr': {'uri':'testmovie','url_list':[share]}}
        for outcome in (requests.Timeout(), response(location='https://v.douyinvod.com/playwm/'),
                        response(location='https://other.example/test'),response('blocked')):
            with patch('resolver._douyin_item', return_value={'video':video}), patch(
                    'requests.Session.head',side_effect=[outcome]):
                info = resolver.resolve('https://www.douyin.com/video/6543210')
                self.assertFalse(downloader.qualities(info))
                with self.assertRaisesRegex(ValueError, '无水印'):
                    downloader.plan(info, 'video')
                self.assertEqual(downloader.plan(info,'audio')['streams'][0]['url'],share)

    def test_part_selection_and_quality(self):
        view = {'title': '基础教学', 'bvid': 'BV1ms411Q7vw',
                'pages': [{'page': n, 'part': f'课程{n}', 'cid': n + 50} for n in range(1, 6)]}
        play = {'quality': 64, 'durl': [{'url': 'https://cdn.example.org/demo.mp4'}],
                'accept_quality': [80, 64], 'accept_description': ['1080P', '高清 720P']}
        with patch('resolver._bili_data', side_effect=[view, play]) as api:
            info = resolver.resolve('BV1ms411Q7vw?p=4')
        self.assertEqual(api.call_args.args[-1]['cid'], 54)
        self.assertEqual(info['title'], '课程4')
        self.assertEqual(info['formats'][0]['height'], 720)
        self.assertTrue(info['login_hint'])
        selected = [e for e in info['entries'] if e['selected']]
        self.assertEqual([e['index'] for e in selected], [4])
        self.assertEqual(selected[0]['id'], info['id'])
        with patch('resolver._bili_data', side_effect=[view, play]):
            item = resolver.resolve(selected[0]['url'], expand=False)
        self.assertEqual(item['id'], info['id'])
        self.assertFalse(item['entries'])

    def test_collection_with_distinct_videos(self):
        episodes = [{'title': '甲', 'bvid': 'BV1ms411Q7vw'}, {'title': '乙', 'bvid': 'BV1vL411G7N7'}]
        view = {'pages': [{'page': 1}], 'bvid': 'BV1vL411G7N7',
                'ugc_season': {'title': '合集', 'sections': [{'episodes': episodes}]}}
        name, entries = resolver._bili_parts(view, 1)
        self.assertEqual(name, '合集')
        self.assertEqual([e['selected'] for e in entries], [False, True])

    def test_standalone_collection(self):
        url = 'https://space.bilibili.com/1234/lists/987?type=season'
        alias = 'https://space.bilibili.com/1234/channel/collectiondetail?sid=987'
        self.assertEqual(resolver.parse_inputs(f'{alias} {url} {url}&spm_id_from=123'), [url])
        self.assertFalse(resolver.parse_inputs('https://space.bilibili.com/1234/favlist?fid=987'))
        self.assertFalse(resolver.parse_inputs('https://space.bilibili.com/1234'))
        episodes = [dict(bvid=f'BV1{i:09d}', title=f'课程 {i}') for i in range(1, 32)]
        for selected in (1, 31):
            pages = [dict(meta={'name': '合集'}, page={'total': 31}, archives=items)
                     for items in (episodes[:30], episodes[30:])]
            link = url if selected == 1 else url + '&bvid=BV1000000031'
            with patch('resolver._bili_data', side_effect=pages), patch('resolver._bilibili', return_value={}):
                info = resolver.resolve(link)
            self.assertEqual([e['index'] for e in info['entries'] if e['selected']], [selected])
            self.assertEqual(len(info['entries']), 31)
            self.assertEqual(info['collection'], '合集')

    def test_series_with_current_episode(self):
        episodes = [{'title': '甲', 'bvid': 'BV1ms411Q7vw'}, {'title': '乙', 'bvid': 'BV1vL411G7N7'}]
        data = [{'meta': {'name': '系列课'}}, {'archives': episodes, 'page': {'total': 2}}]
        with patch('resolver._bili_data', side_effect=data), patch('resolver._bilibili', return_value={}):
            info = resolver.resolve('https://www.bilibili.com/list/1234?sid=987&bvid=BV1vL411G7N7')
        self.assertEqual(info['collection'], '系列课')
        self.assertEqual(info['index'], 2)

    def test_failure_messages(self):
        with patch('requests.Session.get', side_effect=requests.Timeout):
            with self.assertRaisesRegex(ValueError, '超时'):
                resolver.resolve('av1234')
        with patch('requests.Session.get', return_value=response({'code': -101})):
            with self.assertRaisesRegex(ValueError, '登录'):
                resolver.resolve('av1234')

    def test_tls_component_and_proxy_failures_are_distinct(self):
        def missing_file(*args, **kwargs):
            try:
                raise FileNotFoundError('private-path')
            except FileNotFoundError as exc:
                raise requests.ConnectionError('Connection aborted', exc)

        for failure, expected in [
            (missing_file, 'HTTPS 组件'),
            (requests.exceptions.SSLError('internal'), '证书'),
            (requests.exceptions.ProxyError('internal'), '系统代理'),
        ]:
            with self.subTest(expected=expected), patch('requests.Session.get', side_effect=failure):
                with self.assertRaisesRegex(ValueError, expected) as error:
                    resolver.resolve('https://v.douyin.com/Example/')
                self.assertNotIn('internal', str(error.exception))
                self.assertNotIn('private-path', str(error.exception))


if __name__ == '__main__':
    unittest.main()
