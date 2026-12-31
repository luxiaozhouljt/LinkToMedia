# LinkToMedia

Windows 桌面工具。粘贴抖音或哔哩哔哩的分享文案，就能选择画质保存 MP4 视频，也可以单独保存原始音轨或转成 MP3。

**[下载 Windows x64 便携版](https://github.com/luxiaozhouljt/LinkToMedia/releases/latest)** · [上游项目与第三方许可](THIRD_PARTY_NOTICES.md)

## 快速开始

1. 在发布页的 **Assets** 中下载文件名以 `Windows-x64-Portable.zip` 结尾的压缩包。
2. 完整解压到可写目录，双击 `LinkToMedia.exe`。请保留旁边的 `components` 文件夹。
3. 在「视频解析」粘贴分享文案、短链接、BV 号或 AV 号。一次可粘贴多条。
4. 选择视频画质或音频格式，点击下载。在「下载任务」查看进度，完成后在「下载历史」打开文件。

默认保存到程序旁的 `下载` 文件夹，可在「软件设置」更改。B 站多分 P 视频和支持的合集可以勾选分集。

## 使用范围

- 抖音视频下载只接受程序识别为无水印的播放源。找不到时会跳过。程序无法擦除已嵌入画面的标记，也不支持图文作品。
- 画质受原视频、登录状态和账号权限限制。需要登录时请使用「平台登录」。平台接口变化、网络或访问限制都可能导致解析失败。
- 程序会访问相应平台和媒体服务器。设置、下载历史和会话数据保存在本机。请勿分享使用过的整个程序目录，尤其是 `data` 和 `cache`。
- 仅保存自己创作或已获授权的内容，遵守平台规则并尊重创作者权利。请勿将软件许可视作对媒体内容的授权。

## 从源码运行

使用 Windows x64 和 Python 3.12。在项目目录打开 PowerShell，执行以下命令。

```powershell
. .\env.ps1
python -m venv .dev\venv
& $python -m pip install -r requirements.txt
```

把 [FFmpeg](https://www.gyan.dev/ffmpeg/builds/) 的 `ffmpeg.exe` 和对应许可证分别放到 `.dev\tools\ffmpeg.exe` 和 `.dev\tools\LICENSE`，然后执行 `& $python main.py`。运行完整媒体测试还需将 `ffprobe.exe` 放到同一工具目录。

```powershell
& $python -m unittest discover -s tests -v
.\build.ps1
```

构建会在项目目录生成 `LinkToMedia.exe` 和 `components`。发布时一并附上本说明、许可证和第三方声明。请勿打包个人数据目录。

## 许可与致谢

LinkToMedia 自有代码以 [GNU GPL 第 3 版](LICENSE)（GPL-3.0-only）发布。

感谢 [yt-dlp](https://github.com/yt-dlp/yt-dlp)、[FFmpeg](https://ffmpeg.org/)、[Qt for Python](https://doc.qt.io/qtforpython-6/)、[Requests](https://github.com/psf/requests) 和 [Segno](https://github.com/heuer/segno) 提供核心组件。抖音播放地址的处理思路参考了 [link-downloader](https://github.com/MoyerZhang-Claude/link-downloader)。各组件的源码、用途及许可见[第三方声明](THIRD_PARTY_NOTICES.md)。
