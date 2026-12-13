import { Composition } from "remotion";
import { Episode } from "./Episode";
import { SubscribeCTA } from "./SubscribeCTA";
import { NextTeaser } from "./NextTeaser";
import type { Recipe } from "./recipe";

const FPS = 30;

type Timings = {
  duration: number;
  words: { word: string; start: number; end: number }[];
};

type EpisodeInputProps = {
  recipe: Recipe;
  timings: Timings;
  audioSrc: string;
};

const DEFAULT_RECIPE: Recipe = {
  episode_id: "sample",
  channel: "default",
  scenes: [
    {
      type: "hook",
      from: 0,
      to: 3,
      props: { eyebrow: "COSMOS STUDIO", headline: "PREVIEW", chip: "RECIPE DRIVEN" },
    },
  ],
};

const DEFAULT_TIMINGS: Timings = { duration: 3, words: [] };

export const Root = () => (
  <>
    <Composition
      id="Episode"
      component={Episode}
      durationInFrames={105}
      calculateMetadata={({ props }) => {
        const p = props as EpisodeInputProps;
        const dur = p.timings?.duration ?? 3;
        return { durationInFrames: Math.max(45, Math.ceil(dur * FPS) + 15) };
      }}
      fps={FPS}
      width={720}
      height={1280}
      defaultProps={{
        recipe: DEFAULT_RECIPE,
        timings: DEFAULT_TIMINGS,
        audioSrc: "",
      }}
    />
    <Composition
      id="SubscribeCTA"
      component={SubscribeCTA}
      durationInFrames={180}
      fps={FPS}
      width={720}
      height={1280}
    />
    <Composition
      id="NextTeaser"
      component={NextTeaser}
      durationInFrames={300}
      // props.seconds (set by render-verse from the teaser voice) sizes the card; else 10 s
      calculateMetadata={({ props }) => ({
        durationInFrames: Math.round(((props as { seconds?: number }).seconds ?? 10) * FPS),
      })}
      fps={FPS}
      width={720}
      height={1280}
      defaultProps={{
        platform: "yt" as const,
        nextLabel: "NEXT EPISODE",
        headline: "The next episode hook goes here.",
        characterSrc: "svg/arjuna.svg",
      }}
    />
  </>
);
