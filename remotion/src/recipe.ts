// Recipe = per-verse data that drives the renderer.
// Any new verse ships as a JSON of this shape; no component code changes.
//
// scenes[] runs in order; each entry carries its own timing window + per-type props.
// New scene types get a new entry in the SceneType union + a matching component
// in GitaShort.tsx. No channel of thought touches the specific-verse content.

export type Chip = { label: string; tint: "gold" | "cream" | "hot" | "cool" | "maroon"; };

export type TitleProps = {
  book_chip: string;           // "BHAGAVAD GITA · 1.1"
  deva: string[];              // ["धर्मक्षेत्रे", "कुरुक्षेत्रे समवेता युयुत्सवः", ...]
  latin: string;               // "Bhagavad Gita 1.1"
};

export type HookProps = {
  eyebrow: string;             // "HIDDEN IN"
  headline: string;            // "ONE WORD"
  chip: string;                // "A HIDDEN CONFESSION"
};

export type ArmiesProps = {
  left_army: string;           // svg filename stem — "army_kaurava"
  right_army: string;
  keyword: string;             // "KURUKSHETRA"
  background: string;          // "bg_battlefield_dusk"
};

export type DialogueProps = {
  left:  { char: string; pose: PoseKey; label?: string; chip_tint?: Chip["tint"] };
  right: { char: string; pose: PoseKey; label?: string; chip_tint?: Chip["tint"]; icon?: string };
  background: string;          // "bg_palace"
};

export type VersePlaqueProps = {
  deva: string[];
  latin: string;
  highlighted_words?: string[];// bold these Sanskrit words
  caption?: string;            // "HE ASKS"
};

export type EmphasisProps = {
  big_text: string;            // "MY SONS"
  sub_text?: string;           // "AND THE SONS OF PANDU"
  halo_color?: "gold" | "hot" | "cool";
};

export type ReflectionProps = {
  glyph_svg: string;           // "inverted_tree" | "lotus"
  left:  { char: string; pose: PoseKey };
  right: { char: string; pose: PoseKey };
  dividing_line?: boolean;
};

export type SpotlightProps = {
  char: string;                // one character, large and centred — "dhritarashtra"
  pose: PoseKey;
  background?: string;         // dimmed behind a soft spotlight — "bg_palace"
  eyebrow?: string;            // small line above — "HIS QUESTION"
  headline: string;            // "WHAT DID THEY DO?"
  glow?: "gold" | "hot" | "cool";
};

export type OutroProps = {
  left_char: string;           // "krishna"
  right_char: string;          // "arjuna"
  halo_svg?: string;           // "lotus" (default)
  headline: string;            // "ONE WORD."
  chips: string[];             // ["700 VERSES BEGIN HERE", "BHAGAVAD GITA · CH 1"]
};

// "Guess the word" quiz card. Two recipe scenes make one quiz: the ask (options + a 3-2-1
// countdown over the scene's last `countdown` seconds, timed to a {pause} in the voice-over)
// and the reveal (same props + reveal: true lights the answer). Options may carry a character
// thumbnail ({label, char}) for an A/B comment-quiz ending.
export type QuizOption = string | { label: string; char?: string };
export type QuizProps = {
  eyebrow?: string;            // "GUESS THE WORD"
  char?: string;               // character pictured above the question (when no word) — "duryodhana"
  word?: string;               // "मामकाः" — big Sanskrit word on a parchment card
  latin?: string;              // "māmakāḥ"
  question: string;            // "WHAT DOES IT MEAN?"
  options: QuizOption[];       // ["A · OURS", "B · MINE", "C · ENEMIES"]
  answer?: number;             // index of the correct option (used when reveal)
  reveal?: boolean;
  countdown?: number;          // seconds; ticks are added by bin/mix-audio.py
  caption?: string;            // shown under the options on reveal — "MINE — NOT OURS"
  chips?: string[];            // call-to-action chips — ["COMMENT A OR B", "NEXT · VERSE 1.2"]
};

export type AiVideoProps = {
  clip_src?: string;           // "<episode>/clips/scene_00.mp4" (in public/)
  clip_duration_sec?: number;  // actual clip length in seconds (for smooth playbackRate stretch)
  image?: string;              // original keyframe path (e.g. style/<ch>/images/...)
  image_public?: string;       // staged public/ path for Remotion <Img> fallback
  image_prompt?: string;
  prompt?: string;
  motion_prompt?: string;
  chip?: string;               // top pill badge, e.g. "THE SECRET OF SINDOOR"
  ambient_volume?: number;     // 0 (muted, default) .. 1
  ken_burns?: boolean;         // subtle zoom push-in (default true)
};

export type AiVideoScene = {
  id?: string;
  type: "ai_video";
  from?: number;
  to?: number;
  duration_sec?: number;
  cue?: string;
  chip?: string;
  image?: string;
  image_public?: string;
  image_prompt?: string;
  prompt?: string;
  motion_prompt?: string;
  clip_src?: string;
  clip_duration_sec?: number;
  seed?: number;
  ambient_volume?: number;
  ken_burns?: boolean;
  ltx_params?: Record<string, unknown>;
  props?: AiVideoProps;
};

export type PoseKey =
  | "idle"
  | "sanjaya_reporting"
  | "dhrit_grieving"
  | "dhrit_listening";

export type Scene =
  | { type: "title";       from: number; to: number; props: TitleProps }
  | { type: "hook";        from: number; to: number; props: HookProps }
  | { type: "two_armies";  from: number; to: number; props: ArmiesProps }
  | { type: "dialogue";    from: number; to: number; props: DialogueProps }
  | { type: "verse_plaque";from: number; to: number; props: VersePlaqueProps }
  | { type: "emphasis";    from: number; to: number; props: EmphasisProps }
  | { type: "reflection";  from: number; to: number; props: ReflectionProps }
  | { type: "spotlight";   from: number; to: number; props: SpotlightProps }
  | { type: "quiz";        from: number; to: number; props: QuizProps }
  | { type: "outro";       from: number; to: number; props: OutroProps }
  | AiVideoScene;

export type Recipe = {
  verse_id?: string;           // "bg-01-01" (legacy Gita)
  episode_id?: string;         // "hanuman-sindoor" (generic)
  channel?: string;            // "gita" | "mythology" | ...
  channel_bug?: string;        // "G"
  audio?: string;              // "voice.wav" (in public/)
  timings?: string;            // "timings.json" (in public/)
  aspect_ratio?: string;
  width?: number;
  height?: number;
  fps?: number;
  note?: string;
  scenes: Scene[];
  backdrop?: string;           // "sunburst" | "mandala" | "starfield" | "off"; omit = auto-pick by verse number
  // Filled by bin/mix-audio.py from the voice: where the chanted verse is and each pada's span,
  // so the title plaque can light the pada being chanted and captions can style Sanskrit.
  recitation?: { start?: number; end: number; lines: [number, number][] };  // start > 0: chant follows a spoken hook
  caption_keywords?: { hot?: string[]; cool?: string[] };
};
