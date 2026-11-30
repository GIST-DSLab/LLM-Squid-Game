// The trailer's voice: narration.trailer.json names one recorded take of all the host's lines ("take") and, for each
// beat, where it is in that take ("cut": [start, end] in seconds). This cuts the take into one file per beat,
// public/narration-trailer/<scene>_<k>.mp3, with a short fade at both ends, a little low end and room, at -16 LUFS:
// the names and the treatment that scripts/trailer.mjs and the compositions expect.
//   node scripts/voice.mjs      (part of npm run tts:trailer)
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const script = JSON.parse(readFileSync(join(ROOT, "narration.trailer.json"), "utf8"));
const take = join(ROOT, "public", script.take);
for (const scene of script.scenes) {
  scene.beats.forEach((beat, k) => {
    const [a, b] = beat.cut, len = b - a + 0.1, name = `${scene.id}_${k}.mp3`;
    execFileSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-ss", String(Math.max(0, a - 0.02)), "-t", String(len), "-i", take, "-af",
      `afade=t=in:d=0.02,afade=t=out:st=${(len - 0.08).toFixed(3)}:d=0.08,apad=pad_dur=0.15,bass=g=3:f=110,aecho=0.85:0.6:45|80:0.10|0.06,loudnorm=I=-16:TP=-1.5:LRA=11`,
      "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "64k", join(ROOT, "public", script.dir, name)], { stdio: "inherit" });
    console.log(`voice ${name}: ${beat.text}`);
  });
}
