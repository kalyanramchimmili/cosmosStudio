// Generic, recipe-driven short composition.
// All per-episode content lives in public/recipes/<episode-id>.json; this component
// is channel-agnostic. Adding a new episode never requires editing this file.
import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Captions } from "./Captions";
import { RiggedChar, RiggedBG, Pose } from "./RiggedSvg";
import type {
  AiVideoScene,
  Chip as ChipTint,
  Recipe,
  Scene,
  PoseKey,
  TitleProps,
  HookProps,
  ArmiesProps,
  DialogueProps,
  VersePlaqueProps,
  EmphasisProps,
  ReflectionProps,
  OutroProps,
  SpotlightProps,
  QuizProps,
} from "./recipe";

// Recipe-wide data scenes may need (e.g. the recitation's pada timing), plus the scene's
// absolute start so a scene can follow the voice-over.
const RecipeCtx = React.createContext<{ recipe: Recipe | null; sceneFrom: number; sceneTo: number }>(
  { recipe: null, sceneFrom: 0, sceneTo: 0 });

const FPS = 30;

// ---------- palette ----------
const BG = "#0e3b44";
const ACCENT = "#ffd54a";
const HOT = "#ff6a3d";
const COOL = "#6aa0ff";
const CREAM = "#f5ecd4";
const MAROON = "#7a1f2b";
const INDIGO = "#1e3a8a";

function tintColor(t: ChipTint["tint"]): { bg: string; fg: string } {
  switch (t) {
    case "gold":   return { bg: ACCENT, fg: MAROON };
    case "cream":  return { bg: CREAM,  fg: MAROON };
    case "hot":    return { bg: HOT,    fg: "#fff" };
    case "cool":   return { bg: INDIGO, fg: COOL };
    case "maroon": return { bg: MAROON, fg: ACCENT };
  }
}

// ---------- pose helpers ----------
function idlePose(frame: number, fps: number, phase = 0): Pose {
  const t = frame / fps;
  return {
    torso: Math.sin(t * 1.4 + phase) * 2.5,
    head:  Math.sin(t * 0.9 + phase + 0.5) * 4,
    brows: Math.sin(t * 2.1 + phase) * 1.2,
  };
}
function sanjayaReportPose(frame: number, fps: number): Pose {
  const t = frame / fps;
  const ease = Math.min(1, Math.max(0, frame / 25));
  const bob = Math.sin(t * 2.6) * 6;
  return {
    ...idlePose(frame, fps, 1.2),
    upper_arm_R: -70 * ease,
    forearm_R: (-40 + bob) * ease,
    hand_R: (-15 + bob) * ease,
    head: Math.sin(t * 1.6) * 5 + 2.5,
  };
}
function dhritGrievePose(frame: number, fps: number): Pose {
  return {
    ...idlePose(frame, fps),
    head:  Math.sin((frame / fps) * 0.9) * 4 + 7,
    torso: Math.sin((frame / fps) * 1.0) * 3 + 2.5,
  };
}
function dhritListeningPose(frame: number, fps: number): Pose {
  const t = frame / fps;
  return {
    ...idlePose(frame, fps),
    head: Math.sin(t * 1.3) * 8,
    upper_arm_L: 5 + Math.sin(t * 1.3) * 2.5,
    forearm_L: Math.sin(t * 1.3) * 1.5,
    staff: Math.sin(t * 1.3) * 2.5,
  };
}
function poseFor(key: PoseKey, frame: number, fps: number, phase = 0): Pose {
  switch (key) {
    case "idle":              return idlePose(frame, fps, phase);
    case "sanjaya_reporting": return sanjayaReportPose(frame, fps);
    case "dhrit_grieving":    return dhritGrievePose(frame, fps);
    case "dhrit_listening":   return dhritListeningPose(frame, fps);
  }
}

// ---------- shared chrome ----------

const DotPattern: React.FC = () => (
  <svg width="720" height="1280" style={{ position: "absolute", inset: 0, opacity: 0.18 }}>
    <defs>
      <pattern id="dots" x="0" y="0" width="28" height="28" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r="1.6" fill="#ffffff" />
      </pattern>
    </defs>
    <rect width="720" height="1280" fill="url(#dots)" />
  </svg>
);

const Sunburst: React.FC = () => {
  const frame = useCurrentFrame();
  const rot = (frame / FPS) * 6;
  return (
    <svg width="720" height="1280" style={{ position: "absolute", inset: 0, opacity: 0.1, mixBlendMode: "screen" }}>
      <g transform={`translate(360 640) rotate(${rot})`}>
        {Array.from({ length: 16 }).map((_, i) => (
          <polygon key={i} points="0,0 40,-900 -40,-900" fill={i % 2 ? "#ffffff" : ACCENT}
                   transform={`rotate(${(360 / 16) * i})`} />
        ))}
      </g>
    </svg>
  );
};

// Concentric rings + 12 lotus petals, very slow rotation. Static-feeling counterweight to Sunburst.
const Mandala: React.FC = () => {
  const frame = useCurrentFrame();
  const rot = (frame / FPS) * 1.5;
  return (
    <svg width="720" height="1280" style={{ position: "absolute", inset: 0, opacity: 0.08, mixBlendMode: "screen" }}>
      <g transform={`translate(360 640) rotate(${rot})`}>
        {[200, 320, 460, 620].map((r, i) => (
          <circle key={`c${i}`} r={r} fill="none"
                  stroke={i % 2 ? "#ffffff" : ACCENT} strokeWidth={1.5} strokeDasharray="4 8" />
        ))}
        {Array.from({ length: 12 }).map((_, i) => (
          <ellipse key={`p${i}`} cx={0} cy={-380} rx={28} ry={60} fill={ACCENT}
                   transform={`rotate(${(360 / 12) * i})`} />
        ))}
      </g>
    </svg>
  );
};

