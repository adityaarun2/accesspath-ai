"use client";

import { useEffect, useRef, useState } from "react";
import { ask, FriendlyError, start, useEngine } from "@/lib/engine";
import { useSaved } from "@/lib/store";
import type { Answer } from "@/lib/types";
import { AnswerView } from "./AnswerView";
import { CampusMap } from "./CampusMap";

const STARTERS = [
  ["Check a building", "Is there step-free access to Butler Library today?"],
  ["Plan a visit", "I have a class in Dodge Hall tomorrow at 10 AM. I need step-free access."],
  ["Check a station", "Are the elevators working at 125 St station on the A train tomorrow at 9 AM?"],
  ["Check an event", "I am organizing an event for 100 students in Low Library next Friday at 6 PM. Check the venue."],
] as const;
const EXAMPLE = "I use a wheelchair and have a class in Low Library tomorrow at 5 PM";

type View = { question: string; demo: boolean; answer?: Answer; error?: string };

export function Checker() {
  const [text, setText] = useState("");
  const [empty, setEmpty] = useState(false);
  const [view, setView] = useState<View | null>(null);
  const [busy, setBusy] = useState(false);
  const { prefs } = useSaved();
  const engine = useEngine();
  const input = useRef<HTMLTextAreaElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const run = useRef(0);

  useEffect(() => {
    const reset = () => {
      run.current++;
      setView(null);
      setBusy(false);
      setText("");
    };
    window.addEventListener("accesspath:new", reset);
    return () => window.removeEventListener("accesspath:new", reset);
  }, []);

  useEffect(() => {
    if (view && !busy) heading.current?.focus({ preventScroll: true });
    if (view) window.scrollTo({ top: 0 });
  }, [view, busy]);

  async function submit(question: string, demo = false) {
    const q = question.trim();
    if (!q) {
      setEmpty(true);
      input.current?.focus();
      return;
    }
    const mine = ++run.current;
    const previous = view?.answer?.request ?? null;
    setEmpty(false);
    setBusy(true);
    setView({ question: q, demo });
    let next: View;
    try {
      next = { question: q, demo, answer: await ask(q, prefs, demo === view?.demo ? previous : null, demo) };
    } catch (e) {
      next = { question: q, demo, error: e instanceof FriendlyError ? e.message : navigator.onLine ? "Something went wrong on our side." : "You appear to be offline." };
    }
    if (mine !== run.current) return;
    setView(next);
    setBusy(false);
    setText("");
  }

  if (view) {
    return (
      <div className="pt-4 sm:pt-8">
        <p className="max-w-2xl border-l-2 border-line pl-4 text-muted">
          <span className="sr-only">You asked: </span>
          {view.question.length > 320 ? view.question.slice(0, 317) + "…" : view.question}
        </p>
        <p role="status" className={busy ? "mt-10 font-display text-3xl" : "sr-only"}>
          {busy ? (engine.phase === "ready" ? "Checking…" : `${engine.progress}…`) : "Your result is ready."}
        </p>
        {busy && engine.phase === "starting" && (
          <p className="mt-2 text-muted">The first check takes a few seconds. It runs on your device, so your plans stay with you.</p>
        )}
        {!busy && view.error && (
          <section className="mt-10 max-w-2xl">
            <h1 ref={heading} tabIndex={-1} className="font-display text-4xl outline-none">
              We couldn’t check that
            </h1>
            <p className="mt-3">{view.error} Your plan has not been checked, so please confirm access another way before you go.</p>
            <button className="btn mt-6" onClick={() => { start(); submit(view.question, view.demo); }}>
              Try again
            </button>
          </section>
        )}
        {!busy && view.answer && (
          <AnswerView key={run.current} answer={view.answer} demo={view.demo} heading={heading} onAsk={(q) => submit(q, view.demo)} />
        )}
      </div>
    );
  }

  return (
    <div className="grid items-start gap-x-12 pt-6 sm:pt-12 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
      <div>
        <h1 className="font-display text-[2.9rem] leading-[1.02] sm:text-7xl">Where do you need to be?</h1>
        <p className="mt-4 max-w-xl text-lg text-muted">
          Check step-free access, find outages and plan your visit. We cover Columbia’s Morningside campus and the New York City subway.
        </p>
        <form
          className="mt-8 max-w-2xl"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            submit(text);
          }}
        >
          <label htmlFor="plan" className="label">
            Tell us your plan
          </label>
          <textarea
            id="plan"
            ref={input}
            rows={3}
            maxLength={4000}
            value={text}
            aria-invalid={empty}
            aria-describedby={empty ? "plan-error" : "plan-hint"}
            placeholder="I have a class in Dodge Hall tomorrow at 10 AM…"
            className="field resize-y py-3 text-lg leading-relaxed placeholder:text-[#66756d]"
            onChange={(e) => {
              setText(e.target.value);
              setEmpty(false);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit(text);
            }}
          />
          {empty && (
            <p id="plan-error" role="alert" className="mt-2 font-semibold text-stop">
              Type a building or station first, for example “Butler Library tomorrow at noon”.
            </p>
          )}
          <p id="plan-hint" className="mt-2 text-sm text-muted">
            Got an access notice by email? Paste it in and we’ll work out if it affects you.
          </p>
          <button className="btn mt-4 w-full text-lg sm:w-auto">Check my journey</button>
        </form>
        <h2 className="mt-10 font-semibold">Or start with</h2>
        <ul className="mt-1 flex flex-wrap gap-x-7">
          {STARTERS.map(([name, sample]) => (
            <li key={name}>
              <button
                className="link min-h-11"
                onClick={() => {
                  setText(sample);
                  setEmpty(false);
                  input.current?.focus();
                }}
              >
                {name}
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-6 text-muted">
          Just looking?{" "}
          <button className="link min-h-11" onClick={() => submit(EXAMPLE, true)}>
            See an example with invented notices
          </button>
        </p>
      </div>
      <CampusMap className="mx-auto mt-10 w-full max-w-md lg:-mt-10 lg:max-w-none" />
    </div>
  );
}
