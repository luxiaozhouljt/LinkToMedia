# LinkToMedia 上游项目与第三方声明

感谢下列项目及贡献者。LinkToMedia 自有代码采用 [GPL-3.0-only](LICENSE)。各组件保留原作者的版权与许可。版本信息对应 Windows x64 便携版 v1.0.0。

## 直接使用的组件

| 项目与源码 | 用途 | 许可或说明 |
| --- | --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) 2026.12.12 | 使用 BilibiliBaseIE 解析播放器返回的音视频流 | Python 包附带 Unlicense |
| [PySide6 与 Shiboken6](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.10.3-src/) 6.10.3 · [Qt 源码](https://download.qt.io/archive/qt/6.10/6.10.3/single/) | 窗口、交互、网络与登录页面 | [Qt for Python 许可](https://doc.qt.io/qtforpython-6/licenses.html)，随包附 LGPLv3 与 GPLv3 |
| [FFmpeg](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz) 9.0.2 | 合并音视频、封装 MP4、提取和转码音频 | [GPLv3 构建](https://ffmpeg.org/legal.html) |
| [Requests](https://github.com/psf/requests) 2.34.2 | HTTP 请求和媒体传输 | Apache-2.0 |
| [Segno](https://github.com/heuer/segno) 1.6.6 | 生成 B 站扫码登录二维码 | BSD-3-Clause |
| [CPython](https://github.com/python/cpython) 3.12.14 | Python 运行时 | PSF License 及附带声明 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) 6.22.3 | 构建 Windows 便携版 | [GPL 与引导程序分发例外](https://pyinstaller.org/en/stable/license.html) |

程序通过独立进程调用原版 FFmpeg。可执行文件来自 [imageio-ffmpeg 0.8.2 的 Windows x64 包](https://pypi.org/project/imageio-ffmpeg/0.8.2/#files)，构建方为 [Gyan Doshi](https://www.gyan.dev/ffmpeg/builds/)。运行 `components\ffmpeg.exe -version` 可查看编译参数。许可证位于 `components/ffmpeg-license/LICENSE`。

Qt 以独立动态库提供，允许按适用许可替换兼容版本并调试修改。Qt WebEngine 还包含 Chromium 等第三方软件，见 [Qt WebEngine 许可说明](https://doc.qt.io/qt-6/qtwebengine-licensing.html)。Python 包提供的许可文件及运行时声明位于便携版的 `components/licenses/`。

## 实现参考

抖音分享播放地址的识别与检查参考了 [MoyerZhang-Claude/link-downloader](https://github.com/MoyerZhang-Claude/link-downloader) 的实现（GPL-3.0）。本项目在 `resolver.py` 中检查重定向目标和响应类型，并在下载时再次检查视频源。

感谢 [Bili23-Downloader](https://github.com/ScottSloan/Bili23-Downloader) 和 [douyin-downloader](https://github.com/jiji262/douyin-downloader) 为同类方案调研提供参考。

[LinkToMedia 对应版本源码与构建说明](https://github.com/luxiaozhouljt/LinkToMedia/tree/v1.0.0)
