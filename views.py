"""Reusable Qt widgets and artwork. No icon font or online assets required."""
from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import QPixmap, QIcon, QPainter, QPainterPath
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QWidget, QLabel, QHBoxLayout, QVBoxLayout, QPushButton, QFrame, QComboBox,
    QListWidget, QListWidgetItem, QSizePolicy, QScrollArea,
)
import downloader

BLUE = '#2765ee'
INK = '#485b77'
PATHS = {
    'down': 'M6 9l6 6 6-6',
    'link': 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7L12 5 M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7L12 19',
    'tray': 'M12 3v12m-5-5 5 5 5-5 M4 14v5q0 2 2 2h12q2 0 2-2v-5',
    'history': 'M3 4v6h6 M3.5 9a9 9 0 1 1 .5 7 M12 7v5l3 2',
    'settings': 'M4 7h9m4 0h3M4 17h3m4 0h9M17 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M11 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    'copy': 'M9 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3M9 3h6v4H9zM8 12h8M8 16h5',
    'folder': 'M3 7V5q0-1 2-1h5l3 3h7q1 0 1 2v9q0 2-2 2H5q-2 0-2-2ZM3 10h18',
    'video': 'M3 6q0-2 2-2h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2ZM10 9l5 3-5 3Z',
    'audio': 'M10 17V5l10-2v12M10 17a3.5 3 0 1 1-7 0 3.5 3 0 1 1 7 0M20 15a3.5 3 0 1 1-7 0 3.5 3 0 1 1 7 0M10 9l10-2',
    'clear': 'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',
    'check': 'M4 12l5 5L20 6',
    'user': 'M8 8a4 4 0 1 0 8 0 4 4 0 1 0-8 0M4 21a8 6 0 0 1 16 0',
    'play': 'M7 4l13 8-13 8Z',
    'pause': 'M8 5v14M16 5v14',
    'reload': 'M20 4v6h-6m6-1a8.5 8.5 0 1 0 0 7',
}
LOGO = """<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">
<defs><linearGradient id="b" x2="0.8" y2="1"><stop stop-color="#539aff"/><stop offset="1" stop-color="#1d53e9"/></linearGradient></defs>
<rect width="64" height="64" rx="17" fill="url(#b)"/>
<path d="M21 15 Q21 11 25 13 L47 26 Q51 28 47 31 L25 44 Q21 46 21 42Z" fill="white"/>
<rect x="18" y="49" width="29" height="4" rx="2" fill="#b4e4ff"/></svg>"""
EMPTY = """<svg xmlns="http://www.w3.org/2000/svg" width="236" height="142">
<defs>
<linearGradient id="pane" x2="0.5" y2="1"><stop stop-color="#fdfefe"/><stop offset="1" stop-color="#e6efff"/></linearGradient>
<linearGradient id="blue" x2="0.6" y2="1"><stop stop-color="#72b5ff"/><stop offset="1" stop-color="#2765ee"/></linearGradient>
</defs>
<ellipse cx="116" cy="73" rx="104" ry="58" fill="#f4f8ff"/>
<path d="M24 84h10m-5-5v10M196 25h10m-5-5v10" stroke-width="2" stroke="#99bffa" stroke-linecap="round"/>
<circle cx="42" cy="38" r="3" fill="#88b3fc"/><circle cx="206" cy="86" r="4" fill="#c7ddff"/>
<g transform="rotate(-10 98 61)"><rect x="50" y="18" width="115" height="84" rx="12" fill="#b8d4ff"/>
<rect x="57" y="24" width="107" height="77" rx="9" fill="#d2e5ff"/></g>
<rect x="63" y="36" width="121" height="86" rx="13" fill="#d9e6fb"/>
<rect x="63" y="31" width="121" height="86" rx="13" fill="url(#pane)" stroke="#bed4fc" stroke-width="1.5"/>
<rect x="72" y="40" rx="7" width="103" height="54" fill="#dbe9ff"/>
<path d="M114 55q0-3 3-2l20 12q3 2 0 4l-20 12q-3 1-3-2Z" fill="url(#blue)"/>
<rect x="75" y="102" rx="2" width="92" height="4" fill="#c5d7fc"/>
<rect x="75" y="102" rx="2" width="37" height="4" fill="#75a8ff"/><circle cx="112" cy="104" r="4" fill="#498aff"/>
<circle cx="175" cy="103" r="24" fill="url(#blue)" stroke="white" stroke-width="3"/>
<path d="M175 92v16m-7-6 7 7 7-7m-15 12h16" stroke="white" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


def svg(source, size):
    pix = QPixmap(size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(source.encode()).render(p)
    p.end()
    return pix


def icon(name, color=INK):
    if name == 'logo':
        return QIcon(svg(LOGO, QSize(128, 128)))
    source = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" '
              f'fill="none" stroke="{color}" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"/></svg>')
    return QIcon(svg(source, QSize(60, 60)))


STYLE = """
QWidget { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size:14px; color:#192840; }
QWidget#main, QScrollArea, QScrollArea > QWidget > QWidget { background:#f5f7fb; }
QFrame#side { background:#ffffff; border-right:1px solid #e3e9f2; }
QFrame#card { background:#ffffff; border:1px solid #e1e7f1; border-radius:14px; }
QFrame#paste { background:white; border:1px solid #d1dff4; border-radius:14px; }
QFrame#line { background:#edf0f5; max-height:1px; }
QLabel { background:transparent; }
QLabel#title { font-size:24px; font-weight:700; color:#132440; }
QLabel#brand { font-family:"Segoe UI", "Microsoft YaHei UI"; font-size:18px; font-weight:700; color:#15294a; }
QLabel#heading { font-size:16px; font-weight:600; }
QLabel#muted, QLabel#small { color:#74849d; font-size:13px; }
QLabel#small { font-size:12px; }
QLabel#blue { color:#2765ee; font-size:13px; font-weight:600; }
QLabel#error { color:#bb4826; font-size:13px; }
QLabel#success { color:#138364; font-size:13px; }
QPlainTextEdit { background:transparent; border:0; selection-background-color:#3874ef; font-size:15px; padding:0; }
QPushButton { padding:7px 13px; border:1px solid #dce4f0; border-radius:8px; background:white; color:#3d526f; min-height:19px; }
QPushButton:hover { background:#f1f6ff; border-color:#acc8ff; color:#1f60e6; }
QPushButton:pressed { background:#e0ebff; }
QPushButton#primary { color:white; border-color:#2765ee; background:#2765ee; font-weight:600; }
QPushButton#primary:hover { background:#1754d7; border-color:#1754d7; }
QPushButton#primary:pressed { background:#164abe; }
QPushButton#secondary { color:#235ce0; background:#edf3ff; border-color:#edf3ff; font-weight:600; }
QPushButton#secondary:hover { background:#deeaff; }
QPushButton#text, QPushButton#ghost { border:0; background:transparent; padding:6px 9px; font-size:13px; color:#2765ee; }
QPushButton#ghost { color:#63738d; }
QPushButton#text:hover, QPushButton#ghost:hover { background:#eaf1ff; color:#205cd8; }
QPushButton#nav { background:transparent; border:0; font-size:15px; text-align:left; color:#52637b; padding:0 16px; min-height:46px; border-radius:9px; }
QPushButton#nav:hover { background:#f5f8fe; }
QPushButton#nav:checked { background:#eaf1ff; color:#225ee6; font-weight:600; }
QPushButton:disabled, QPushButton#primary:disabled { background:#edf0f6; color:#9ca8ba; border-color:#edf0f6; }
QComboBox { padding:6px 18px 6px 9px; min-height:19px; border:1px solid #dae3ef; border-radius:7px; background:white; }
QComboBox:hover { border-color:#80a7f8; }
QComboBox::drop-down { border:0; width:20px; }
QComboBox QAbstractItemView { background:white; selection-background-color:#e7efff; selection-color:#245fdf; }
QScrollArea, QListWidget { border:0; }
QListWidget { background:#f7f9fd; border-radius:8px; padding:4px; }
QListWidget::item { min-height:28px; padding:2px; }
QListWidget::item:selected { background:#e9f1ff; color:#1d4eaf; }
QProgressBar { border:0; background:#e6edf7; border-radius:3px; max-height:6px; min-height:6px; }
QProgressBar::chunk { background:#3978fa; border-radius:3px; }
QScrollBar:vertical { border:0; width:7px; background:transparent; }
QScrollBar::handle:vertical { background:#ced8e8; min-height:28px; border-radius:3px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QCheckBox { spacing:7px; }
QToolTip { color:#16253e; background:white; border:1px solid #dce5f1; padding:4px; }
"""


def layout(parent=None, *, row=False, pad=0, gap=10):
    box = (QHBoxLayout if row else QVBoxLayout)(parent)
    box.setContentsMargins(*((pad,) * 4 if isinstance(pad, int) else pad))
    box.setSpacing(gap)
    return box


def label(text, role=''):
    item = QLabel(str(text))
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(role)
    return item


class Elided(QLabel):
    def __init__(self, text='', role=''):
        super().__init__()
        self.setObjectName(role)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.full(text)

    def full(self, text):
        self.value = text
        self.setToolTip(text)
        self.setText(self.fontMetrics().elidedText(text, Qt.ElideRight, self.width()))

    def resizeEvent(self, event):
        self.full(self.value)
        super().resizeEvent(event)


def button(text, func=None, style='', glyph=None):
    b = QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    if glyph:
        b.setIcon(icon(glyph, 'white' if style == 'primary' else BLUE if style in ('text', 'secondary') else INK))
        b.setIconSize(QSize(17, 17))
    if func:
        b.clicked.connect(func)
    return b


def frame(name='card'):
    f = QFrame()
    f.setObjectName(name)
    return f


def clear(box):
    while box.count():
        item = box.takeAt(0)
        w = item.widget()
        if w:
            w.hide()
            w.deleteLater()
        elif item.layout():
            clear(item.layout())


def empty(title, hint, art=True):
    panel = QWidget()
    stack = layout(panel, gap=8)
    stack.setAlignment(Qt.AlignCenter)
    if art:
        pic = label('')
        pic.setPixmap(svg(EMPTY, QSize(472, 284)))
        pic.setScaledContents(True)
        pic.setFixedSize(194, 117)
        stack.addWidget(pic, 0, Qt.AlignCenter)
        stack.addSpacing(4)
    stack.addWidget(label(title, 'heading'), 0, Qt.AlignCenter)
    stack.addWidget(label(hint, 'muted'), 0, Qt.AlignCenter)
    return panel


def scroll(box):
    view = QScrollArea()
    view.setWidgetResizable(True)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    body = QWidget()
    body.setLayout(box)
    view.setWidget(body)
    return view


class Choice(QComboBox):
    arrow = None

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.arrow is None:
            self.arrow = icon('down', '#63738d')
        p = QPainter(self)
        self.arrow.paint(p, self.width() - 23, (self.height() - 16) // 2, 16, 16)
        p.end()


def combo(options):
    c = Choice()
    for key, title in options:
        c.addItem(title, key)
    c.setMaxVisibleItems(12)
    c.setMinimumWidth(112)
    c.setCursor(Qt.PointingHandCursor)
    return c


def duration(seconds):
    mins, s = divmod(int(seconds or 0), 60)
    h, m = divmod(mins, 60)
    return (f'{h}:' if h else '') + f'{m:02}:{s:02}'


def cover_pixmap(image):
    size = QSize(304, 172)
    scaled = image.scaled(size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    pix = QPixmap(size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(0, 0, size.width(), size.height()), 16, 16)
    p.setClipPath(shape)
    p.drawImage((size.width() - scaled.width()) // 2, (size.height() - scaled.height()) // 2, scaled)
    p.end()
    return pix


class Preview(QFrame):
    def __init__(self, info, enqueue):
        super().__init__()
        self.info = info
        self.setObjectName('card')
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        outer = layout(self, pad=18, gap=14)
        top = layout(row=True, gap=16)
        self.cover = label('')
        self.cover.setFixedSize(152, 86)
        self.cover.setStyleSheet('background:#e9f0ff; border-radius:8px')
        self.cover.setAlignment(Qt.AlignCenter)
        self.cover.setPixmap(icon('video', BLUE).pixmap(38, 38))
        top.addWidget(self.cover)
        desc = layout(gap=6)
        desc.addWidget(Elided(info['title'], 'heading'))
        desc.addWidget(Elided(f"{info.get('author') or '未知作者'}    ·    {duration(info.get('duration'))}", 'muted'))
        status = info['platform']
        if info['platform'] == '抖音':
            status += '    ·    无水印播放源' if downloader.video_allowed(info) else '    ·    未找到无水印源，仅可提取音频'
        if info.get('login_hint'):
            status += '    ·    登录后可能有更高画质'
        desc.addWidget(Elided(status, 'blue'))
        top.addLayout(desc, 1)
        outer.addLayout(top)
        self.entries = info.get('entries') or []
        if self.entries:
            line = layout(row=True)
            self.count = Elided('', 'muted')
            line.addWidget(self.count, 1)
            line.addWidget(button('全选', lambda: self.select_all(True), 'text'))
            line.addWidget(button('取消全选', lambda: self.select_all(False), 'ghost'))
            outer.addLayout(line)
            self.parts = QListWidget()
            self.parts.setFixedHeight(min(155, len(self.entries) * 32 + 14))
            for part in self.entries:
                it = QListWidgetItem(f" {part['index']:02}   {part['title']}", self.parts)
                it.setCheckState(Qt.Checked if part.get('selected') else Qt.Unchecked)
            self.parts.itemChanged.connect(self.update_count)
            outer.addWidget(self.parts)
            self.update_count()
        bar = layout(row=True, gap=8)
        q = downloader.qualities(info)
        self.quality = combo([('', '最高画质')] + q)
        if q:
            self.quality.setItemText(0, '最高 · ' + q[0][1] if q[0][0] != 'auto' else '自动画质')
            if q[0][0] == 'auto' and len(q) == 1:
                self.quality.removeItem(1)
                self.quality.setToolTip('平台未提供可核实的分辨率，使用可用播放源。')
        else:
            self.quality.hide()
        self.audio = combo([('audio', '原始音轨'), ('mp3', 'MP3')])
        bar.addWidget(self.quality)
        bar.addWidget(self.audio)
        bar.addStretch()
        bar.addWidget(button(' 下载音频', lambda: enqueue([self], 'audio'), 'secondary', 'audio'))
        caption = ' 下载无水印视频' if info['platform'] == '抖音' else ' 下载视频'
        video = button(caption, lambda: enqueue([self], 'video'), 'primary', 'tray')
        video.setEnabled(bool(q))
        bar.addWidget(video)
        outer.addLayout(bar)

    def selected(self):
        if not self.entries:
            return [None]
        return [p for i, p in enumerate(self.entries) if self.parts.item(i).checkState() == Qt.Checked]

    def select_all(self, flag):
        self.parts.blockSignals(True)
        for i in range(len(self.entries)):
            self.parts.item(i).setCheckState(Qt.Checked if flag else Qt.Unchecked)
        self.parts.blockSignals(False)
        self.update_count()

    def update_count(self):
        self.count.full(f"{self.info.get('collection') or '分集'}    ·    已选 {len(self.selected())} / {len(self.entries)}")
