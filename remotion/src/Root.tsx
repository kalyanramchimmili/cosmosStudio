import { Composition, staticFile } from "remotion";
import { GitaShort } from "./GitaShort";
import { SubscribeCTA } from "./SubscribeCTA";
import { NextTeaser } from "./NextTeaser";
import type { Recipe } from "./recipe";

// One import block per verse. New verse = drop files, add a block here.
import recipe0101  from "../public/recipes/bg-01-01.json";
import timings0101 from "../public/bg-01-01/timings.json";
import recipe0102  from "../public/recipes/bg-01-02.json";
import timings0102 from "../public/bg-01-02/timings.json";

import recipe0103  from "../public/recipes/bg-01-03.json";
import timings0103 from "../public/bg-01-03/timings.json";
import recipe010406  from "../public/recipes/bg-01-04-06.json";
import timings010406 from "../public/bg-01-04-06/timings.json";
import recipe0107  from "../public/recipes/bg-01-07.json";
import timings0107 from "../public/bg-01-07/timings.json";
import recipe0108  from "../public/recipes/bg-01-08.json";
import timings0108 from "../public/bg-01-08/timings.json";
import recipe0109  from "../public/recipes/bg-01-09.json";
import timings0109 from "../public/bg-01-09/timings.json";
import recipe0110  from "../public/recipes/bg-01-10.json";
import timings0110 from "../public/bg-01-10/timings.json";
import recipe0103combo  from "../public/recipes/bg-01-03-combo.json";
import timings0103combo from "../public/bg-01-03-combo/timings.json";
import recipe0103story  from "../public/recipes/bg-01-03-story.json";
import timings0103story from "../public/bg-01-03-story/timings.json";
import recipe0102hookfirst  from "../public/recipes/bg-01-02-hookfirst.json";
import timings0102hookfirst from "../public/bg-01-02-hookfirst/timings.json";
import recipe0101hook  from "../public/recipes/bg-01-01-hook.json";
import timings0101hook from "../public/bg-01-01-hook/timings.json";
import recipe0101quiz  from "../public/recipes/bg-01-01-quiz.json";
import timings0101quiz from "../public/bg-01-01-quiz/timings.json";
const FPS = 30;

type Entry = {
  id: string;
  recipe: Recipe;
  timings: { duration: number; words: { word: string; start: number; end: number }[] };
  audio: string;
};

const verses: Entry[] = [
  { id: "Bg0101", recipe: recipe0101 as unknown as Recipe, timings: timings0101, audio: "bg-01-01/voice.wav" },
  { id: "Bg0102", recipe: recipe0102 as unknown as Recipe, timings: timings0102, audio: "bg-01-02/voice.wav" },
  { id: "Bg0103", recipe: recipe0103 as unknown as Recipe, timings: timings0103, audio: "bg-01-03/voice.wav" },

  { id: "Bg010406", recipe: recipe010406 as unknown as Recipe, timings: timings010406, audio: "bg-01-04-06/voice.wav" },

  { id: "Bg0107", recipe: recipe0107 as unknown as Recipe, timings: timings0107, audio: "bg-01-07/voice.wav" },
  { id: "Bg0101quiz", recipe: recipe0101quiz as unknown as Recipe, timings: timings0101quiz, audio: "bg-01-01-quiz/voice.wav" },

  { id: "Bg0101hook", recipe: recipe0101hook as unknown as Recipe, timings: timings0101hook, audio: "bg-01-01-hook/voice.wav" },

  { id: "Bg0102hookfirst", recipe: recipe0102hookfirst as unknown as Recipe, timings: timings0102hookfirst, audio: "bg-01-02-hookfirst/voice.wav" },

  { id: "Bg0103story", recipe: recipe0103story as unknown as Recipe, timings: timings0103story, audio: "bg-01-03-story/voice.wav" },

  { id: "Bg0103combo", recipe: recipe0103combo as unknown as Recipe, timings: timings0103combo, audio: "bg-01-03-combo/voice.wav" },

  { id: "Bg0108", recipe: recipe0108 as unknown as Recipe, timings: timings0108, audio: "bg-01-08/voice.wav" },

  { id: "Bg0109", recipe: recipe0109 as unknown as Recipe, timings: timings0109, audio: "bg-01-09/voice.wav" },

  { id: "Bg0110", recipe: recipe0110 as unknown as Recipe, timings: timings0110, audio: "bg-01-10/voice.wav" },

];

export const Root = () => (
  <>
    {verses.map((v) => (
      <Composition
        key={v.id}
        id={v.id}
        component={GitaShort}
        durationInFrames={Math.ceil(v.timings.duration * FPS) + 15}
        fps={FPS}
        width={720}
        height={1280}
        defaultProps={{
          recipe: v.recipe,
          timings: v.timings,
          audioSrc: staticFile(v.audio),
        }}
      />
    ))}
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
        nextLabel: "VERSE 1.X",
        headline: "The next verse hook goes here.",
        characterSrc: "svg/arjuna.svg",
      }}
    />
  </>
);
