# -*- coding: utf-8 -*-
"""쇼츠 화면(f00.png…, 1080x1920) + 내레이션.json + 배경음악 → AI 목소리 쇼츠 mp4

사용법: python make_shorts_voice.py 화면폴더 내레이션.json bgm.m4a 출력.mp4 [목소리]
  목소리 예: ko-KR-SunHiNeural(여), ko-KR-InJoonNeural(남)
필요: pip install edge-tts imageio-ffmpeg   (인터넷 연결 필요: 마이크로소프트 음성)
- 장마다 목소리 길이에 맞춰 화면이 넘어감 (목소리 + 0.6초)
- 배경음악은 목소리 아래에 작게, 목소리가 나오면 더 줄어듦(사이드체인)
"""
import asyncio, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path


def ff():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg") or "ffmpeg"


def duration(path):
    r = subprocess.run([ff(), "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


async def tts(text, voice, rate, out):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def main(frames_dir, narr_json, bgm, out, voice=None):
    narr = json.loads(Path(narr_json).read_text(encoding="utf-8"))
    voice = voice or narr.get("voice", "ko-KR-SunHiNeural")
    rate = narr.get("rate", "+0%")
    frames = sorted(Path(frames_dir).glob("f*.png"))
    lines = narr["lines"]
    assert len(frames) == len(lines), f"화면 {len(frames)}장, 대본 {len(lines)}줄이 다릅니다"
    tmp = Path(tempfile.mkdtemp())
    segs, durs = [], []
    for i, line in enumerate(lines):
        mp3 = tmp / f"v{i:02d}.mp3"
        asyncio.run(tts(line, voice, rate, mp3))
        d = duration(mp3) + (narr.get("gap", 0.6) if i < len(lines) - 1 else 1.5)
        wav = tmp / f"s{i:02d}.wav"
        subprocess.run([ff(), "-y", "-loglevel", "error", "-i", str(mp3), "-af", f"adelay=200|200,apad",
                        "-t", f"{d:.3f}", "-ar", "44100", "-ac", "2", str(wav)], check=True)
        segs.append(wav)
        durs.append(d)
    total = sum(durs)
    lst = tmp / "a.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    voice_wav = tmp / "voice.wav"
    subprocess.run([ff(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), str(voice_wav)], check=True)
    args = [ff(), "-y", "-loglevel", "error"]
    filt = []
    for i, (p, d) in enumerate(zip(frames, durs)):
        args += ["-loop", "1", "-t", f"{d:.3f}", "-i", str(p)]
        filt.append(f"[{i}:v]format=yuv420p,fade=t=in:st=0:d=0.2,fade=t=out:st={d-0.2:.3f}:d=0.2[v{i}]")
    n = len(frames)
    filt.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vout]")
    args += ["-i", str(voice_wav), "-stream_loop", "-1", "-i", str(bgm)]
    filt.append(f"[{n+1}:a]volume=0.35,atrim=0:{total:.3f},afade=t=out:st={total-2:.3f}:d=2[bg]")
    filt.append(f"[{n}:a]asplit=2[vo][sc]")
    filt.append("[bg][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[bgd]")
    filt.append("[vo][bgd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]")
    args += ["-filter_complex", ";".join(filt), "-map", "[vout]", "-map", "[aout]",
             "-c:v", "libx264", "-r", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
             "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]
    subprocess.run(args, check=True)
    print(f"OK {voice} {n}장 {total:.1f}초 → {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