// 60 pseudo-random twinkling dots. Deterministic by index so renders are reproducible.
const Starfield: React.FC = () => {
  const frame = useCurrentFrame();
  const stars = Array.from({ length: 60 }, (_, i) => {
    const x = (i * 97) % 720;
    const y = (i * 131) % 1280;
    const twinkle = 0.3 + 0.7 * Math.abs(Math.sin((frame / FPS) * 1.2 + i));
    const size = 1 + (i % 3);
    return { x, y, twinkle, size, key: i };
  });
  return (
    <svg width="720" height="1280" style={{ position: "absolute", inset: 0, mixBlendMode: "screen" }}>
      {stars.map((s) => (
        <circle key={s.key} cx={s.x} cy={s.y} r={s.size} fill="#ffffff" opacity={s.twinkle * 0.5} />
      ))}
    </svg>
  );
};

// Pick a backdrop by verse number so no two consecutive reels wear the same backdrop.
// Add a new variant? Append to BACKDROPS and the switch below — the cycle expands automatically.
const BACKDROPS = ["sunburst", "mandala", "starfield", "off"] as const;
type BackdropVariant = typeof BACKDROPS[number];
function backdropFor(verseId: string, override?: string): BackdropVariant {
  const found = (BACKDROPS as readonly string[]).includes(override || "")
    ? (override as BackdropVariant) : null;
  if (found) return found;
  const n = Number(verseId.match(/bg-\d+-(\d+)/)?.[1] ?? 0);
  return BACKDROPS[n % BACKDROPS.length];
}
const Backdrop: React.FC<{ variant: BackdropVariant }> = ({ variant }) => {
  if (variant === "sunburst")  return <Sunburst />;
  if (variant === "mandala")   return <Mandala />;
  if (variant === "starfield") return <Starfield />;
  return null;   // "off"
};

const OrbitingLamp: React.FC<{ cx: number; cy: number; r: number; speed: number }> = ({ cx, cy, r, speed }) => {
  const frame = useCurrentFrame();
  const a = (frame / FPS) * speed - Math.PI / 2;
  const x = cx + r * Math.cos(a);
  const y = cy + r * Math.sin(a);
  return (
    <Img src={staticFile("svg/oil_lamp.svg")}
         style={{ position: "absolute", left: x - 50, top: y - 50, width: 100, height: 100,
                  filter: "drop-shadow(0 0 20px rgba(255,180,60,.9))" }} />
  );
};

const Chip: React.FC<{ y: number; bg: string; fg: string; shown: number; label: string }> = ({ y, bg, fg, shown, label }) => (
  <div style={{
    position: "absolute", top: y, left: "50%",
    transform: `translateX(-50%) scale(${shown})`,
    padding: "12px 24px", background: bg, color: fg,
    fontFamily: "Georgia, serif", fontWeight: 800, fontSize: 22, letterSpacing: 2, whiteSpace: "nowrap",
    borderRadius: 24, boxShadow: "0 6px 20px rgba(0,0,0,.35)",
  }}>{label}</div>
);

const TagChip: React.FC<{ x: number; y: number; tint: string; fg: string; shown: number; label: string; icon?: string }> =
({ x, y, tint, fg, shown, label, icon }) => (
  <div style={{
    position: "absolute", left: x, top: y,
    padding: "8px 14px", background: tint, color: fg,
    fontFamily: "Georgia, serif", fontWeight: 800, fontSize: 18, letterSpacing: 1.5,
    borderRadius: 8, transform: `scale(${shown})`,
    boxShadow: "0 4px 14px rgba(0,0,0,.4)", border: `2px solid ${fg}66`,
  }}>{icon ? `${icon} ` : ""}{label}</div>
);

const ChannelBug: React.FC<{ label: string }> = ({ label }) => (
  <Img src={staticFile("brand_logo.svg")} style={{
    position: "absolute", top: 28, right: 28, width: 72, height: 72,
    borderRadius: "50%", boxShadow: "0 4px 14px rgba(0,0,0,.6)",
  }} />
);

// Scroll-plaque used in SceneTitle — gold rollers + cream parchment + multi-line verse.
const VersePlaque: React.FC<{ shown: number; deva: string[]; latin: string; active?: number }> = ({ shown, deva, latin, active = -1 }) => (
  <div style={{
    position: "absolute", top: 360, left: 50, width: 620, opacity: shown,
    transform: `scale(${0.85 + 0.15 * shown})`, transformOrigin: "center center",
    filter: "drop-shadow(0 20px 40px rgba(0,0,0,.45))",
  }}>
    <div style={{ position: "absolute", top: -10, left: -24, bottom: -10, width: 48,
      background: "linear-gradient(90deg, #a07a1f 0%, #d4a72c 35%, #f5d665 50%, #d4a72c 65%, #7a5a14 100%)",
      borderRadius: 24, boxShadow: "0 6px 14px rgba(0,0,0,.4)" }} />
    <div style={{ position: "absolute", top: -10, right: -24, bottom: -10, width: 48,
      background: "linear-gradient(90deg, #7a5a14 0%, #d4a72c 35%, #f5d665 50%, #d4a72c 65%, #a07a1f 100%)",
      borderRadius: 24, boxShadow: "0 6px 14px rgba(0,0,0,.4)" }} />
    {[-24, 596].map((lx) => (
      <React.Fragment key={lx}>
        <div style={{ position: "absolute", top: -22, left: lx, width: 48, height: 24, background: "#d4a72c", border: "3px solid #7a5a14", borderRadius: "50%" }} />
        <div style={{ position: "absolute", bottom: -22, left: lx, width: 48, height: 24, background: "#d4a72c", border: "3px solid #7a5a14", borderRadius: "50%" }} />
      </React.Fragment>
    ))}
    <div style={{
      padding: "36px 56px 28px",
      background: "linear-gradient(180deg, #f8e9c4 0%, #ead7a4 100%)",
      border: "2px solid #c3a65a", borderRadius: 4, textAlign: "center",
      fontFamily: "Noto Sans Devanagari, FreeSerif, serif", color: "#4a1018",
    }}>
      {active < 0 && <div style={{ fontSize: 56, fontWeight: 800, marginBottom: 14 }}>{deva[0]}</div>}
      {(active < 0 ? deva.slice(1) : deva).map((ln, i) => {
        const on = active >= 0 && active < 99 && i === active;
        const dim = active >= 0 && active < 99 && !on;
        return (
          <div key={i} style={{
            fontSize: active < 0 ? 34 : 40, fontWeight: on ? 800 : 600, lineHeight: 1.45,
            color: dim ? "rgba(74,16,24,.38)" : "#4a1018",
            transform: `scale(${on ? 1.06 : 1})`, transition: "none",
            textShadow: on ? "0 0 18px rgba(242,140,40,.55)" : "none",
          }}>{ln}</div>
        );
      })}
      <div style={{ height: 1, background: "#c3a65a", margin: "18px 40px 10px", opacity: 0.55 }} />
      <div style={{ height: 1, background: "#c3a65a", margin: "0 60px", opacity: 0.4 }} />
      <div style={{ marginTop: 18, fontFamily: "Georgia, serif", fontStyle: "italic", fontSize: 22, color: "#7a4a1a" }}>{latin}</div>
    </div>
  </div>
);

