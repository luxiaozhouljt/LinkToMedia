"""Two-slot job queue. Only the GUI thread changes the library or widgets."""
import time

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QProgressBar, QMessageBox

import downloader
import resolver
from storage import destination, rank
from views import Elided, layout, button, label, duration, clear


def open_local(parent, path):
    if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        QMessageBox.warning(parent, '无法打开', '文件可能已移动，或未安装可用的播放器。')


class Job(QFrame):
    def __init__(self, owner, info, part, kind, quality):
        super().__init__()
        self.setObjectName('card')
        self.owner = owner
        self.kind, self.quality = kind, quality
        self.info = info if not part or part['id'] == info['id'] else None
        self.item = {k: info.get(k) for k in ('platform', 'id', 'title', 'author', 'url', 'collection', 'index')}
        if part:
            self.item.update(part, digits=max(2, len(str(len(info['entries'])))))
        self.key = (info['platform'], self.item['id'], kind)
        body = layout(self, pad=17, gap=10)
        head = layout(row=True)
        head.addWidget(Elided(self.item['title'], 'heading'), 1)
        self.state = label('', 'blue')
        head.addWidget(self.state)
        body.addLayout(head)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        body.addWidget(self.bar)
        foot = layout(row=True, gap=4)
        self.detail = Elided('', 'muted')
        foot.addWidget(self.detail, 1)
        self.actions = layout(row=True, gap=4)
        foot.addLayout(self.actions)
        body.addLayout(foot)
        self.reset()

    def reset(self):
        self.control = downloader.Control()
        self.active = self.paused = self.done = False
        self.target = None
        self.spec = None
        self.refreshed = False
        self.state.setText('排队中')
        self.bar.setValue(0)
        tag = {'video': '视频', 'audio': '原始音轨', 'mp3': 'MP3'}[self.kind]
        self.detail.full(f"{self.item['platform']}    ·    {tag}")
        clear(self.actions)
        self.toggle = button('暂停', self.pause, 'text')
        self.actions.addWidget(self.toggle)
        self.actions.addWidget(button('取消', self.cancel, 'ghost'))

    def start(self):
        self.active = True
        self.state.setText('准备下载')
        cookie = self.owner.cookie(self.item['platform'])
        if self.info and time.monotonic() - self.info.get('parsed_at', 0) > 600:
            self.info = None

        def prepare():
            self.control.check()
            info = self.info or resolver.resolve(self.item['url'], cookie, expand=False)
            return info, downloader.plan(info, self.kind, self.quality)
        self.owner.run(prepare, self.prepared)

    def prepared(self, result):
        if self.control.stopped.is_set() or isinstance(result, Exception):
            self.finish(result if isinstance(result, Exception) else downloader.Cancelled())
            return
        self.info, self.spec = result
        self.item['author'] = self.info.get('author')
        old = self.owner.library.existing(self.key)
        if old:
            if rank(self.spec) <= rank(old):
                self.target = self.owner.library.absolute(old)
                return self.finish(None, skipped=True)
            message = f"{self.item['title']}\n已有 {old['quality']}，是否另存 {self.spec['quality']} 版本？\n原文件将保留。"
            if QMessageBox.question(self, '可提升画质', message) != QMessageBox.Yes:
                self.target = self.owner.library.absolute(old)
                return self.finish(None, skipped=True)
        if self.control.stopped.is_set():
            self.finish(downloader.Cancelled())
            return
        self.target = destination(self.owner.library.folder, self.item, self.spec,
                                  {j.target for j in self.owner.jobs if j.active})
        self.state.setText('已暂停' if self.paused else '下载中')
        cookie = self.owner.cookie(self.info['platform'])

        def transfer():
            def report(fraction, speed, eta):
                self.owner.dispatch.emit(self.progress, (fraction, speed, eta))
            downloader.download(self.info, self.spec, self.target, self.control, report, cookie)
        self.owner.run(transfer, self.transferred)

    def transferred(self, error):
        if isinstance(error, downloader.LinkExpired) and not self.refreshed and not self.control.stopped.is_set():
            self.refreshed = True
            self.info = self.target = None
            self.start()
            return
        self.finish(error)

    def progress(self, update):
        if self.done or self.paused or self.control.stopped.is_set():
            return
        fraction, speed, eta = update
        self.bar.setValue(int(fraction * 1000))
        self.state.setText('处理中' if fraction >= .96 and not speed else f'下载中  {fraction:.1%}')
        rate = f'{speed/1048576:.1f} MB/s' if speed >= 1048576 else f'{speed/1024:.0f} KB/s'
        self.detail.full('    ·    '.join(s for s in (self.item['platform'], self.spec['quality'],
                         rate if speed else '', f'剩余 {duration(eta)}' if eta else '') if s))

    def pause(self):
        self.paused = not self.paused
        if self.paused:
            self.control.pause()
            self.state.setText('已暂停')
        else:
            self.control.resume()
            self.state.setText('下载中' if self.active else '排队中')
        self.owner.pump()
        self.toggle.setText('继续' if self.paused else '暂停')

    def cancel(self):
        self.control.cancel()
        if self.active:
            self.state.setText('取消中')
            self.toggle.setEnabled(False)
        else:
            self.finish(downloader.Cancelled())

    def retry(self):
        if any(j.key == self.key and not j.done for j in self.owner.jobs):
            return
        self.info = None
        self.reset()
        self.owner.pump()

    def finish(self, error=None, skipped=False):
        self.active = False
        self.done = True
        clear(self.actions)
        if error is not None:
            cancelled = self.control.stopped.is_set() or isinstance(error, downloader.Cancelled)
            self.state.setText('已取消' if cancelled else '下载失败')
            self.detail.full('已停止下载' if cancelled else self.owner.explain(error))
            self.actions.addWidget(button('重试', self.retry, 'text', 'reload'))
        else:
            self.bar.setValue(1000)
            self.state.setText('已跳过重复文件' if skipped else '已完成')
            self.detail.full(self.target.name)
            if not skipped:
                try:
                    self.owner.library.record(self.item, self.spec, self.target)
                except Exception:
                    self.detail.full('文件已保存，写入历史失败，请检查磁盘空间。')
            self.actions.addWidget(button('打开文件', lambda: open_local(self, self.target), 'text'))
            self.actions.addWidget(button('打开目录', lambda: open_local(self, self.target.parent), 'ghost'))
        self.info = self.spec = None
        self.owner.pump()
