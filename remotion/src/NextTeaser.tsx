// Per-episode end-card teasing the next verse. Rendered twice per episode
// (platform "yt" and "ig") so each has its own CTA copy, then concat'd onto
// the main verse MP4 by bin/render-verse. Falls back to the static
// SubscribeCTA outro when authored.yaml has no `next_teaser:` block.
import {
  AbsoluteFill,
  Audio,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { RiggedChar } from "./RiggedSvg";

const BG     = "#0e3b44";
const ACCENT = "#ffd54a";
const IG_BG  = "#e4405f";   // Instagram magenta
const YT_BG  = "#ff0033";   // YouTube red

export type NextTeaserProps = {
  platform: "yt" | "ig";
  nextLabel: string;        // e.g. "VERSE 1.3"
  headline: string;         // one-liner hook for the next verse
  characterSrc: string;     // e.g. "svg/arjuna.svg"
  audioSrc?: string;        // staticFile-relative path, e.g. "bg-01-01/teaser_voice_yt.wav"
  seconds?: number;         // card length (Root calculateMetadata); render-verse sets voice + 1.4 s
};

export const NextTeaser: React.FC<NextTeaserProps> = ({
  platform, nextLabel, headline, characterSrc, audioSrc,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const charIn    = spring({ frame,          fps, config: { damping: 18, mass: 1.1 } });
  const headIn    = spring({ frame: frame - 35, fps, config: { damping: 11 } });
  const ctaIn     = spring({ frame: frame - 65, fps, config: { damping: 12 } });

  // gentle breathing on the character once settled
  const settled = Math.max(0, frame - 40);
  const pulse   = 1 + 0.02 * Math.sin((settled / fps) * 1.8);

  const tailFade = interpolate(
    frame,
    [durationInFrames - 10, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  const ctaText = platform === "ig" ? "FOLLOW FOR NEXT VERSE" : "SUBSCRIBE FOR NEXT VERSE";
  void nextLabel;   // kept on the prop so defaultProps stay compatible; not used in the UI

  return (
    <AbsoluteFill style={{ background: BG, opacity: tailFade }}>
      <DotPattern />

      {/* god-rays behind character */}
      <div style={{ position: "absolute", inset: 0, opacity: 0.45 * charIn }}>
        <AbsoluteFill>
          <img src={staticFile("svg/god_rays.svg")} style={{ width: "100%", height: "100%" }} />
        </AbsoluteFill>
      </div>

      {/* character glimpse — large, centered */}
      <div
        style={{
          position: "absolute",
          left: 180,
          top: 460,
          width: 360,
          transform: `scale(${charIn * pulse})`,
          transformOrigin: "center",
          filter:
            "drop-shadow(0 0 40px rgba(255,213,74,.55)) drop-shadow(0 0 80px rgba(255,180,60,.3))",
        }}
      >
        <RiggedChar src={staticFile(characterSrc)} width={360} />
      </div>

      {/* headline */}
      <div
        style={{
          position: "absolute",
          top: 220,
          left: 40,
          right: 40,
          textAlign: "center",
          fontFamily: "Georgia, serif",
          fontWeight: 900,
          fontSize: 54,
          color: ACCENT,
          textShadow: "0 0 30px rgba(255,213,74,.5)",
          transform: `scale(${headIn})`,
          opacity: headIn,
          lineHeight: 1.1,
        }}
      >
        {headline}
      </div>

      {/* platform CTA chip */}
      <div
        style={{
          position: "absolute",
          top: 1050,
          left: "50%",
          transform: `translateX(-50%) scale(${ctaIn})`,
          padding: "16px 32px",
          background: platform === "ig" ? IG_BG : YT_BG,
          color: "#fff",
          fontFamily: "Georgia, serif",
          fontWeight: 800,
          fontSize: 24,
          letterSpacing: 2,
          borderRadius: 28,
          boxShadow: "0 6px 20px rgba(0,0,0,.4)",
          whiteSpace: "nowrap",
        }}
      >
        {ctaText}
      </div>

      {audioSrc && <Audio src={staticFile(audioSrc)} volume={1.0} />}
    </AbsoluteFill>
  );
};

const DotPattern: React.FC = () => (
  <svg width="720" height="1280" style={{ position: "absolute", inset: 0, opacity: 0.16 }}>
    <defs>
      <pattern id="t_dots" x="0" y="0" width="28" height="28" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r="1.6" fill="#ffffff" />
      </pattern>
    </defs>
    <rect width="720" height="1280" fill="url(#t_dots)" />
  </svg>
);