// ---------- SCENE 1: Title — verse plaque on sunburst ----------
const SceneTitle: React.FC<{ props: TitleProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const chipIn   = spring({ frame, fps, config: { damping: 11, mass: 0.7 } });
  const plaqueIn = spring({ frame, fps, config: { damping: 15, mass: 0.6, stiffness: 180 } });
  const { recipe, sceneFrom } = React.useContext(RecipeCtx);
  const t = sceneFrom + frame / fps;
  const lines = recipe?.recitation?.lines ?? [];
  // light the pada being chanted; ALL = every line at full strength (before / after the chant)
  const ALL = 99;
  let active = -1;                                      // -1: original layout (no timing data)
  if (lines.length === props.deva.length) {
    // the latest pada that has started stays lit through the gap after it (no flicker)
    let i = -1;
    lines.forEach(([a], k) => { if (t >= a - 0.1) i = k; });
    active = i < 0 || t > lines[lines.length - 1][1] + 0.6 ? ALL : i;
  }
  return (
    <AbsoluteFill>
      <Chip y={200} bg={MAROON} fg={ACCENT} shown={chipIn} label={props.book_chip} />
      <VersePlaque shown={plaqueIn} deva={props.deva} latin={props.latin} active={active} />
      <OrbitingLamp cx={360} cy={700} r={420} speed={0.6} />
    </AbsoluteFill>
  );
};

// ---------- SCENE 2: Hook — big headline + eyebrow + chip ----------
const SceneHook: React.FC<{ props: HookProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const wordIn = spring({ frame, fps, config: { damping: 11 } });
  const chipIn = spring({ frame: frame - 48, fps, config: { damping: 11 } });
  const pulse = 1 + Math.sin((frame / fps) * 6) * 0.04;
  return (
    <AbsoluteFill>
      <div style={{
        position: "absolute", inset: 0,
        background: "radial-gradient(ellipse at 50% 50%, #2a1550 0%, #0b0518 70%)",
      }} />
      <div style={{ position: "absolute", inset: 0, opacity: 0.18 }}>
        <RiggedBG src={staticFile("svg/god_rays.svg")} />
      </div>
      <div style={{
        position: "absolute", top: 460, left: 0, right: 0, textAlign: "center",
        fontFamily: "Georgia, serif", fontSize: 28, letterSpacing: 6, color: CREAM,
        opacity: 0.6 * wordIn,
      }}>{props.eyebrow}</div>
      <div style={{
        position: "absolute", top: 540, left: 20, right: 20, textAlign: "center",
        // long headlines shrink so they stay on two lines, clear of the chip below
        fontFamily: "Georgia, serif", fontWeight: 900, fontSize: props.headline.length > 20 ? 70 : props.headline.length > 12 ? 82 : 100,
        color: ACCENT, letterSpacing: 4, lineHeight: 1.05,
        textShadow: "0 0 50px rgba(255,213,74,.75)",
        transform: `scale(${(0.5 + 0.5 * wordIn) * pulse})`, opacity: wordIn,
      }}>{props.headline}</div>
      <Chip y={800} bg={HOT} fg="#fff" shown={chipIn} label={props.chip} />
    </AbsoluteFill>
  );
};

// ---------- SCENE 3: Two armies — silhouettes + dashed divider + keyword chip ----------
const SceneTwoArmies: React.FC<{ props: ArmiesProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const leftIn  = spring({ frame, fps, config: { damping: 11 } });
  const rightIn = spring({ frame: frame - 10, fps, config: { damping: 11 } });
  const chipIn  = spring({ frame: frame - 35, fps, config: { damping: 11 } });
  const lineGrow = interpolate(frame, [20, 70], [0, 1], { extrapolateRight: "clamp" });
  const chipPulse = 1 + Math.sin((frame / fps) * 3) * 0.04;
  return (
    <AbsoluteFill>
      <RiggedBG src={staticFile(`svg/${props.background}.svg`)} />
      <div style={{ position: "absolute", inset: 0, opacity: 0.25,
                    transform: `translateX(${Math.sin(frame / fps) * 10}px)` }}>
        <RiggedBG src={staticFile("svg/dust_haze.svg")} />
      </div>
      <div style={{ position: "absolute", top: 560, left: 0, width: 360, height: 420, overflow: "hidden" }}>
        <Img src={staticFile(`svg/${props.left_army}.svg`)}
             style={{ position: "absolute", top: 0, left: -20, width: 440, height: "auto",
                      opacity: leftIn, transform: `translateX(${-200 * (1 - leftIn)}px)`,
                      filter: "drop-shadow(0 10px 20px rgba(0,0,0,.4))" }} />
      </div>
      <div style={{ position: "absolute", top: 560, right: 0, width: 360, height: 420, overflow: "hidden" }}>
        <Img src={staticFile(`svg/${props.right_army}.svg`)}
             style={{ position: "absolute", top: 0, right: -20, width: 440, height: "auto",
                      opacity: rightIn, transform: `translateX(${200 * (1 - rightIn)}px)`,
                      filter: "drop-shadow(0 10px 20px rgba(0,0,0,.4))" }} />
      </div>
      <div style={{
        position: "absolute", top: 520, left: "50%", width: 0, height: 480 * lineGrow,
        borderLeft: `3px dashed ${CREAM}`, opacity: 0.55, transform: "translateX(-50%)",
      }} />
      <div style={{
        position: "absolute", top: 800, left: "50%",
        transform: `translateX(-50%) scale(${chipIn * chipPulse})`,
        padding: "14px 36px", background: ACCENT, color: MAROON,
        fontFamily: "Georgia, serif", fontWeight: 900, fontSize: 32, letterSpacing: 3,
        borderRadius: 40, boxShadow: "0 0 50px rgba(255,213,74,.85), 0 10px 24px rgba(0,0,0,.4)",
      }}>{props.keyword}</div>
    </AbsoluteFill>
  );
};

