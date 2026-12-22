# -*- coding: utf-8 -*-
"""쇼츠 장 넘김을 '시청자가 읽는 속도'에 맞춤. 목소리는 각 장 시작 0.3초 뒤, 배경음악 없음.
사용법: python make_shorts_paced.py 화면폴더(f00.png…) 내레이션.json 출력.mp4 [목소리]
내레이션.json: lines(장당 한 줄), durations(장별 초), voice, rate, pitch
목소리 없이 화면만: 목소리 자리에 none → 무음 영상 + 장별 시작 시각 출력(캡컷에서 목소리 넣을 때 사용)
"""
import asyncio, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

def ff():
    try:
        import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg") or "ffmpeg"

def duration(p):
    r = subprocess.run([ff(), "-i", str(p)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1))*3600 + int(m.group(2))*60 + float(m.group(3))

async def tts(text, voice, rate, pitch, out):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))

def main(frames_dir, narr_json, out, voice=None):
    n = json.loads(Path(narr_json).read_text(encoding="utf-8"))
    frames = sorted(Path(frames_dir).glob("f*.png"))
    lines, durs = n["lines"], list(n["durations"])
    assert len(frames) == len(lines) == len(durs)
    voice = voice or n.get("voice", "ko-KR-SunHiNeural")
    tmp = Path(tempfile.mkdtemp()); lead = 0.3
    segs = []
    for i, line in enumerate(lines):
        if voice != "none":
            mp3 = tmp / f"v{i}.mp3"
            asyncio.run(tts(line, voice, n.get("rate", "+0%"), n.get("pitch", "+0Hz"), mp3))
            durs[i] = max(durs[i], lead + duration(mp3) + 0.5)
            wav = tmp / f"s{i}.wav"
            subprocess.run([ff(), "-y", "-loglevel", "error", "-i", str(mp3), "-af", f"adelay={int(lead*1000)}|{int(lead*1000)},apad",
                            "-t", f"{durs[i]:.3f}", "-ar", "44100", "-ac", "2", str(wav)], check=True)
            segs.append(wav)
    vl = tmp / "v.txt"
    vl.write_text("".join(f"file '{f.as_posix()}'\nduration {d:.3f}\n" for f, d in zip(frames, durs)) + f"file '{frames[-1].as_posix()}'\n", encoding="utf-8")
    total = sum(durs)
    cmd = [ff(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(vl)]
    if segs:
        al = tmp / "a.txt"; al.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
        cmd += ["-f", "concat", "-safe", "0", "-i", str(al), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "160k"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a", "-c:a", "aac"]
    cmd += ["-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]
    subprocess.run(cmd, check=True)
    t = 0.0
    for i, d in enumerate(durs):
        print(f"{i+1}장 시작 {t:5.1f}초 ({d:.1f}초)  {lines[i]}"); t += d
    print(f"OK {voice} {total:.1f}초 → {out}")

if __name__ == "__main__":
    main(*sys.argv[1:])
