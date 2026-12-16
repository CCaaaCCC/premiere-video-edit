# 批准分镜的剪辑清单格式

`cutlist.json` 是用户确认后的唯一时间线来源。时间范围以整数帧表示，所有素材路径以绝对路径或相对 JSON 文件所在目录的路径表示。**只有明确得到用户确认后，才能将 `approved` 写成 `true`。**

```json
{
  "approved": true,
  "approval_note": "用户明确确认了分镜与导出规格",
  "project_name": "短片练习",
  "sequence": {
    "width": 1920,
    "height": 960,
    "fps": "25/1",
    "duration_frames": 35
  },
  "assets": {
    "establishing": {"path": "../视频素材/15.mp4", "kind": "video"},
    "narration": {"path": "../配音/旁白.mp3", "kind": "audio"},
    "music": {"path": "../音乐/背景音乐.mp3", "kind": "audio"}
  },
  "video": [
    {
      "asset": "establishing",
      "source_in_frames": 0,
      "duration_frames": 35,
      "note": "建立环境"
    }
  ],
  "audio_tracks": [
    {
      "name": "旁白",
      "clips": [
        {
          "asset": "narration",
          "timeline_in_frames": 0,
          "source_in_frames": 0,
          "duration_frames": 35
        }
      ]
    },
    {
      "name": "音乐",
      "clips": [
        {
          "asset": "music",
          "timeline_in_frames": 0,
          "source_in_frames": 0,
          "duration_frames": 35
        }
      ]
    }
  ]
}
```

## 校验规则

- `sequence.fps` 使用整数或有理数字符串，如 `25`、`"25/1"`、`"30000/1001"`。
- 视频片段按 `video` 列表顺序连续排列，`duration_frames` 之和必须与 `duration_frames` 相同。
- 音频片段可用 `timeline_in_frames` 延迟开始，但不得超过序列时长；同一轨不允许片段重叠，需叠加时放到不同音轨，并在提案中说明混音/ducking 方案。
- `source_in_frames + duration_frames` 不能超出源素材时长（允许最多 1 帧探测误差）。静帧可标为 `kind: "still"`。
- `kind` 是 `video`、`audio` 或 `still`。音频文件不能作为画面源，视频文件不能当作旁白轨。
- `build_premiere_xml.py` 只生成可导入的 XML，不会生成 MP4，也不会伪造 `.prproj`。导入 Premiere 后需另存为原生项目。
