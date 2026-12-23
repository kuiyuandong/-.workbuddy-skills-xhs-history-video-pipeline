# 视频装配技术参考（ffmpeg / PIL）

## 一、环境与常量

- ffmpeg：`E:\YouTube 视频链接\ffmpeg.exe`；ffprobe：`E:\YouTube 视频链接\ffprobe.exe`
- 输出：1080×1920 / 30fps / yuv420p / H.264 + AAC 128k / `+faststart`
- 字幕区：底部 300px 深蓝 `(22,42,70)`，顶部分隔线珊瑚橙 `(255,122,51)`；角标「金玉满屋97」放字幕区左上角
- `LEAD = 1.0`（片头后静音缓冲），`TAIL = 1.5`

## 二、卡片预处理（PIL）

卡片完整等比缩放进上方 1620px 区域，四周用模糊放大图填充：

```python
bg = im.resize((1080, ZONE_H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(28))
bg = Image.alpha_composite(bg.convert("RGBA"),
                           Image.new("RGBA", (1080, ZONE_H), (14, 28, 50, 110))).convert("RGB")
```

**PIL 半透明坑**：RGBA 上直接画半透明是替换 alpha 而非混合，转 RGB 后变实心白吃掉白字。必须独立 overlay + `alpha_composite`，或直接用不透明浅色块。

## 三、卡面改字参数

1. 在 `_cards\` 副本上操作，原件不动。
2. 取旧字所在区域的**纯色**（如羊皮纸色）做覆盖块，不取四边采样均值（易被下方山水拉低形成色差）。
3. 覆盖区向四周外扩，中心全不透明，仅边缘 4–8px 小羽化；羽化带透旧字会产生残影。
4. 改字后肉眼复核每张卡，确认无残影、无溢出、字号/行距一致。

## 四、TTS 与时间轴

1. 逐段生成 `audio/seg_XX.mp3`，用 ffprobe 读实际时长 `durations[i]` 重排时间轴。
2. 修复 SRT 后必须删旧 `clips/` 分段与旧成片再全量重跑，否则 TTS 命中旧音频缓存。
3. 字幕按标点优先断行（≤16 字）：`re.findall(r"[^，。；：？！]+[，。；：？！]?", t)`，超长再硬切。
4. ASS 样式：`Style: sub,Microsoft YaHei,50,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,4,0,2,60,60,96,1`

## 五、分段编码（关键坑）

```python
# 每段是独立 clip，ASS 用本 clip 本地时间，不能用全局 offset
local_start = LEAD if i == 0 else 0.0
ass_rel = ass_for(i, local_start)
subprocess.run([FF, "-y", "-loglevel", "error", "-loop", "1", "-i", card_png,
                "-t", f"{dur:.3f}", "-vf", f"subtitles='{ass_rel}'", "-r", "30",
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-pix_fmt", "yuv420p", out], check=True, cwd=CLP)
```

首段 `dur = LEAD + durations[0]`，末段 `dur = durations[-1] + TAIL`，其余 `dur = durations[i]`。用全局 offset 会导致首段之后字幕全空白。

## 六、动态片头转码

```bash
ffmpeg -y -i SRC.mp4 -vf "split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p" -an -r 30 -c:v libx264 -preset fast -crf 20 -pix_fmt yuv420p clips/intro.mp4
```

保存为 `clips/intro.mp4` 母版，脚本 `clip_list.insert(0, intro)`。原视频时长即片头时长，用 ffprobe 读取为 `INTRO_DUR`。

## 七、片头音轨重建（原音效 + 合规配音）

前提：先 AudioTranscribe 转写原视频，确认原人声与已整改口径是否冲突。

1. 中置消人声不可用：实测人声与马蹄/配乐均居中，消后整体 -55.2dB，音效一并消失。
2. 取人声结束后的纯音效段（如 `-ss 2.7 -t 1.36`），转写确认为空后循环铺满 `INTRO_DUR`：

```bash
ffmpeg -y -stream_loop 3 -i audio/intro_sfx_raw.wav -i audio/intro_voice_fit.wav \
 -filter_complex "[0:a]atrim=0:4.067,asetpts=PTS-STARTPTS,volume=1.8,afade=t=in:st=0:d=0.04,afade=t=out:st=3.86:d=0.20[bg];[1:a]adelay=20|20[vo];[bg][vo]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[out]" \
 -map "[out]" -t 4.067 -ar 44100 -ac 2 audio/intro_mixed.wav
```

3. 合规句用正片同音色 Edge TTS 生成，`atempo` 加速到略短于 `INTRO_DUR`（如 4.656s → 1.15 倍 → 4.03s）。
4. 直接复用 `scripts/build_intro_audio.py` 可参数化完成上述流程。

## 八、串接与最终合成

```bash
# 视频：concat demuxer，零重编码
ffmpeg -y -f concat -safe 0 -i clips/list.txt -c copy clips/concat.mp4

# 音频：intro_mixed.wav + sil1s.mp3 + seg_00..47.mp3（自动解码重编码为 mp3）
ffmpeg -y -f concat -safe 0 -i audio/list.txt -ar 44100 -b:a 128k audio/full.mp3

# 最终：只编码音频
ffmpeg -y -i clips/concat.mp4 -i audio/full.mp3 -c:v copy -c:a aac -b:a 128k \
  -af apad -shortest -movflags +faststart final.mp4
```

视频总长 = `INTRO_DUR + LEAD + sum(durations) + TAIL`，音频总长 = `INTRO_DUR + LEAD + sum(durations)`（由 `-shortest` 截断到视频长度，末段 TAIL 静音）。

## 九、验收命令

见 `scripts/verify_video.py`，并补人工抽帧与 AudioTranscribe 前 8 秒转写。
