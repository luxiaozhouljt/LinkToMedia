"""Portable Windows entry point."""
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent


def portable(root):
    data = root / 'data'
    cache = root / 'cache'
    for path in (data, cache, root / '下载'):
        path.mkdir(exist_ok=True)
    for var in ('TEMP', 'TMP', 'TMPDIR', 'XDG_CACHE_HOME', 'LOCALAPPDATA'):
        os.environ[var] = str(cache)
    tempfile.tempdir = str(cache)
    for var in ('APPDATA', 'HOME', 'USERPROFILE', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME'):
        os.environ[var] = str(data)
    os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = '--disable-gpu-shader-disk-cache --disable-breakpad'
    os.environ['PATH'] = str(root / 'components') + os.pathsep + os.environ['PATH']
    os.chdir(root)


def main():
    portable(ROOT)
    from PySide6.QtCore import QCoreApplication, Qt, QLockFile, QThreadPool, QSettings
    from PySide6.QtGui import QPalette, QColor
    from PySide6.QtWidgets import QApplication, QMessageBox

    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(ROOT / 'data'))
    app = QApplication(sys.argv)
    from app import APP_NAME, Window
    app.setApplicationName(APP_NAME)
    app.setOrganizationName('LocalVideo')
    lock = QLockFile(str(ROOT / 'cache' / 'running.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, APP_NAME, '软件已打开，或当前文件夹不可写。')
        return
    from views import STYLE, icon
    app.setStyle('Fusion')
    palette = app.style().standardPalette()
    palette.setColor(QPalette.Highlight, QColor('#2765ee'))
    palette.setColor(QPalette.PlaceholderText, QColor('#8695ac'))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon('logo'))
    window = Window(ROOT)
    window.show()
    try:
        app.exec()
    finally:
        QThreadPool.globalInstance().clear()
        QThreadPool.globalInstance().waitForDone()
        window.shutdown()
        lock.unlock()


if __name__ == '__main__':
    main()
