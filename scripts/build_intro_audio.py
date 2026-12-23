# -*- coding: utf-8 -*-
"""重建 3 秒动态片头音轨：原片纯音效垫底 + 同音色合规配音。

用法示例：
  python build_intro_audio.py \
    --src "C:/Users/Administrator/Desktop/虎山长城/为什么明朝拼命修长城，清朝却“永不修长城”？ .mp4" \
    --voice-text "为什么明朝拼命修长城，清朝却不大修长城？" \
    --out "D:/WorkBuddy/Claw/小红书产出/明清长城视频/audio/intro_mixed.wav"

注意：执行前必须先用 AudioTranscribe 转写原视频人声，确认 sfx-start 之后确为纯音效（无人声）。
"""
import argparse
import os
import subprocess
import sys

DEFAULT_FF = r"E:\YouTube 视频链接\ffmpeg.exe"
DEFAULT_FP = r"E:\YouTube 视频链接\ffprobe.exe"
TTS_DIR = r"C:\Users\Administrator\WorkBuddy\2026-08-05-22-18-42"


def probe_duration(fp, path):
    return float(subprocess.check_output(
        [fp, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path]).decode().strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="带原音的源视频路径")
    ap.add_argument("--voice-text", required=True, help="合规钩子配音文案")
    ap.add_argument("--out", required=True, help="输出片头音轨 wav 路径")
    ap.add_argument("--intro-video", help="已转码的 clips/intro.mp4，用于探测片头时长")
    ap.add_argument("--intro-dur", type=float, help="片头时长（秒）；默认探测 intro-video 或 src")
    ap.add_argument("--sfx-start", type=float, default=2.7, help="纯音效段起点（秒）")
    ap.add_argument("--sfx-dur", type=float, default=1.36, help="纯音效段长度（秒）")
    ap.add_argument("--volume", type=float, default=1.8, help="底噪音量倍数")
    ap.add_argument("--voice-file", help="已生成的配音 mp3 路径，传入则跳过 TTS")
    ap.add_argument("--ffmpeg", default=DEFAULT_FF)
    ap.add_argument("--ffprobe", default=DEFAULT_FP)
    ap.add_argument("--tts-dir", default=TTS_DIR)
    args = ap.parse_args()

    ff, fp = args.ffmpeg, args.ffprobe
    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(args.out))[0]

    dur = args.intro_dur or probe_duration(fp, args.intro_video or args.src)
    sfx_raw = os.path.join(out_dir, base + "_sfx_raw.wav")
    voice = args.voice_file or os.path.join(out_dir, base + "_voice.mp3")
    voice_fit = os.path.join(out_dir, base + "_voice_fit.wav")

    # 1. 提取人声结束后的纯音效段
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", str(args.sfx_start),
                    "-t", str(args.sfx_dur), "-i", args.src, "-vn",
                    "-ar", "44100", "-ac", "2", sfx_raw], check=True)
    print(f"[SFX] {sfx_raw}  ({args.sfx_start}s + {args.sfx_dur}s)")

    # 2. 生成合规配音并加速到略短于片头
    if not os.path.exists(voice):
        sys.path.insert(0, args.tts_dir)
        import edge_tts_xhs as T  # noqa: E402
        ok, data = T.tts(args.voice_text, T.VOICE_TYPE, 1)
        if not ok:
            raise RuntimeError(f"TTS 失败: {data}")
        with open(voice, "wb") as f:
            f.write(data)
    vdur = probe_duration(fp, voice)
    tempo = min(max(vdur / max(dur - 0.04, 0.1), 0.5), 2.0)
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", voice,
                    "-af", f"atempo={tempo:.4f}", "-ar", "44100", "-ac", "2",
                    voice_fit], check=True)
    print(f"[VOICE] {voice}  {vdur:.3f}s -> atempo {tempo:.3f} -> ~{vdur/tempo:.3f}s")

    # 3. 循环铺满片头 + 合规配音混合 + 限幅
    fade_out_start = max(dur - 0.20, 0.0)
    fc = (
        f"[0:a]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,volume={args.volume},"
        f"afade=t=in:st=0:d=0.04,afade=t=out:st={fade_out_start:.3f}:d=0.20[bg];"
        "[1:a]adelay=20|20[vo];"
        "[bg][vo]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "alimiter=limit=0.95[out]"
    )
    subprocess.run([ff, "-y", "-loglevel", "error",
                    "-stream_loop", "3", "-i", sfx_raw, "-i", voice_fit,
                    "-filter_complex", fc, "-map", "[out]",
                    "-t", f"{dur:.3f}", "-ar", "44100", "-ac", "2", args.out], check=True)
    print(f"[OUT] {args.out}  {probe_duration(fp, args.out):.3f}s")
    print("[NEXT] 用 AudioTranscribe 转写输出 wav，确认仅含合规句、无已整改措辞。")


if __name__ == "__main__":
    main()