// ---------- SCENE 4: Dialogue — two rigged characters + background + tag chips ----------
const SceneDialogue: React.FC<{ props: DialogueProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dIn = spring({ frame, fps, config: { damping: 12 } });
  const sIn = spring({ frame: frame - 15, fps, config: { damping: 12 } });
  const tag1 = spring({ frame: frame - 55, fps, config: { damping: 12 } });
  const tag2 = spring({ frame: frame - 70, fps, config: { damping: 12 } });
  const dBob = Math.sin((frame / fps) * 1.5) * 4;
  const sBob = Math.sin((frame / fps) * 1.7 + 0.5) * 4;
  const leftTint  = tintColor(props.left.chip_tint  || "maroon");
  const rightTint = tintColor(props.right.chip_tint || "cool");
  return (
    <AbsoluteFill>
      <RiggedBG src={staticFile(`svg/${props.background}.svg`)} />
      <div style={{ position: "absolute", left: 40, top: 420 + dBob,
                    transform: `translateY(${200 * (1 - dIn)}px)`,
                    filter: "drop-shadow(0 10px 20px rgba(0,0,0,0.5))" }}>
        <RiggedChar src={staticFile(`svg/${props.left.char}.svg`)}
                    width={300}
                    pose={poseFor(props.left.pose, frame, fps, 0.4)} />
      </div>
      <div style={{ position: "absolute", right: 40, top: 420 + sBob,
                    transform: `translateY(${200 * (1 - sIn)}px)`,
                    filter: "drop-shadow(0 10px 20px rgba(0,0,0,0.5))" }}>
        <RiggedChar src={staticFile(`svg/${props.right.char}.svg`)}
                    width={300}
                    pose={poseFor(props.right.pose, Math.max(0, frame - 55), fps, 1.1)} />
      </div>
      <Img src={staticFile("svg/oil_lamp.svg")}
           style={{ position: "absolute", bottom: 180, left: 40, width: 90, height: 90,
                    filter: "drop-shadow(0 0 18px rgba(255,180,60,.9))",
                    opacity: spring({ frame: frame - 30, fps, config: { damping: 12 } }) }} />
      {props.left.label  && <TagChip x={60}  y={220} tint={leftTint.bg}  fg={leftTint.fg}  shown={tag1} label={props.left.label}  />}
      {props.right.label && <TagChip x={430} y={220} tint={rightTint.bg} fg={rightTint.fg} shown={tag2} label={props.right.label} icon={props.right.icon} />}
    </AbsoluteFill>
  );
};

