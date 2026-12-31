"""Desktop application for Douyin and Bilibili."""
import sqlite3
import time
from urllib.parse import urlsplit

import requests
from PySide6.QtCore import Qt, Signal, QThreadPool, QTimer, QSize, Slot
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QMessageBox, QPlainTextEdit, QStackedWidget,
    QWidget, QDialog,
)

import resolver
import downloader
from storage import Library
from tasks import Job, open_local
from views import (
    BLUE, INK, Elided, Preview, layout, label, frame, button, combo, scroll,
    empty, clear, icon, cover_pixmap,
)

APP_NAME = 'LinkToMedia'
PLATFORMS = ('抖音', 'B站')
NAV = [('视频解析', 'link'), ('下载任务', 'tray'), ('下载历史', 'history'), ('软件设置', 'settings')]


def platform(url):
    return '抖音' if 'douyin.com' in urlsplit(url).netloc else 'B站'


def thumbnail(url):
    if url.startswith('http://'):
        url = 'https://' + url[7:]
    if not url.startswith('https://'):
        return None
    with requests.get(url, stream=True, timeout=(4, 7)) as r:
        r.raise_for_status()
        data = bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            if len(data) > 8 * 1024 * 1024:
                return None
    return QImage.fromData(bytes(data))


class Window(QWidget):
    dispatch = Signal(object, object)

    def __init__(self, root):
        super().__init__()
        self.root = root
        self.library = Library(root)
        self.cookies = {'抖音': root / 'cache' / 'dy.session', 'B站': root / 'cache' / 'bili.session'}
        self.remove_sessions()
        self.jobs = []
        self.cards = []
        self.version = 0
        self.closing = False
        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(6)
        self.dispatch.connect(self.receive, Qt.QueuedConnection)
        self.setObjectName('main')
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 740)
        self.setMinimumSize(906, 610)
        main = layout(self, row=True, gap=0)
        side = frame('side')
        side.setFixedWidth(201)
        menu = layout(side, pad=(15, 26, 15, 20), gap=6)
        brand = layout(row=True, gap=8, pad=(6, 0, 0, 0))
        logo = label('')
        logo.setPixmap(icon('logo').pixmap(36, 36))
        brand.addWidget(logo)
        brand.addWidget(label(APP_NAME, 'brand'))
        brand.addStretch()
        menu.addLayout(brand)
        menu.addSpacing(29)
        self.nav = []
        for i, (name, glyph) in enumerate(NAV):
            b = button('   ' + name, lambda checked=False, n=i: self.go(n), 'nav')
            b.setCheckable(True)
            b.setIconSize(QSize(20, 20))
            self.nav.append(b)
            menu.addWidget(b)
        menu.addStretch()
        menu.addWidget(frame('line'))
        menu.addSpacing(9)
        folder = button('  打开下载目录', self.open_folder, 'ghost', 'folder')
        menu.addWidget(folder, 0, Qt.AlignLeft)
        main.addWidget(side)
        self.pages = QStackedWidget()
        main.addWidget(self.pages, 1)
        self.preview_page()
        self.task_page()
        self.history_page()
        self.settings_page()
        self.go(0)

    def remove_sessions(self):
        for p in self.cookies.values():
            p.unlink(missing_ok=True)

    def cookie(self, site):
        return str(self.cookies[site]) if self.cookies[site].exists() else ''

    def run(self, work, callback, priority=0):
        def job():
            try:
                value = work()
            except Exception as exc:
                value = exc
            self.dispatch.emit(callback, value)
        self.pool.start(job, priority)

    @Slot(object, object)
    def receive(self, callback, value):
        if not self.closing:
            callback(value)

    @staticmethod
    def explain(error):
        if isinstance(error, (PermissionError, FileExistsError)):
            return '无法写入文件，请检查文件名和保存目录权限。'
        if isinstance(error, OSError):
            return '文件操作失败，请检查磁盘空间和文件夹权限。'
        if isinstance(error, ValueError):
            return str(error)[:160]
        return '处理失败，请检查网络、作品访问权限和软件组件后重试。'

    def page(self, title):
        area = QWidget()
        box = layout(area, pad=(30, 25, 30, 21), gap=17)
        header = layout(row=True, gap=10)
        name = label(title, 'title')
        name.setMinimumHeight(40)
        header.addWidget(name)
        header.addStretch()
        box.addLayout(header)
        self.pages.addWidget(area)
        return box, header

    def go(self, n):
        self.pages.setCurrentIndex(n)
        for i, b in enumerate(self.nav):
            b.setChecked(i == n)
            b.setIcon(icon(NAV[i][1], BLUE if i == n else INK))
        if n == 2:
            self.show_history()
        if n == 3:
            self.update_settings()

    def preview_page(self):
        box, header = self.page('视频解析')
        self.login_btn = button(' 平台登录', lambda: self.go(3), '', 'user')
        header.addWidget(self.login_btn)
        paste = frame('paste')
        p = layout(paste, pad=(17, 14, 15, 12), gap=8)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText('在这里粘贴抖音、B 站链接或整段分享文案…')
        self.input.setTabChangesFocus(True)
        self.input.setFixedHeight(68)
        p.addWidget(self.input)
        p.addWidget(frame('line'))
        actions = layout(row=True, gap=8)
        self.status = Elided('支持多个链接、BV 号和 AV 号，粘贴后自动解析', 'muted')
        actions.addWidget(self.status, 1)
        self.erase = button('清空', self.input.clear, 'ghost')
        self.erase.setVisible(False)
        actions.addWidget(self.erase)
        actions.addWidget(button(' 粘贴链接', self.paste, 'primary', 'copy'))
        p.addLayout(actions)
        box.addWidget(paste)
        self.timer = QTimer(self, singleShot=True, interval=430)
        self.timer.timeout.connect(self.parse)
        self.input.textChanged.connect(self.changed)
        self.batch = QWidget()
        group = layout(self.batch, row=True, gap=8)
        self.count = label('解析结果', 'heading')
        group.addWidget(self.count)
        group.addStretch()
        self.common = combo([('', '最高画质')])
        self.common.currentIndexChanged.connect(self.apply_quality)
        group.addWidget(self.common)
        self.format = combo([('audio', '原始音轨'), ('mp3', 'MP3')])
        self.format.currentIndexChanged.connect(self.apply_audio)
        group.addWidget(self.format)
        group.addWidget(button('批量下载音频', lambda: self.enqueue(self.cards, 'audio'), 'secondary'))
        group.addWidget(button('批量下载视频', lambda: self.enqueue(self.cards, 'video'), 'primary'))
        box.addWidget(self.batch)
        self.batch.hide()
        self.results = layout(gap=12)
        self.view = scroll(self.results)
        box.addWidget(self.view, 1)
        self.show_empty()
        foot = layout(row=True, gap=4)
        folder_icon = label('')
        folder_icon.setPixmap(icon('folder', '#7c8aa2').pixmap(17, 17))
        foot.addWidget(folder_icon)
        foot.addWidget(label(' 保存到  ', 'muted'))
        self.folder = Elided(str(self.library.folder), 'muted')
        foot.addWidget(self.folder, 1)
        foot.addWidget(button('更改位置', self.change_folder, 'text'))
        box.addLayout(foot)

    def show_empty(self, title='等待粘贴链接', hint='解析完成后，在这里选择画质、下载视频或提取音频'):
        clear(self.results)
        self.cards = []
        self.batch.hide()
        self.results.setAlignment(Qt.AlignmentFlag(0))
        self.results.addWidget(empty(title, hint), 1)

    def paste(self):
        text = QApplication.clipboard().text().strip()
        if not text:
            self.status.full('剪贴板中没有可粘贴的文字')
            return
        self.input.setPlainText(text)
        self.input.setFocus()

    def changed(self):
        self.version += 1
        self.timer.stop()
        content = bool(self.input.toPlainText().strip())
        self.erase.setVisible(content)
        if content:
            self.status.full('正在识别链接…')
            self.show_empty('正在识别链接…', '支持抖音和 B 站视频')
            self.timer.start()
        else:
            self.status.full('支持多个链接、BV 号和 AV 号，粘贴后自动解析')
            self.show_empty()

    def parse(self):
        self.timer.stop()
        self.version += 1
        version = self.version
        urls = resolver.parse_inputs(self.input.toPlainText())
        if not urls:
            self.show_empty('未识别到视频链接', '请粘贴抖音或 B 站分享文案、短链接、BV 号或 AV 号')
            self.status.full('未找到支持的链接')
            return
        clear(self.results)
        self.batch.hide()
        self.cards = []
        self.results.setAlignment(Qt.AlignTop)
        count = len(urls)
        self.status.full(f'正在解析 {count} 条链接…')
        self.view.verticalScrollBar().setValue(0)
        self.completed = self.failed = 0
        self.seen = set()
        self.pending = list(enumerate(urls))
        self.slots = []
        for url in urls:
            row = frame()
            inner = layout(row, pad=16)
            inner.addWidget(Elided('正在解析    ' + url, 'muted'))
            self.slots.append(row)
            self.results.addWidget(row)
        for _ in range(min(2, count)):
            self.parse_next(version)

    def parse_next(self, version):
        if version != self.version or not self.pending:
            return
        i, url = self.pending.pop(0)
        cookie = self.cookie(platform(url))
        self.run(lambda: resolver.resolve(url, cookie),
                 lambda value: self.resolved(version, i, url, value))

    def resolved(self, version, i, url, value):
        if version != self.version:
            return
        self.completed += 1
        old = self.slots[i]
        if isinstance(value, Exception):
            self.failed += 1
            message = self.explain(value)
            box = old.layout()
            box.itemAt(0).widget().full(url)
            row = layout(row=True)
            row.addWidget(Elided(message, 'error'), 1)
            if '登录' in message:
                row.addWidget(button('登录后重试', lambda: self.login(platform(url), True), 'text'))
            row.addWidget(button('重新解析', self.parse, 'ghost', 'reload'))
            box.addLayout(row)
        elif (value['platform'], value['id'], value.get('collection')) in self.seen:
            old.hide()
        else:
            self.seen.add((value['platform'], value['id'], value.get('collection')))
            value['parsed_at'] = time.monotonic()
            card = Preview(value, self.enqueue)
            self.cards.append(card)
            self.results.replaceWidget(old, card)
            old.hide()
            old.deleteLater()
            self.slots[i] = card
            if value.get('cover'):
                def show_cover(image):
                    if version == self.version and isinstance(image, QImage) and not image.isNull():
                        card.cover.setScaledContents(True)
                        card.cover.setPixmap(cover_pixmap(image))
                self.run(lambda: thumbnail(value['cover']), show_cover, -1)
        count = len(self.slots)
        if self.completed < count:
            self.status.full(f'解析中    {self.completed} / {count}')
            self.parse_next(version)
            return
        self.cards.sort(key=lambda c: self.slots.index(c))
        n = len(self.cards)
        self.status.full(f'已解析 {n} 条' + (f'，{self.failed} 条未能解析' if self.failed else '')
                         + (f'，已去重 {count-n-self.failed} 条' if count > n + self.failed else ''))
        if n > 1:
            self.count.setText(f'已解析 {n} 条')
            self.common.blockSignals(True)
            self.common.clear()
            self.common.addItem('最高画质', '')
            for key, name in downloader.qualities(self.cards[0].info):
                if all(c.quality.findData(key) >= 0 for c in self.cards):
                    self.common.addItem(name, key)
            self.common.blockSignals(False)
            self.format.setCurrentIndex(0)
            self.batch.show()
        if any(c.info.get('login_hint') and not self.cookie(c.info['platform']) for c in self.cards):
            self.offer_login()

    def offer_login(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle('有更高画质可选')
        dialog.setText('部分 B 站视频登录后可能提供更高画质，要现在扫码登录吗？')
        dialog.setInformativeText('实际可用画质取决于作品和账号权限。')
        go = dialog.addButton('扫码登录', QMessageBox.AcceptRole)
        dialog.addButton('使用当前画质', QMessageBox.RejectRole)
        dialog.exec()
        if dialog.clickedButton() == go:
            self.login('B站', True)

    def apply_quality(self):
        for c in self.cards:
            c.quality.setCurrentIndex(max(0, c.quality.findData(self.common.currentData())))

    def apply_audio(self):
        for c in self.cards:
            c.audio.setCurrentIndex(self.format.currentIndex())

    def task_page(self):
        box, header = self.page('下载任务')
        self.active_count = label('同时下载 2 项', 'muted')
        header.addWidget(self.active_count)
        self.task_list = layout(gap=12)
        self.task_list.addWidget(empty('暂无下载任务', '在视频解析页选择视频或音频后，下载进度会显示在这里'))
        box.addWidget(scroll(self.task_list))

    def enqueue(self, cards, kind):
        chosen = [(c, p) for c in cards for p in c.selected()]
        if not chosen:
            QMessageBox.information(self, '选择分集', '请至少勾选一个分集。')
            return
        if kind == 'video':
            allowed = [(c, p) for c, p in chosen if downloader.video_allowed(c.info)]
            if not allowed:
                QMessageBox.information(self, '无水印视频', '未找到可用的无水印播放源，未添加下载任务。')
                return
            if len(allowed) < len(chosen):
                QMessageBox.information(self, '无水印视频', f'已跳过 {len(chosen)-len(allowed)} 个未找到无水印源的抖音视频。')
            chosen = allowed
        keys = {job.key for job in self.jobs if not job.done}
        for card, part in chosen:
            fmt = 'video' if kind == 'video' else card.audio.currentData()
            key = (card.info['platform'], (part or card.info)['id'], fmt)
            if key in keys:
                continue
            keys.add(key)
            if not self.jobs:
                clear(self.task_list)
                self.task_list.setAlignment(Qt.AlignTop)
            job = Job(self, card.info, part, fmt, card.quality.currentData())
            self.jobs.append(job)
            self.task_list.addWidget(job)
        self.go(1)
        self.pump()

    def pump(self):
        if self.closing:
            return
        active = sum(j.active for j in self.jobs)
        for j in self.jobs:
            if active >= 2:
                break
            if not (j.active or j.done or j.paused):
                j.start()
                active += 1
        remaining = sum(not j.done for j in self.jobs)
        paused = sum(j.active and j.paused for j in self.jobs)
        details = f'    ·    已暂停占位 {paused}' if paused else ''
        self.active_count.setText(f'进行中 {active-paused}{details}    ·    等待 {remaining-active}    ·    共 {len(self.jobs)} 项')
        self.nav[1].setText('   下载任务' + (f'   {remaining}' if remaining else ''))
        if self.pages.currentIndex() == 2:
            self.show_history()

    def history_page(self):
        box, header = self.page('下载历史')
        self.erase_history = button(' 清空历史', self.clear_history, 'ghost', 'clear')
        header.addWidget(self.erase_history)
        self.history = layout(gap=10)
        box.addWidget(scroll(self.history))

    def show_history(self):
        clear(self.history)
        data = self.library.rows()
        self.erase_history.setVisible(bool(data))
        if not data:
            self.history.setAlignment(Qt.AlignmentFlag(0))
            self.history.addWidget(empty('暂无下载历史', '已保存的视频和音频会显示在这里'))
            return
        self.history.setAlignment(Qt.AlignTop)
        for record in data:
            path = self.library.absolute(record)
            panel = frame()
            row = layout(panel, row=True, pad=16, gap=8)
            glyph = label('')
            glyph.setPixmap(icon('video' if record['kind'] == 'video' else 'audio', BLUE).pixmap(24, 24))
            row.addWidget(glyph)
            row.addSpacing(6)
            desc = layout(gap=5)
            desc.addWidget(Elided(path.name, 'heading'))
            desc.addWidget(Elided('   ·   '.join((record['platform'], record['quality'], record['created'])), 'muted'))
            row.addLayout(desc, 1)
            if path.is_file():
                row.addWidget(button('打开文件', lambda _, p=path: open_local(self, p), 'text'))
                row.addWidget(button('打开目录', lambda _, p=path: open_local(self, p.parent), 'ghost'))
            else:
                row.addWidget(label('文件已移动', 'muted'))
                row.addWidget(button('重新解析', lambda _, u=record['url']: self.reparse(u), 'text'))
            self.history.addWidget(panel)

    def reparse(self, url):
        self.go(0)
        self.input.setPlainText(url)

    def clear_history(self):
        choice = QMessageBox.question(self, '清空下载历史', '只清除下载记录，保留已下载的文件。\n清空后无法再根据这些记录判断重复或画质升级，是否继续？')
        if choice == QMessageBox.Yes:
            self.library.clear()
            self.show_history()

    def settings_page(self):
        box, _ = self.page('软件设置')
        location = frame()
        body = layout(location, pad=21, gap=12)
        body.addWidget(label('下载位置', 'heading'))
        row = layout(row=True)
        self.folder_setting = Elided('', 'muted')
        row.addWidget(self.folder_setting, 1)
        row.addWidget(button('更改位置', self.change_folder))
        body.addLayout(row)
        body.addWidget(label('按平台和文件类型自动分类，合集保存到独立文件夹。', 'muted'))
        box.addWidget(location)
        account = frame()
        body = layout(account, pad=21, gap=14)
        body.addWidget(label('平台登录', 'heading'))
        body.addWidget(label('默认免登录。使用平台官方页面或二维码登录，关闭软件时清除本次会话。', 'muted'))
        self.login_controls = {}
        for site in PLATFORMS:
            body.addWidget(frame('line'))
            row = layout(row=True)
            row.addWidget(label(site))
            row.addStretch()
            status = label('', 'muted')
            row.addWidget(status)
            action = button('登录', lambda _, s=site: self.account_action(s), 'secondary')
            self.login_controls[site] = status, action
            row.addWidget(action)
            body.addLayout(row)
        box.addWidget(account)
        box.addStretch()

    def account_action(self, site):
        if self.cookie(site):
            self.cookies[site].unlink(missing_ok=True)
            self.update_settings()
            self.input.clear()
        else:
            self.login(site, bool(self.input.toPlainText().strip()))

    def login(self, site, again):
        from login import LoginDialog
        dlg = LoginDialog(site, self.cookies[site], self)
        accepted = dlg.exec() == QDialog.Accepted
        dlg.deleteLater()
        if accepted:
            self.update_settings()
            if again:
                self.go(0)
                self.parse()

    def update_settings(self):
        self.folder_setting.full(str(self.library.folder))
        for site, (status, action) in self.login_controls.items():
            status.setText('已登录' if self.cookie(site) else '未登录')
            action.setText('退出登录' if self.cookie(site) else '扫码登录')

    def open_folder(self):
        try:
            self.library.folder.mkdir(exist_ok=True, parents=True)
            open_local(self, self.library.folder)
        except OSError:
            QMessageBox.warning(self, '无法打开', '请检查下载目录的写入权限。')

    def change_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, '选择下载位置', str(self.library.folder),
                    QFileDialog.ShowDirsOnly | QFileDialog.DontUseNativeDialog)
        if chosen:
            try:
                self.library.set_folder(chosen)
            except (ValueError, OSError, sqlite3.Error) as exc:
                QMessageBox.warning(self, '无法更改位置', self.explain(exc))
                return
            self.folder.full(str(self.library.folder))
            self.update_settings()

    def closeEvent(self, event):
        unfinished = [j for j in self.jobs if not j.done]
        if unfinished:
            if QMessageBox.question(self, f'退出 {APP_NAME}', '退出将取消未完成的下载，下次打开无法继续。确定退出吗？') != QMessageBox.Yes:
                event.ignore()
                return
        self.closing = True
        self.timer.stop()
        for job in unfinished:
            job.control.cancel()
        event.accept()

    def shutdown(self):
        self.remove_sessions()
        self.library.db.close()
