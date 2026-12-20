# Premiere Video Edit Skill

一套面向 AI 编码代理的本地 Adobe Premiere Pro 剪辑工作流。

它的核心原则是：**先盘点素材并确认分镜，再生成最终工程和成片。** 适用于素材整理剪辑、短片、宣传片、短片合集、带旁白/音乐/音效的剪辑任务。

> Agent 执行规则以 [`SKILL.md`](./SKILL.md) 为准；本 README 面向人类阅读。

## 能做什么

- 扫描本地视频/音频素材，生成素材清单和技术信息；
- 抽取关键帧并制作联系表，辅助理解镜头内容；
- 提供分镜提案模板与确认流程；
- 将确认后的 `cutlist.json` 转换为 FCP7 XML 时间线；
- 在 Premiere Pro 中导入 XML，保存为原生可编辑 `.prproj` 并导出 MP4；
- 校验导出文件的时长、尺寸、帧率、帧数与音视频流；
- 检查素材在线状态、轨道结构和声道映射；
- 提供可选的 `exec_py` 桌面模式使用规则和安全回退方式。

## 环境要求

- Windows
- Adobe Premiere Pro（推荐 2024 或更高版本）
- Python 3
- FFmpeg / FFprobe（素材检查、抽帧和导出校验）
- 支持 `SKILL.md` 的 Agent 环境（例如 Pi）

脚本默认通过命令行运行；桌面/UI 操作仅作为可选能力，不是运行本 Skill 的必要条件。

## 仓库结构

```text
.
├── README.md
├── SKILL.md
├── references/
│   ├── storyboard-template.md   # 分镜提案模板
│   └── cutlist-format.md        # 剪辑清单格式说明
└── scripts/
    ├── inspect_media.py         # 盘点视频/音频素材
    ├── make_contact_sheets.py   # 抽帧并生成联系表
    ├── build_premiere_xml.py    # 从 cutlist.json 生成 FCP7 XML
    └── validate_export.py       # 校验导出的 MP4
```

## 安装

使用 Git Bash / macOS / Linux 风格路径：

```bash
git clone https://github.com/CCaaaCCC/premiere-video-edit.git \
  "$HOME/.agents/skills/premiere-video-edit"
```

Windows PowerShell：

```powershell
git clone https://github.com/CCaaaCCC/premiere-video-edit.git `
  "$HOME\.agents\skills\premiere-video-edit"
```

安装后，让 Agent 读取 `SKILL.md` 即可使用。

## 使用示例

可以直接向 Agent 提出任务，例如：

```text
使用 premiere-video-edit 检查这个素材目录，先给我一份分镜提案；
我确认后，再生成可编辑的 Premiere 工程和 MP4。
```

Agent 会先盘点素材并询问确认，只有你明确确认分镜后才会生成最终工程和成片。

## 常用脚本

```bash
# 1. 盘点素材
python scripts/inspect_media.py "<素材目录>" --output "<临时目录>/inventory.json"

# 2. 生成关键帧联系表
python scripts/make_contact_sheets.py "<素材目录>" --output "<临时目录>/contact_sheets"

# 3. 根据已确认的 cutlist.json 生成导入用时间线
python scripts/build_premiere_xml.py "<cutlist.json>" --output "<输出文件.xml>"

# 4. 校验导出文件（参数由已批准方案决定）
python scripts/validate_export.py "<成片.mp4>" \
  --duration 30 --width 1920 --height 1080 --fps 25 --require-audio
```

`build_premiere_xml.py` 要求 `cutlist.json` 中 `approved` 为 `true`；它只负责生成导入时间线，不处理复杂音量关键帧，也不负责最终渲染。

## 安全原则

- 不移动、不改名、不覆盖原始素材；
- 未经用户明确确认分镜，不生成最终 `.prproj` 或 `.mp4`；
- 最终成片由 Premiere Pro 还是 FFmpeg 导出必须如实说明；
- 界面自动化仅用于没有脚本接口的步骤，并优先在隔离副本上测试；
- 修改声道映射、路径和导出位置后，必须重新导出并实际检测结果；
- 遇到权限拒绝、连接失败或工具拦截时如实报告，不绕过安全限制。

## 已知限制

- 不是一键式自动剪辑引擎，需要用户确认剪辑节奏和分镜；
- 高级效果、复杂调色和原生速度关键帧等可能需要 Premiere 手工处理或额外脚本；
- FCP7 XML 导入的双声道 WAV 可能被视为单声道；修改已放置片段的声道映射不会自动回溯生效，详见 `SKILL.md`；
- 当前脚本不会自动完成所有 Premiere 界面步骤。

## 更新记录

- `f43b7ac`：补充桌面/UI 操作安全规则、ExtendScript 音频声道映射注意事项和 Windows 导出路径注意事项；
- `277da9e`：初始 Premiere 视频剪辑 Skill。

## 版权与素材

本仓库不包含任何课程素材或视频成片。仓库目前未附带 `LICENSE`；如需公开复用，请先补充许可证。