// ---------- SCENE 5: Verse plaque with counter chips ----------
const SceneVersePlaque: React.FC<{ props: VersePlaqueProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const plaqueIn = spring({ frame, fps, config: { damping: 11 } });
  const chipA = spring({ frame: frame - 20, fps, config: { damping: 10 } });
  const chipB = spring({ frame: frame - 45, fps, config: { damping: 10 } });
  const capIn = spring({ frame: frame - 10, fps, config: { damping: 10 } });
  // If 2 highlighted words, emit two counter-chips; otherwise just the plaque.
  const chips = props.highlighted_words ?? [];
  return (
    <AbsoluteFill>
      <div style={{
        position: "absolute", top: 220, left: 36, right: 36,
        background: CREAM, borderRadius: 18, padding: "26px 22px", textAlign: "center",
        color: "#3a1a10", fontFamily: "Georgia, serif", border: `4px solid ${ACCENT}`,
        boxShadow: "0 16px 40px rgba(0,0,0,.4)",
        transform: `translateY(${120 * (1 - plaqueIn)}px) scale(${0.9 + 0.1 * plaqueIn})`,
        opacity: plaqueIn,
      }}>
        <div style={{ fontWeight: 900, fontSize: 52, color: MAROON }}>{props.deva[0]}</div>
        {props.deva.slice(1).map((ln, i) => (
          <div key={i} style={{ fontSize: 34, lineHeight: 1.4, marginTop: 8, color: "#5a2a18" }}>{ln}</div>
        ))}
        <div style={{ marginTop: 14, fontSize: 24, fontStyle: "italic", color: "#7a4a1a" }}>{props.latin}</div>
      </div>
      {chips.length >= 2 && (
        <div style={{ position: "absolute", top: 620, left: 40, right: 40,
                      display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <CounterChip inProg={chipA} tint={MAROON}  fg={ACCENT} title={chips[0]} />
          <CounterChip inProg={chipB} tint={INDIGO}  fg={COOL}   title={chips[1]} />
        </div>
      )}
      {props.caption && (
        <div style={{ position: "absolute", top: 800, left: 0, right: 0, textAlign: "center",
                      color: CREAM, fontFamily: "Georgia, serif", fontWeight: 800, fontSize: 34,
                      opacity: capIn, transform: `translateY(${20 * (1 - capIn)}px)` }}>
          "{props.caption}"
        </div>
      )}
    </AbsoluteFill>
  );
};

const CounterChip: React.FC<{ inProg: number; tint: string; fg: string; title: string }> =
({ inProg, tint, fg, title }) => (
  <div style={{
    width: 300, padding: "16px 10px", background: tint, color: fg,
    fontFamily: "Georgia, serif", textAlign: "center", borderRadius: 14,
    border: `3px solid ${fg}`, boxShadow: "0 6px 20px rgba(0,0,0,.35)",
    transform: `scale(${inProg})`,
  }}>
    <div style={{ fontWeight: 900, fontSize: 26, letterSpacing: 1, lineHeight: 1.3 }}>{title}</div>
  </div>
);

// ---------- SCENE 6: Emphasis — one big pulsing chip, other greys out ----------
const SceneEmphasis: React.FC<{ props: EmphasisProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const inProg = spring({ frame, fps, config: { damping: 11 } });
  const pulse = 1 + 0.06 * Math.sin((frame / fps) * 4);
  const otherFade = interpolate(frame, [20, 60], [1, 0.8], { extrapolateRight: "clamp" });
  const haloTint = props.halo_color === "cool" ? COOL : props.halo_color === "gold" ? ACCENT : HOT;
  return (
    <AbsoluteFill>
      <div style={{
        position: "absolute", top: 410, left: "50%",
        transform: `translateX(-50%) scale(${inProg * pulse})`,
        padding: "26px 44px", background: MAROON, color: ACCENT,
        fontFamily: "Georgia, serif", fontWeight: 900,
        // shrink big_text when a sub_text sits below it so the 60px glow doesn't collide
        fontSize: props.sub_text ? 54 : 66, letterSpacing: 3,
        borderRadius: 24, border: `6px solid ${ACCENT}`,
        boxShadow: `0 0 ${30 + 30 * (pulse - 1) * 10}px ${haloTint}cc`,
      }}>{props.big_text}</div>
      {props.sub_text && (
        <div style={{
          position: "absolute", top: 760, left: "50%", transform: "translateX(-50%)", whiteSpace: "nowrap",
          padding: "16px 28px", color: `rgba(154,200,255,${otherFade})`, background: "rgba(10,4,22,.45)",
          fontFamily: "Georgia, serif", fontWeight: 800, fontSize: 32, letterSpacing: 2,
          borderRadius: 16, border: `3px dashed rgba(154,200,255,${otherFade * 0.6})`,
        }}>· {props.sub_text} ·</div>
      )}
    </AbsoluteFill>
  );
};

// ---------- SCENE 7: Reflection — glyph above two characters + dividing line ----------
const SceneReflection: React.FC<{ props: ReflectionProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const palaceIn = spring({ frame, fps, config: { damping: 11 } });
  const lineGrow = interpolate(frame, [40, 110], [0, 1], { extrapolateRight: "clamp" });
  const dIn = spring({ frame: frame - 6, fps, config: { damping: 13 } });
  const sIn = spring({ frame: frame - 10, fps, config: { damping: 13 } });
  const showLine = props.dividing_line !== false;
  return (
    <AbsoluteFill>
      <div style={{
        position: "absolute", top: 130, left: 180, width: 360,
        opacity: palaceIn * 0.65,
        transform: `scale(${0.9 + 0.1 * palaceIn})`,
        filter: "drop-shadow(0 0 20px rgba(255,213,74,.4))",
      }}>
        <RiggedChar src={staticFile(`svg/${props.glyph_svg}.svg`)} width={360} />
      </div>
      <div style={{ position: "absolute", left: 20, top: 500,
                    transform: `translateX(${-200 * (1 - dIn)}px)` }}>
        <RiggedChar src={staticFile(`svg/${props.left.char}.svg`)}
                    width={280}
                    pose={poseFor(props.left.pose, frame, fps)} />
      </div>
      <div style={{ position: "absolute", right: 20, top: 500,
                    transform: `translateX(${200 * (1 - sIn)}px)` }}>
        <RiggedChar src={staticFile(`svg/${props.right.char}.svg`)}
                    width={280}
                    pose={poseFor(props.right.pose, frame, fps, 0.7)} />
      </div>
      {showLine && (
        <div style={{
          position: "absolute", top: 500, left: "50%", width: 6, height: 540 * lineGrow,
          background: HOT, transform: "translateX(-50%)",
          boxShadow: `0 0 20px ${HOT}`, borderRadius: 3,
        }} />
      )}
    </AbsoluteFill>
  );
};

// ---------- SCENE 9: Spotlight — one character, big and centred, under a soft light ----------
const SceneSpotlight: React.FC<{ props: SpotlightProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const cIn = spring({ frame, fps, config: { damping: 14 } });
  const headIn = spring({ frame: frame - 12, fps, config: { damping: 12 } });
  const push = interpolate(frame, [0, durationInFrames], [1, 1.06]);
  const glow = props.glow === "cool" ? COOL : props.glow === "hot" ? HOT : ACCENT;
  const flicker = 0.9 + 0.1 * Math.sin((frame / fps) * 7) * Math.sin((frame / fps) * 2.3);
  return (
    <AbsoluteFill>
      {props.background && (
        <div style={{ position: "absolute", inset: 0, transform: `scale(${push})`, filter: "brightness(.45) saturate(.8)" }}>
          <RiggedBG src={staticFile(`svg/${props.background}.svg`)} />
        </div>
      )}
      <div style={{ position: "absolute", inset: 0, opacity: flicker,
        background: "radial-gradient(ellipse 55% 45% at 50% 58%, rgba(255,214,140,.30) 0%, rgba(0,0,0,0) 70%), " +
                    "radial-gradient(ellipse at 50% 50%, rgba(0,0,0,0) 40%, rgba(5,2,12,.75) 100%)" }} />
      <div style={{ position: "absolute", left: 360 - 210, top: 260,
                    transform: `translateY(${60 * (1 - cIn)}px) scale(${push})`, transformOrigin: "50% 100%",
                    opacity: cIn, filter: "drop-shadow(0 16px 30px rgba(0,0,0,.6))" }}>
        <RiggedChar src={staticFile(`svg/${props.char}.svg`)} width={420}
                    pose={poseFor(props.pose, frame, fps, 0.4)} />
      </div>
      {props.eyebrow && (
        <div style={{ position: "absolute", top: 120, left: 0, right: 0, textAlign: "center",
                      fontFamily: "Georgia, serif", fontSize: 24, letterSpacing: 6, color: CREAM,
                      opacity: 0.75 * headIn }}>{props.eyebrow}</div>
      )}
      <div style={{ position: "absolute", top: 160, left: 30, right: 30, textAlign: "center",
                    fontFamily: "Georgia, serif", fontWeight: 900, fontSize: props.headline.length > 16 ? 50 : 62,
                    lineHeight: 1.08, color: ACCENT, letterSpacing: 2, opacity: headIn,
                    textShadow: `0 0 36px ${glow}aa`, transform: `scale(${0.85 + 0.15 * headIn})` }}>
        {props.headline}
      </div>
    </AbsoluteFill>
  );
};

// ---------- SCENE: Quiz — "guess the word" card, options, 3-2-1 countdown, reveal ----------
const SceneQuiz: React.FC<{ props: QuizProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { sceneFrom, sceneTo } = React.useContext(RecipeCtx);
  const t = frame / fps;
  const reveal = !!props.reveal;
  const opts = props.options.map((o) => (typeof o === "string" ? { label: o } : o));
  const withChars = opts.some((o) => o.char);
  // On the reveal scene everything is already on screen; only the answer animates.
  const st = (d: number) => (reveal ? 1 : spring({ frame: frame - d, fps, config: { damping: 13 } }));
  const eyeIn = st(0);
  const wordIn = st(6);
  const qIn = st(16);
  const optIn = opts.map((_, i) => st(24 + i * 7));
  const rv = reveal ? spring({ frame: frame - 2, fps, config: { damping: 9, stiffness: 140 } }) : 0;
  const capIn = reveal ? spring({ frame: frame - 14, fps, config: { damping: 12 } }) : 0;
  const chipIn = (props.chips || []).map((_, i) => spring({ frame: frame - 40 - i * 18, fps, config: { damping: 12 } }));
  // countdown over the scene's last N seconds
  const n = props.countdown || 0;
  const remain = sceneTo - (sceneFrom + t);
  const counting = n > 0 && remain <= n && remain > 0;
  const num = Math.ceil(remain);
  const inSec = counting ? 1 - (remain - Math.floor(remain)) : 0; // 0→1 within each second
  const pulse = counting ? 1 + 0.25 * Math.exp(-inSec * 6) : 1;
  const ring = counting ? remain / n : 0;
  const wobble = reveal ? 0 : Math.sin(t * 2.2) * 1.2;
  const topWord = props.word ? 170 : 150;
  const qTop = props.word ? 430 : props.char ? 615 : 260;
  const optTop = qTop + 80;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", inset: 0,
        background: "radial-gradient(ellipse 70% 50% at 50% 35%, rgba(255,213,74,.16) 0%, rgba(0,0,0,0) 70%)" }} />
      {props.eyebrow && (
        <div style={{ position: "absolute", top: 96, left: 0, right: 0, display: "flex", justifyContent: "center",
                      opacity: eyeIn, transform: `scale(${0.8 + 0.2 * eyeIn})` }}>
          <div style={{ padding: "8px 22px", borderRadius: 22, background: HOT, color: "#fff",
                        fontFamily: "Georgia, serif", fontWeight: 900, fontSize: 22, letterSpacing: 5,
                        boxShadow: "0 6px 18px rgba(0,0,0,.4)" }}>{props.eyebrow}</div>
        </div>
      )}
      {props.char && !props.word && (
        <div style={{ position: "absolute", left: 360 - 130, top: 140, opacity: wordIn,
                      transform: `translateY(${50 * (1 - wordIn)}px)`,
                      filter: "drop-shadow(0 16px 30px rgba(0,0,0,.6))" }}>
          <RiggedChar src={staticFile(`svg/${props.char}.svg`)} width={260} pose={idlePose(frame, fps, 0.5)} />
        </div>
      )}
      {props.word && (
        <div style={{ position: "absolute", top: topWord, left: 110, width: 500, opacity: wordIn,
                      transform: `translateY(${40 * (1 - wordIn)}px) rotate(${wobble}deg)`,
                      padding: "26px 20px 20px", textAlign: "center", borderRadius: 10,
                      background: "linear-gradient(180deg, #f8e9c4 0%, #ead7a4 100%)",
                      border: "3px solid #c3a65a", boxShadow: "0 18px 40px rgba(0,0,0,.5)" }}>
          <div style={{ fontFamily: "Noto Sans Devanagari, FreeSerif, serif", fontSize: 88, fontWeight: 800,
                        color: "#4a1018", lineHeight: 1.15,
                        textShadow: reveal ? `0 0 ${24 * rv}px rgba(242,140,40,.7)` : "none" }}>{props.word}</div>
          {props.latin && (
            <div style={{ marginTop: 6, fontFamily: "Georgia, serif", fontStyle: "italic", fontSize: 30,
                          color: "#7a4a1a" }}>{props.latin}</div>
          )}
        </div>
      )}
      <div style={{ position: "absolute", top: qTop, left: 30, right: 30, textAlign: "center",
                    fontFamily: "Georgia, serif", fontWeight: 900, fontSize: props.question.length > 22 ? 38 : 46,
                    color: CREAM, letterSpacing: 2, opacity: qIn, transform: `scale(${0.85 + 0.15 * qIn})`,
                    textShadow: "0 4px 18px rgba(0,0,0,.6)" }}>{props.question}</div>
      {withChars ? (
        opts.map((o, i) => {
          const w = Math.min(300, (660 - (opts.length - 1) * 20) / opts.length);
          const x = 360 - (opts.length * w + (opts.length - 1) * 20) / 2 + i * (w + 20);
          return (
            <div key={i} style={{ position: "absolute", top: optTop, left: x, width: w, height: 400,
                                  borderRadius: 18, overflow: "hidden", opacity: optIn[i],
                                  transform: `translateY(${60 * (1 - optIn[i])}px) rotate(${(i ? 1 : -1) * 1.5}deg)`,
                                  background: "linear-gradient(180deg, rgba(30,58,138,.55) 0%, rgba(10,4,22,.85) 100%)",
                                  border: `3px solid ${i ? HOT : COOL}`, boxShadow: "0 14px 30px rgba(0,0,0,.45)" }}>
              {o.char && (
                <div style={{ position: "absolute", left: (w - 230) / 2, top: 14 }}>
                  <RiggedChar src={staticFile(`svg/${o.char}.svg`)} width={230}
                              pose={idlePose(frame, fps, 0.7 * i)} />
                </div>
              )}
              <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, padding: "14px 6px",
                            background: i ? HOT : INDIGO, color: "#fff", textAlign: "center",
                            fontFamily: "Georgia, serif", fontWeight: 900, fontSize: 26, letterSpacing: 2 }}>
                {o.label}
              </div>
            </div>
          );
        })
      ) : (
        opts.map((o, i) => {
          const right = reveal && i === props.answer;
          const wrong = reveal && i !== props.answer;
          return (
            <div key={i} style={{ position: "absolute", top: optTop + i * 100, left: 90, width: 540, height: 80,
                                  borderRadius: 40, display: "flex", alignItems: "center", justifyContent: "center",
                                  fontFamily: "Georgia, serif", fontWeight: 900, fontSize: 32, letterSpacing: 3,
                                  background: right ? ACCENT : "rgba(245,236,212,.10)",
                                  color: right ? MAROON : CREAM,
                                  border: `3px solid ${right ? "#fff3b0" : "rgba(245,236,212,.45)"}`,
                                  opacity: optIn[i] * (wrong ? 1 - 0.6 * rv : 1),
                                  transform: `translateX(${(i % 2 ? 1 : -1) * 120 * (1 - optIn[i])}px) ` +
                                             `scale(${right ? 1 + 0.1 * rv : 1 - 0.04 * (wrong ? rv : 0)})`,
                                  boxShadow: right ? `0 0 ${40 * rv}px rgba(255,213,74,.8)` : "0 6px 18px rgba(0,0,0,.35)" }}>
              {o.label}{right ? "  ✓" : ""}
            </div>
          );
        })
      )}
      {counting && (
        <div style={{ position: "absolute", top: optTop + opts.length * 100 + 30, left: 360 - 75, width: 150, height: 150,
                      transform: `scale(${pulse})` }}>
          <svg width="150" height="150" style={{ position: "absolute", inset: 0 }}>
            <circle cx="75" cy="75" r="64" fill="rgba(10,4,22,.85)" stroke="rgba(255,255,255,.15)" strokeWidth="10" />
            <circle cx="75" cy="75" r="64" fill="none" stroke={num <= 1 ? HOT : ACCENT} strokeWidth="10"
                    strokeLinecap="round" strokeDasharray={`${2 * Math.PI * 64}`}
                    strokeDashoffset={`${2 * Math.PI * 64 * (1 - ring)}`} transform="rotate(-90 75 75)" />
          </svg>
          <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
                        fontFamily: "Georgia, serif", fontWeight: 900, fontSize: 76,
                        color: num <= 1 ? HOT : ACCENT }}>{num}</div>
        </div>
      )}
      {reveal && props.caption && (
        <div style={{ position: "absolute", top: optTop + opts.length * 100 + 40, left: 0, right: 0,
                      textAlign: "center", fontFamily: "Georgia, serif", fontWeight: 900, fontSize: 40,
                      letterSpacing: 3, color: ACCENT, opacity: capIn, transform: `scale(${0.7 + 0.3 * capIn})`,
                      textShadow: "0 0 30px rgba(255,213,74,.6)" }}>{props.caption}</div>
      )}
      {(props.chips || []).map((lbl, i) => (
        <Chip key={i} y={(withChars ? optTop + 430 : optTop + opts.length * 100 + 10) + i * 60} bg={i === 0 ? CREAM : HOT} fg={i === 0 ? MAROON : "#fff"}
              shown={chipIn[i]} label={lbl} />
      ))}
    </AbsoluteFill>
  );
};

