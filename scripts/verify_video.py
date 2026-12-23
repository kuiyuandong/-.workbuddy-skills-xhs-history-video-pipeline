# -*- coding: utf-8 -*-
"""竖屏成片基础验收：流信息、总时长、分段音量。

用法：
  python verify_video.py "D:/WorkBuddy/Claw/小红书产出/明清长城视频/明清长城_明修清不修_竖屏视频.mp4"

另需人工执行：
  1) 抽取前 8 秒音频用 AudioTranscribe 转写，确认片头合规句与正片配音起点；
  2) 抽帧复核片头、首卡、字幕与卡面改字。
"""
import argparse
import re
import subprocess
import sys

DEFAULT_FF = r"E:\YouTube 视频链接\ffmpeg.exe"
DEFAULT_FP = r"E:\YouTube 视频链接\ffprobe.exe"


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--ffmpeg", default=DEFAULT_FF)
    ap.add_argument("--ffprobe", default=DEFAULT_FP)
    ap.add_argument("--intro-dur", type=float, default=4.0)
    ap.add_argument("--buffer", type=float, default=0.9, help="片头后静音缓冲时长")
    args = ap.parse_args()

    ff, fp = args.ffmpeg, args.ffprobe
    r = run([fp, "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate",
             "-show_entries", "format=duration,size",
             "-of", "default=noprint_wrappers=1", args.video])
    print("=== 流信息 ===")
    print(r.stdout.strip())
    if r.returncode:
        sys.exit(r.returncode)

    windows = [
        ("片头", 0.0, args.intro_dur),
        ("缓冲", args.intro_dur + 0.1, args.buffer),
        ("正片起点", args.intro_dur + 0.1 + args.buffer, 1.9),
    ]
    print("\n=== 分段音量 ===")
    for name, start, length in windows:
        p = run([ff, "-v", "info", "-ss", str(start), "-t", str(length),
                 "-i", args.video, "-af", "volumedetect", "-f", "null", "-"])
        vals = dict(re.findall(r"(mean_volume|max_volume):\s*([-\d.]+ dB)", p.stderr))
        print(f"{name:6s} [{start:.2f}s ~ {start+length:.2f}s]  "
              f"mean={vals.get('mean_volume', 'N/A'):>10s}  max={vals.get('max_volume', 'N/A'):>10s}")

    print("\n=== 待人工复核 ===")
    print(f"1. 抽取 0~{args.intro_dur + 4:.1f}s 音频转写：片头合规钩子句 + 正片配音起点")
    print(f"2. 抽帧 1.0s / {args.intro_dur + 0.8:.2f}s / {args.intro_dur + 5:.2f}s 检查画面与字幕")
    print("3. 对外四处（正文/置顶/SRT/卡面）敏感词零命中")


if __name__ == "__main__":
    main()
