# /// script
# requires-python = ">=3.10"
# dependencies = ["praat-parselmouth", "numpy"]
# ///
"""The trailer's opening sound: the line of the children's game, "무궁화 꽃이 피었습니다", sung on the tune the game is
chanted to, by a synthetic voice. Each syllable is read on its own (edge-tts), set to its note and its length with
Praat's overlap-add (the pitch is flat on the note: a doll's sing-song), and the ten are laid on the rhythm; then ffmpeg
puts a copy an octave down under it, a long echo, and takes the top end off -> public/sfx/chant.mp3, and the frames of
the three phrases -> src/generated/chant.json (a shape of the mask lights on each: src/trailer/timing.ts).
The words and the tune are the traditional game's (the tune as mi-la-la / la-sol / la-la-mi-mi-sol, here in D minor);
no recording from anywhere is used.

    uv run scripts/chant.py        (part of npm run tts:trailer)
"""
import json
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call

ROOT = Path(__file__).resolve().parents[1]
SR, FPS = 24000, 24
EIGHTH = 0.33                                   # seconds: slow, as a dare
D4, F4, G4 = 293.66, 349.23, 392.0              # mi, sol, la
# syllable as said, its note, its length in eighths, the rest after it; a phrase starts where the first field is True
TUNE = [(True, "무", D4, 1, 0), (False, "궁", G4, 1, 0), (False, "화", G4, 2, 0),
        (True, "꼬", G4, 1, 0), (False, "치", F4, 2, 1),
        (True, "피", G4, 1, 0), (False, "어", G4, 1, 0), (False, "씀", D4, 1, 0), (False, "니", D4, 1, 0), (False, "다", F4, 3, 0)]


def say(text: str, out: Path) -> None:
    for tries in range(1, 6):  # the free endpoint now and then sends no audio: wait and ask again
        r = subprocess.run(["uvx", "edge-tts", "--voice", "ko-KR-SunHiNeural", "--rate=-10%", "--pitch=+20Hz", "--text", text,
                            "--write-media", str(out.with_suffix(".mp3"))], capture_output=True)
        if r.returncode == 0 and out.with_suffix(".mp3").stat().st_size > 500:
            break
        time.sleep(3 * tries)
    else:
        raise RuntimeError(f"no audio for {text}")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(out.with_suffix(".mp3")), "-af",
                    "silenceremove=start_periods=1:start_threshold=-38dB,areverse,silenceremove=start_periods=1:start_threshold=-38dB,areverse",
                    "-ar", str(SR), "-ac", "1", str(out)], check=True)


def note(wav: Path, hz: float, seconds: float) -> np.ndarray:
    """The syllable on one flat pitch, stretched or squeezed to *seconds*."""
    snd = parselmouth.Sound(str(wav))
    m = call(snd, "To Manipulation", 0.01, 75, 600)
    tier = call(m, "Extract pitch tier")
    call(tier, "Remove points between", 0, snd.duration)
    call(tier, "Add point", snd.duration / 2, hz)
    call([tier, m], "Replace pitch tier")
    dur = call(m, "Extract duration tier")
    call(dur, "Add point", 0, seconds / snd.duration)
    call([dur, m], "Replace duration tier")
    x = call(m, "Get resynthesis (overlap-add)").values[0]
    n = int(seconds * SR)
    x = np.pad(x, (0, max(0, n - len(x))))[:n]
    edge = int(0.012 * SR)
    x[:edge] *= np.linspace(0, 1, edge)
    x[-3 * edge:] *= np.linspace(1, 0, 3 * edge)
    return x / (np.abs(x).max() or 1) * 0.8


def main() -> None:
    parts, beats, t = [], [], 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for k, (first, text, hz, eighths, rest) in enumerate(TUNE):
            wav = Path(tmp) / f"s{k}.wav"
            say(text, wav)
            if first:
                beats.append(round(t * FPS))
            parts += [note(wav, hz, eighths * EIGHTH * 0.94), np.zeros(int((eighths * 0.06 + rest) * EIGHTH * SR))]
            t += (eighths + rest) * EIGHTH
        dry = Path(tmp) / "dry.wav"
        x = (np.concatenate(parts) * 32767).astype(np.int16)
        import wave
        with wave.open(str(dry), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR), w.writeframes(x.tobytes())
        graph = ";".join([
            "[0:a]asplit=2[a][b]",
            "[a]highpass=f=180,lowpass=f=3800[hi]",
            "[b]asetrate=12000,aresample=24000,atempo=2.0,lowpass=f=900,volume=0.4[lo]",   # the same line an octave down
            "[hi][lo]amix=inputs=2:normalize=0,aecho=0.8:0.8:170|350|580:0.4|0.28|0.18,apad=pad_dur=1.4,loudnorm=I=-19:TP=-2:LRA=11[out]"])
        out = ROOT / "public" / "sfx" / "chant.mp3"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(dry), "-filter_complex", graph, "-map", "[out]",
                        "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "96k", str(out)], check=True)
    (ROOT / "src" / "generated" / "chant.json").write_text(json.dumps({"beats": beats, "frames": round(t * FPS)}) + "\n")
    print(f"sfx chant.mp3: {t:.2f} s sung, phrases at frames {beats}")


if __name__ == "__main__":
    main()
