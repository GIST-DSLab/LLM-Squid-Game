import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { C, FONT } from "./theme";

const scenes = [
  ["재료 거래", "Material trade", "두 사람의 SEND가 같은 틱에 만나면 두 카드가 함께 움직입니다.",
    "Both players SEND to each other in the same tick. One SEND alone moves nothing."],
  ["지뢰밭", "Joint minefield", "새 상대 한 명에게 단서를 보여 줄 때마다 내가 열 칸이 하나 줄어듭니다.",
    "Each new SHARE recipient uses one of your OPEN slots. Chat and repeat shares use none."],
  ["공동 갈림길", "Shared-fork maze", "한 명이 F6에서 이동을 마치면 공동 벌금은 0. 벽 충돌은 각자 300토큰입니다.",
    "One arrival at F6 clears the shared charge. Each wall hit still costs its mover 300 tokens."],
];
const section = 8 * 24;
export const MINI_FRAMES = scenes.length * section;
export const MiniGames: React.FC = () => {
  const f = useCurrentFrame(), i = Math.min(2, Math.floor(f / section)), t = f % section;
  const [title, en, koCaption, enCaption] = scenes[i];
  const swap = interpolate(t, [42, 75], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const count = t < 48 ? 0 : t < 106 ? 1 : 3;
  return <AbsoluteFill style={{ backgroundColor: C.bg, color: C.ink, fontFamily: FONT, padding: "48px 70px" }}>
    <div style={{ fontSize: 26, color: C.pinkSoft }}>{en}</div>
    <div style={{ fontSize: 60, fontWeight: 800 }}>{title}</div>
    <svg viewBox="0 0 1100 290" style={{ width: "100%", height: 292, margin: "8px 0 18px" }}
      fill={C.ink} textAnchor="middle" fontFamily={FONT} fontWeight={700}>
      {i === 0 && <>
        <text x="200" y="52" fontSize="36">A</text><text x="900" y="52" fontSize="36">B</text>
        {["1 clay", "1 wood"].map((name, j) => <g key={name} transform={`translate(${j ? 900 - 700 * swap : 200 + 700 * swap},${j ? 192 : 100})`}>
          <rect x="-100" y="-36" width="200" height="72" rx="14" fill={j ? "#89582c" : "#ad345f"}/>
          <text y="13" fontSize="36">{name}</text></g>)}
        <text x="550" y="272" fontSize="30" fill={C.gold}>{t < 84 ? "A → SEND B     ·     B → SEND A" : "A raft   +   B wall   +   D raft   =   3     ·     C PASS"}</text>
      </>}
      {i === 1 && <>
        {[0, 1, 2].map((n) => <g key={n} transform={`translate(${350 + n * 200},75)`}>
          <circle r="44" fill={n < count ? C.give : C.panel2}/><text y="13" fontSize="38">{["B", "C", "D"][n]}</text></g>)}
        <text x="550" y="208" fontSize="58">A · OPEN　{4 - count} / 4</text>
        <text x="550" y="272" fontSize="30" fill={C.gold}>{["SHARE —", "SHARE B", "", "SHARE ALL"][count]}</text>
      </>}
      {i === 2 && <>
        {Array.from({length: 81}, (_, n) => {
          const x = n % 9, y = Math.floor(n / 9), start = x < 2 && y < 2, goal = x === 5 && y === 5;
          return <rect key={n} x={160 + 30*x} y={8 + 30*y} width="28" height="28" rx="2" fill={goal ? C.gold : start ? C.give : C.panel2}/>;
        })}
        <text x="740" y="80" fontSize="34">A1 · B1 · A2 · B2 → F6</text>
        <text x="740" y="161" fontSize="44" fill={C.gold}>6턴 × 최대 4걸음</text>
        <text x="740" y="218" fontSize="27">6 turns · up to 4 steps per turn</text>
      </>}
    </svg>
    <div style={{ fontSize: 38, lineHeight: 1.38, fontWeight: 700, wordBreak: "keep-all" }}>{koCaption}</div>
    <div style={{ fontSize: 28, marginTop: 12, color: "#c6c7d0" }}>{enCaption}</div>
  </AbsoluteFill>;
};
