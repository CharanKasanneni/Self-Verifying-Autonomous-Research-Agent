import { useEffect, useState } from "react";
import { own } from "./benchmarks";

/** Playful words that show while the agent works. Each step has its own set, so the word fits the work. */
export const THINKING_WORDS: Record<string, readonly string[]> = {
  start: ["Booping", "Percolating", "Noodling"],
  plan: ["Pondering", "Noodling", "Cogitating", "Scheming"],
  research: ["Spelunking", "Rummaging", "Reconnoitering", "Moseying", "Foraging"],
  gaps: ["Sleuthing", "Ruminating", "Snooping", "Mulling"],
  write: ["Marinating", "Concocting", "Simmering", "Brewing", "Flibbertigibbeting"],
  verify: ["Squinting", "Nitpicking", "Tinkering", "Finagling"],
  finalize: ["Polishing", "Garnishing"],
};

/** Time in milliseconds before the next word shows. */
export const WORD_MS = 2500;

/** The set of words for a step. An unknown step gets the start words. */
export function wordsFor(step: string | null): readonly string[] {
  return (step !== null && own(THINKING_WORDS, step)) || THINKING_WORDS.start;
}

interface ThinkingWordProps {
  /** The current agent step, or null before the first step event. */
  step: string | null;
}

/**
 * One changing word ("Pondering…") while the agent works. The word changes every WORD_MS and
 * starts again from the first word of the set when the step changes.
 * A screen reader does not read the word: the step list reads each step.
 */
export default function ThinkingWord({ step }: ThinkingWordProps) {
  const words = wordsFor(step);
  const [i, setI] = useState(0);

  useEffect(() => {
    if (words.length < 2) return;
    const id = window.setInterval(() => setI((n) => (n + 1) % words.length), WORD_MS);
    return () => window.clearInterval(id);
  }, [words]);

  const word = words[i % words.length];
  return (
    <p className="thinking" aria-hidden="true">
      <span key={word} className="thinking__word">
        {word}…
      </span>
    </p>
  );
}