// ---------- SCENE 8: Outro — two characters rise, halo, headline, chips ----------
const SceneOutro: React.FC<{ props: OutroProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const haloIn = spring({ frame, fps, config: { damping: 11 } });
  const lIn = spring({ frame: frame - 6, fps, config: { damping: 13 } });
  const rIn = spring({ frame: frame - 16, fps, config: { damping: 13 } });
  const headIn = spring({ frame: frame - 25, fps, config: { damping: 11 } });
  const chipSprings = (props.chips || []).map((_, i) =>
    spring({ frame: frame - 45 - i * 25, fps, config: { damping: 12 } })
  );
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", inset: 0, opacity: 0.4 * haloIn }}>
        <RiggedBG src={staticFile("svg/god_rays.svg")} />
      </div>
      <div style={{
        position: "absolute", top: 120, left: 260, width: 200, opacity: 0.85,
        transform: `scale(${haloIn})`,
        filter: "drop-shadow(0 0 30px rgba(255,213,74,.55))",
      }}>
        <RiggedChar src={staticFile(`svg/${props.halo_svg || "lotus"}.svg`)} width={200} />
      </div>
      <div style={{
        position: "absolute", left: 30, top: 420, width: 320,
        transform: `translateY(${80 * (1 - lIn)}px)`, opacity: lIn,
        filter: "drop-shadow(0 20px 40px rgba(0,0,0,.4))",
      }}>
        <RiggedChar src={staticFile(`svg/${props.left_char}.svg`)}
                    width={320} pose={idlePose(frame, fps, 0.3)} />
      </div>
      <div style={{
        position: "absolute", right: 30, top: 420, width: 320,
        transform: `translateY(${80 * (1 - rIn)}px)`, opacity: rIn,
        filter: "drop-shadow(0 20px 40px rgba(0,0,0,.4))",
      }}>
        <RiggedChar src={staticFile(`svg/${props.right_char}.svg`)}
                    width={320} pose={idlePose(frame, fps, 1.4)} />
      </div>
      <div style={{
        position: "absolute", top: 300, left: 30, right: 30, textAlign: "center", lineHeight: 1.1,
        fontFamily: "Georgia, serif", fontWeight: 900, fontSize: props.headline.length > 14 ? 50 : 64,
        color: ACCENT, letterSpacing: 4,
        textShadow: "0 0 36px rgba(255,213,74,.6)",
        transform: `scale(${headIn})`, opacity: headIn,
      }}>{props.headline}</div>
      {(props.chips || []).map((lbl, i) => (
        <Chip key={i} y={760 + i * 64}
              bg={i === 0 ? CREAM : HOT}
              fg={i === 0 ? MAROON : "#fff"}
              shown={chipSprings[i]} label={lbl} />
      ))}
    </AbsoluteFill>
  );
};

