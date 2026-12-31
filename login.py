"""User-initiated, site-specific sign-in. No access to external browser profiles."""
import io
import json
from pathlib import Path

import segno
from PySide6.QtCore import QIODevice, QSaveFile, Qt, QTimer, QUrl, QUrlQuery
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkCookie, QNetworkRequest
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


def _site(host, domain):
    return host == domain or host.endswith("." + domain)


def _save_session(path, cookies, domain):
    # An empty expiration field denotes a session cookie in MozillaCookieJar.
    data = bytearray(b"# Netscape HTTP Cookie File\n")
    for cookie in cookies:
        host = cookie.domain().lower()
        if not _site(host, domain) or not (cookie.path() or "/").startswith("/"):
            continue
        fields = [host.encode(), b"TRUE" if host.startswith(".") else b"FALSE",
                  (cookie.path() or "/").encode(), b"TRUE", b"",
                  bytes(cookie.name()), bytes(cookie.value())]
        if not any(c in field for field in fields for c in (b"\t", b"\n", b"\r")):
            data += b"\t".join(fields) + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(bytes(data)) != len(data) or not out.commit():
        raise OSError("无法写入本次登录信息")


class LoginDialog(QDialog):
    def __init__(self, platform: str, cookiefile: Path, parent=None):
        super().__init__(parent)
        self.path = Path(cookiefile)
        self.setWindowTitle(f"{platform}登录")
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.button = QPushButton()
        self.button.setObjectName("primary")
        self.button.setEnabled(False)
        self.button.setAutoDefault(False)
        cancel = QPushButton("取消")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        if platform == "B站":
            self._bili(layout)
        elif platform == "抖音":
            self._douyin(layout)
        else:
            raise ValueError("未知平台")
        note = QLabel("登录信息仅供本次使用，退出软件时清除。")
        note.setStyleSheet("color: #63748b; font-size: 12px;")
        layout.addWidget(note)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(cancel)
        actions.addWidget(self.button)
        layout.addLayout(actions)

    def showEvent(self, event):
        super().showEvent(event)
        if not event.spontaneous():
            self._start()

    def _finish(self, cookies, domain):
        try:
            _save_session(self.path, cookies, domain)
        except OSError:
            self.status.setText("无法保存登录信息，请检查项目目录写入权限。")
            self.button.setEnabled(True)
            return
        self.accept()

    def _bili(self, layout):
        self.qr = QLabel()
        self.qr.setMinimumHeight(240)
        self.qr.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.qr)
        self.button.setText("刷新二维码")
        self.button.clicked.connect(self._generate)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self._response)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._request)
        self.finished.connect(self.timer.stop)
        self._start = self._generate

    def _generate(self):
        self.button.setEnabled(False)
        self.qr.clear()
        self.status.setText("正在获取哔哩哔哩官方登录二维码…")
        self.key = ""
        self._request()

    def _request(self):
        mode = "poll" if self.key else "generate"
        url = QUrl("https://passport.bilibili.com/x/passport-login/web/qrcode/" + mode)
        query = QUrlQuery("source=main-fe-header")
        if self.key:
            query.addQueryItem("qrcode_key", self.key)
        url.setQuery(query)
        req = QNetworkRequest(url)
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        req.setRawHeader(b"Referer", b"https://www.bilibili.com/")
        req.setTransferTimeout(12000)
        self.network.get(req)

    def _response(self, reply):
        reply.deleteLater()
        if not self.isVisible():
            return
        try:
            payload = json.loads(bytes(reply.readAll()))
            data = payload["data"]
            if payload["code"] != 0 or not isinstance(data, dict):
                raise ValueError
            if not self.key:
                url = QUrl(data["url"])
                if url.scheme() != "https" or not _site(url.host(), "bilibili.com"):
                    raise ValueError
                self.key = data["qrcode_key"]
                buf = io.BytesIO()
                segno.make_qr(data["url"]).save(buf, kind="png", scale=5)
                image = QPixmap()
                image.loadFromData(buf.getvalue())
                self.qr.setPixmap(image)
                self.status.setText("请使用哔哩哔哩 App 扫码登录。")
            elif data["code"] == 0:
                cookies = self.network.cookieJar().cookiesForUrl(QUrl("https://api.bilibili.com/"))
                if not any(bytes(c.name()) == b"SESSDATA" and c.value() for c in cookies):
                    raise ValueError
                self._finish(cookies, "bilibili.com")
                return
            elif data["code"] == 86090:
                self.status.setText("已扫码，请在手机上确认登录。")
            elif data["code"] != 86101:
                self.qr.clear()
                self.status.setText("二维码已失效，请刷新后重新扫码。")
                self.button.setEnabled(True)
                return
            self.timer.start(2200)
        except (ValueError, TypeError, KeyError):
            self.qr.clear()
            self.status.setText("暂时无法完成扫码登录，请检查网络后刷新二维码。")
            self.button.setEnabled(True)

    def _douyin(self, layout):
        from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView

        self.resize(980, 710)
        self.status.setText("在下方抖音官网点击「登录」，用抖音 App 扫码后点击「完成登录」。")
        self.button.setText("完成登录")
        self.button.clicked.connect(lambda: self._finish(self.cookies.values(), "douyin.com"))
        self.cookies = {}
        # No storage name means a separate off-the-record profile. Destroy it after the view.
        profile = QWebEngineProfile()
        self.web = QWebEngineView(profile, self)
        profile.setParent(self)
        self.profile = profile
        layout.addWidget(self.web, 1)
        self.web.setContextMenuPolicy(Qt.NoContextMenu)
        self.web.page().setAudioMuted(True)
        self.web.settings().setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, True)
        self.web.page().navigationRequested.connect(self._check_navigation)
        self.web.loadFinished.connect(self._loaded)
        store = profile.cookieStore()
        store.cookieAdded.connect(self._cookie)
        store.cookieRemoved.connect(self._removed)
        self.finished.connect(self.web.stop)
        self._start = lambda: self.web.setUrl(QUrl("https://www.douyin.com/"))

    def _check_navigation(self, request):
        url = request.url()
        if request.isMainFrame() and (url.scheme() != "https" or not _site(url.host(), "douyin.com")):
            request.reject()

    def _loaded(self, ok):
        if not ok and self.isVisible():
            self.status.setText("抖音登录页未能加载，请检查网络后重新打开。")

    def _removed(self, cookie):
        self._cookie(cookie, remove=True)

    def _cookie(self, cookie, remove=False):
        if not _site(cookie.domain(), "douyin.com"):
            return
        key = (cookie.domain(), cookie.path(), bytes(cookie.name()))
        if remove or not cookie.value():
            self.cookies.pop(key, None)
        else:
            self.cookies[key] = QNetworkCookie(cookie)
        self.button.setEnabled(any(k[2] in (b"sessionid", b"sessionid_ss") for k in self.cookies))
