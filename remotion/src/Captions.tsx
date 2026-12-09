import { useCurrentFrame, useVideoConfig } from "remotion";

type Word = { word: string; start: number; end: number };
type Phrase = { words: Word[]; first: number; start: number; end: number; sanskrit: boolean };

// Fallback highlight words (used when the recipe has no caption_keywords).
const DEFAULT_HOT = ["confession", "sons", "dharma"];
const DEFAULT_COOL = ["pandu", "kurukshetra"];

const norm = (w: string) => w.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

// Phrase-by-phrase captions: a phrase ends at punctuation (once it has 3+ words), at 6 words,
// at a pause in the voice, or where the chanted verse hands over to the narration. Between
// phrases (pauses) the caption box is hidden, so silences read as silences.
function phrases(words: Word[], recStart: number, recitationEnd: number): Phrase[] {
  const inRec = (t: number) => t >= recStart && t < recitationEnd;
  const out: Phrase[] = [];
  let cur: Word[] = [];
  let first = 0;
  const flush = () => {
    if (cur.length) {
      out.push({ words: cur, first, start: cur[0].start, end: cur[cur.length - 1].end,
                 sanskrit: inRec(cur[0].start) });
    }
    cur = [];
  };
  words.forEach((w, i) => {
    const prev = words[i - 1];
    if (cur.length && prev) {
      const gap = w.start - prev.end;
      const sk = inRec(prev.start);
      const crosses = sk !== inRec(w.start);
      const punct = /[.?!,;:]$/.test(prev.word) && cur.length >= 3;
      const strong = /[.?!]$/.test(prev.word);
      if (crosses || cur.length >= 6 || gap > (sk ? 0.2 : 0.45) || punct || strong) flush();
    }
    if (!cur.length) first = i;
    cur.push(w);
  });
  flush();
  return out;
}

export const Captions: React.FC<{
  words: Word[];
  recitationStart?: number;  // > 0 when a spoken hook comes before the chant
  recitationEnd?: number;
  keywords?: { hot?: string[]; cool?: string[] };
}> = ({ words, recitationStart = 0, recitationEnd = 0, keywords }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const hotSet = new Set((keywords?.hot ?? DEFAULT_HOT).map(norm));
  const coolSet = new Set((keywords?.cool ?? DEFAULT_COOL).map(norm));

  const ph = phrases(words, recitationStart, recitationEnd).find((p) => t >= p.start - 0.12 && t < p.end + 0.3);
  if (!ph) return null;
  const appear = Math.min(1, (t - (ph.start - 0.12)) / 0.12);

  return (
    <div
      style={{
        position: "absolute",
        bottom: 280,             // above the Reels/Shorts caption + buttons overlay
        left: 36,
        right: 36,
        background: "rgba(10,4,22,0.82)",
        borderRadius: 14,
        padding: "18px 22px",
        textAlign: "center",
        fontFamily: "Georgia, serif",
        fontWeight: 700,
        fontStyle: ph.sanskrit ? "italic" : "normal",
        fontSize: ph.sanskrit ? 32 : 30,
        lineHeight: 1.25,
        color: "#f5ecd4",
        boxShadow: "0 4px 24px rgba(0,0,0,.6)",
        border: `1px solid ${ph.sanskrit ? "rgba(242,140,40,.45)" : "rgba(255,213,74,.15)"}`,
        opacity: appear,
        transform: `translateY(${(1 - appear) * 8}px)`,
      }}
    >
      {ph.words.map((w, i) => {
        const active = t >= w.start && t < w.end + 0.15;
        const already = t >= w.end;
        const upcoming = t < w.start;
        const key = norm(w.word);
        const hot = !ph.sanskrit && hotSet.has(key);
        const cool = !ph.sanskrit && coolSet.has(key);
        const color = ph.sanskrit
          ? active || already ? "#f28c28" : "rgba(242,140,40,0.45)"
          : hot
          ? "#ffd54a"
          : cool
          ? "#9ac8ff"
          : already
          ? "#f5ecd4"
          : upcoming
          ? "rgba(245,236,212,0.45)"
          : "#ffffff";
        const glow = active
          ? hot || ph.sanskrit
            ? "0 0 14px rgba(255,190,74,.7)"
            : cool
            ? "0 0 14px rgba(154,200,255,.6)"
            : "0 0 10px rgba(255,255,255,.4)"
          : "none";
        return (
          <span
            key={ph.first + i}
            style={{
              display: "inline-block",
              margin: ph.sanskrit ? "0 12px" : "0 6px",
              color,
              textShadow: glow,
              transform: `scale(${active ? 1.08 : 1})`,
            }}
          >
            {w.word}
          </span>
        );
      })}
    </div>
  );
};