// ---------- SCENE 9: AI Video / Keyframe Still ----------
const SceneAiVideo: React.FC<{ scene: AiVideoScene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const p = scene.props ?? {};
  const clipSrc = scene.clip_src ?? p.clip_src;
  const clipDurSec = scene.clip_duration_sec ?? p.clip_duration_sec;
  const imgSrc = scene.image_public ?? p.image_public;
  const chip = scene.chip ?? p.chip;
  const ambientVol = scene.ambient_volume ?? p.ambient_volume ?? 0;
  const kenBurns = scene.ken_burns ?? p.ken_burns ?? true;

  const chipIn = spring({ frame: frame - 4, fps, config: { damping: 12 } });
  const sceneDurSec = durationInFrames / fps;
  const playbackRate =
    clipDurSec && clipDurSec < sceneDurSec
      ? Math.max(0.5, clipDurSec / sceneDurSec)
      : 1;
  const zoom = kenBurns
    ? interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.04], {
        extrapolateRight: "clamp",
      })
    : 1.0;

  const mediaStyle: React.CSSProperties = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    transform: `scale(${zoom})`,
  };

  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {clipSrc ? (
        <OffthreadVideo
          src={staticFile(clipSrc)}
          muted={ambientVol <= 0}
          volume={ambientVol}
          playbackRate={playbackRate}
          style={mediaStyle}
        />
      ) : imgSrc ? (
        <Img src={staticFile(imgSrc)} style={mediaStyle} />
      ) : (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 50% 40%, #241838 0%, #090612 100%)",
          }}
        />
      )}
      {/* Top & bottom gradient scrims keep top chips and bottom captions legible over video */}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.45) 0%, rgba(0,0,0,0) 24%, rgba(0,0,0,0) 68%, rgba(0,0,0,0.6) 100%)",
          pointerEvents: "none",
        }}
      />
      {chip && <Chip y={120} bg={ACCENT} fg={MAROON} shown={chipIn} label={chip} />}
    </AbsoluteFill>
  );
};

