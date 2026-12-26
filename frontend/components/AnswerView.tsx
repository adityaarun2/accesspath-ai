"use client";

import { useState } from "react";
import { ago } from "@/lib/time";
import type { Answer, Claim, Notice, Status } from "@/lib/types";
import { CampusMap } from "./CampusMap";
import { PlanForm } from "./PlanForm";

/** Each status has its own shape and words, so colour is never the only signal. */
const MARK: Record<Status, { tone: string; shape: React.ReactNode }> = {
  "Documented access": { tone: "text-accent-deep", shape: <path d="M4 10.5 8.2 15 16 5.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" /> },
  "Alternative documented": { tone: "text-warn", shape: <path d="M4 16V9a3 3 0 0 1 3-3h9m-3.5-3.5L16 6l-3.5 3.5" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /> },
  "Reported disruption": { tone: "text-stop", shape: <path d="M5 5l10 10M15 5 5 15" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" /> },
  "Verification needed": { tone: "text-warn", shape: <path d="M10 4.5v7M10 15.2v.3" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" /> },
  "Information unavailable": { tone: "text-muted", shape: <path d="M4.5 10h11" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" /> },
};

function Claims({ items, sources }: { items: Claim[]; sources: Notice[] }) {
  return (
    <ul className="mt-3 space-y-3">
      {items.map((c) => (
        <li key={c.text} className="max-w-2xl">
          {c.text}
          {c.evidence.map((id) => {
            const n = sources.findIndex((s) => s.id === id) + 1;
            return n ? (
              <a key={id} href={`#source-${n}`} className="ml-1 inline-block min-w-6 rounded text-center text-sm font-bold text-accent-deep underline underline-offset-2">
                <span className="sr-only">Source </span>
                {n}
              </a>
            ) : null;
          })}
        </li>
      ))}
    </ul>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="font-display text-[1.7rem] leading-tight">{title}</h2>
      {children}
    </section>
  );
}

type Props = { answer: Answer; demo: boolean; heading: React.RefObject<HTMLHeadingElement | null>; onAsk: (q: string) => void };

export function AnswerView({ answer: a, demo, heading, onAsk }: Props) {
  const [follow, setFollow] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const mark = MARK[a.status];
  const route = a.route?.found ? a.route : null;
  const monitor = a.actions.find((x) => x.kind === "monitor");
  const link = a.actions.find((x) => x.kind === "link");
  const draftAsk = a.actions.find((x) => x.kind === "ask" && x.value);

  const followUp = (
    <form
      className="mt-12 max-w-2xl border-t border-line pt-8"
      onSubmit={(e) => {
        e.preventDefault();
        if (follow.trim()) onAsk(follow);
      }}
    >
      <label htmlFor="follow" className="label">
        {a.clarification ? "Your answer" : "Ask a follow-up"}
      </label>
      <div className="flex flex-col gap-3 sm:flex-row">
        <input id="follow" className="field" value={follow} onChange={(e) => setFollow(e.target.value)} placeholder={a.clarification ? "Butler Library, tomorrow at noon" : "What about Friday at 2 PM?"} />
        <button className="btn shrink-0">{a.clarification ? "Continue" : "Ask"}</button>
      </div>
    </form>
  );

  return (
    <article className="mt-8">
      {demo && (
        <p className="mb-6 max-w-2xl rounded-lg bg-[#fbeedd] px-4 py-3 text-[#5f3600]">
          <strong>Example only.</strong> The notices behind this answer are invented. Nothing here describes real conditions.
        </p>
      )}
      <p className={`flex items-center gap-2 font-bold ${mark.tone}`}>
        <svg viewBox="0 0 20 20" className="size-5" aria-hidden="true">
          {mark.shape}
        </svg>
        {a.status}
      </p>
      <h1 ref={heading} tabIndex={-1} className="mt-2 max-w-3xl font-display text-[2.6rem] leading-[1.06] outline-none sm:text-6xl">
        {a.headline}
      </h1>
      {a.clarification && <p className="mt-4 max-w-2xl text-lg">{a.clarification}</p>}
      {a.clarification && followUp}

      {!a.clarification && (
        <>
          <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
            {monitor && a.request && !demo && !saved && (
              <button className="btn" aria-expanded={saving} onClick={() => setSaving(!saving)}>
                {monitor.label}
              </button>
            )}
            {a.draft && (
              <a className="btn-quiet" href="#draft">
                Review the draft message
              </a>
            )}
            {!a.draft && draftAsk && (
              <button className="btn-quiet" onClick={() => onAsk(draftAsk.value)}>
                {draftAsk.label}
              </button>
            )}
            {link && (
              <a className="btn-quiet" href={link.value} target="_blank" rel="noreferrer">
                {link.label}
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
          </div>
          <div role="status">
            {saved && (
              <p className="mt-5 font-semibold text-accent-deep">
                Saved to My plans. We’ll check it again whenever this site is open.
              </p>
            )}
          </div>
          {saving && a.request && (
            <PlanForm
              request={a.request}
              onDone={(ok) => {
                setSaving(false);
                setSaved(ok);
              }}
            />
          )}

          <div className={route ? "gap-x-14 lg:grid lg:grid-cols-[minmax(0,1fr)_20rem]" : ""}>
            <div>
              {a.checklist ? (
                <Section title="Your venue checklist">
                  {Object.entries(a.checklist).map(([name, items]) => (
                    <div key={name} className="mt-6">
                      <h3 className="font-bold">{name}</h3>
                      <Claims items={items} sources={a.sources} />
                    </div>
                  ))}
                </Section>
              ) : (
                <>
                  {a.happening.length > 0 && (
                    <Section title="What is happening">
                      <Claims items={a.happening} sources={a.sources} />
                    </Section>
                  )}
                  {a.effect.length > 0 && (
                    <Section title={a.happening.length ? "How it affects you" : "Good to know"}>
                      <Claims items={a.effect} sources={a.sources} />
                    </Section>
                  )}
                  {a.options.length > 0 && (
                    <Section title="What you can do">
                      <Claims items={a.options} sources={a.sources} />
                    </Section>
                  )}
                  {a.access.length > 0 && (
                    <Section title="Getting there and getting in">
                      <Claims items={a.access} sources={a.sources} />
                    </Section>
                  )}
                </>
              )}
            </div>
            {route && (
              <section className="mt-10">
                <h2 className="font-display text-[1.7rem] leading-tight">The mapped path</h2>
                <CampusMap line={route.line} destination={route.destination} className="mt-3 max-h-80 w-full rounded-lg border border-line bg-white" />
                <ol className="mt-4 list-decimal space-y-1.5 pl-5">
                  {route.steps.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ol>
                <p className="mt-3 text-sm text-muted">Drawn from volunteer map data. Distances are approximate, and nobody at Columbia has checked this path.</p>
              </section>
            )}
          </div>

          {a.draft && (
            <section id="draft" className="mt-10 max-w-2xl">
              <h2 className="font-display text-[1.7rem] leading-tight">Draft message</h2>
              <p className="mt-2 text-muted">Nothing has been sent. Edit it, then send it from your own email.</p>
              <pre className="mt-3 rounded-lg border border-line bg-white p-4 font-sans whitespace-pre-wrap">{a.draft}</pre>
              <div className="mt-3 flex flex-col gap-3 sm:flex-row">
                <button
                  className="btn-quiet"
                  onClick={async () => {
                    await navigator.clipboard.writeText(a.draft!);
                    setCopied(true);
                  }}
                >
                  {copied ? "Copied" : "Copy message"}
                </button>
                <a className="btn-quiet" href={mailto(a.draft)}>
                  Open in my email app
                </a>
              </div>
            </section>
          )}

          <Section title="Sources">
            <p className="mt-2 text-muted">{demo ? "Invented notices, combined with the real campus map." : a.checked ? `Live sources last checked ${ago(a.checked)}.` : "Live sources could not be checked."}</p>
            <ol className="mt-4 max-w-2xl space-y-4">
              {a.sources.map((s, i) => (
                <li key={s.id} id={`source-${i + 1}`} className="flex gap-3 target:bg-mist">
                  <span className="font-bold text-accent-deep">{i + 1}</span>
                  <span>
                    {s.url ? (
                      <a className="link" href={s.url} target="_blank" rel="noreferrer">
                        {s.title}
                        <span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    ) : (
                      <strong>{s.title}</strong>
                    )}
                    <span className="block text-sm text-muted">{provenance(s)}</span>
                  </span>
                </li>
              ))}
            </ol>
          </Section>
          <details className="mt-8 max-w-2xl">
            <summary className="link inline-flex min-h-11 items-center">How we checked this</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-muted">
              {a.activity.map((x, i) => (
                <li key={i}>
                  {x.summary}
                  {!x.ok && " (did not complete)"}
                </li>
              ))}
            </ul>
          </details>
          {followUp}
        </>
      )}
    </article>
  );
}

function provenance(s: Notice): string {
  const kind = { live: s.source, curated: `${s.source}, copied by hand and not re-checked`, user: "The text you pasted, not verified", synthetic: s.source }[s.origin];
  const published = s.published && s.origin !== "user" ? `Published ${new Date(s.published).toLocaleDateString("en-US", { month: "long", year: "numeric" })}` : null;
  return [kind, published].filter(Boolean).join(". ");
}

function mailto(draft: string): string {
  const [first, ...rest] = draft.split("\n");
  return `mailto:?subject=${encodeURIComponent(first.replace("Subject: ", ""))}&body=${encodeURIComponent(rest.join("\n").trim())}`;
}