// ---------- scene dispatch ----------

const SceneDispatch: React.FC<{ scene: Scene }> = ({ scene }) => {
  switch (scene.type) {
    case "title":        return <SceneTitle        props={scene.props} />;
    case "hook":         return <SceneHook         props={scene.props} />;
    case "two_armies":   return <SceneTwoArmies    props={scene.props} />;
    case "dialogue":     return <SceneDialogue     props={scene.props} />;
    case "verse_plaque": return <SceneVersePlaque  props={scene.props} />;
    case "emphasis":     return <SceneEmphasis     props={scene.props} />;
    case "reflection":   return <SceneReflection   props={scene.props} />;
    case "spotlight":    return <SceneSpotlight    props={scene.props} />;
    case "quiz":         return <SceneQuiz         props={scene.props} />;
    case "outro":        return <SceneOutro        props={scene.props} />;
    case "ai_video":     return <SceneAiVideo      scene={scene} />;
  }
};

// Soft crossfade in/out and a slow push-in on every scene.
const SceneFrame: React.FC<{ children: React.ReactNode; first: boolean; last: boolean }> = ({ children, first, last }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const fadeIn = first ? 1 : interpolate(frame, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  const fadeOut = last ? 1 : interpolate(frame, [durationInFrames - 6, durationInFrames], [1, 0],
                                         { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const push = interpolate(frame, [0, durationInFrames], [1, 1.025]);
  return (
    <AbsoluteFill style={{ opacity: Math.min(fadeIn, fadeOut), transform: `scale(${push})` }}>
      {children}
    </AbsoluteFill>
  );
};

// ---------- top-level: recipe-driven ----------

type Timings = { duration: number; words: { word: string; start: number; end: number }[] };

function sceneSpan(sc: Scene, cursor: number): { from: number; to: number } {
  if (typeof sc.from === "number" && typeof sc.to === "number") {
    return { from: sc.from, to: sc.to };
  }
  const dur = sc.type === "ai_video" && typeof sc.duration_sec === "number" ? sc.duration_sec : 4;
  return { from: cursor, to: cursor + dur };
}

export const Episode: React.FC<{
  recipe: Recipe;
  timings: Timings;
  audioSrc: string;
}> = ({ recipe, timings, audioSrc }) => {
  const episodeId = recipe.episode_id ?? recipe.verse_id ?? "";
  const fullBleed = recipe.scenes.every((s) => s.type === "ai_video");
  let cursor = 0;
  const spans = recipe.scenes.map((sc) => {
    const sp = sceneSpan(sc, cursor);
    cursor = sp.to;
    return sp;
  });

  const resolvedAudio = !audioSrc
    ? ""
    : audioSrc.startsWith("http") || audioSrc.startsWith("/public/") || audioSrc.startsWith("data:")
      ? audioSrc
      : staticFile(audioSrc);

  return (
    <AbsoluteFill style={{ background: BG }}>
      {!fullBleed && <DotPattern />}
      {!fullBleed && <Backdrop variant={backdropFor(episodeId, recipe.backdrop)} />}
      {resolvedAudio ? <Audio src={resolvedAudio} /> : null}
      {recipe.scenes.map((sc, i) => {
        const { from, to } = spans[i];
        return (
          <Sequence
            key={i}
            from={Math.round(from * FPS)}
            durationInFrames={Math.max(1, Math.round((to - from) * FPS) + (i < recipe.scenes.length - 1 ? 6 : 0))}
          >
            <RecipeCtx.Provider value={{ recipe, sceneFrom: from, sceneTo: to }}>
              <SceneFrame first={i === 0} last={i === recipe.scenes.length - 1}>
                <SceneDispatch scene={sc} />
              </SceneFrame>
            </RecipeCtx.Provider>
          </Sequence>
        );
      })}
      <Captions words={timings.words} recitationStart={recipe.recitation?.start ?? 0}
                recitationEnd={recipe.recitation?.end ?? 0}
                keywords={recipe.caption_keywords} />
      <ChannelBug label={recipe.channel_bug ?? ""} />
    </AbsoluteFill>
  );
};

// Historical alias preserved for any external imports.
export const GitaShort = Episode;
