import type { Metadata } from "next";
import { SourceList } from "@/components/SourceList";

export const metadata: Metadata = { title: "About" };

export default function Page() {
  return (
    <div className="max-w-2xl pt-6">
      <h1 className="font-display text-5xl">Accessibility, planned ahead</h1>
      <p className="mt-4 text-lg">
        An elevator outage can end a trip before it starts, and the news about it is spread across notices, maps and feeds. AccessPath reads what it can, works out whether it touches your plan, and shows you where each fact came from.
      </p>
      <h2 className="mt-10 font-display text-3xl">What we check</h2>
      <SourceList />
      <h2 className="mt-10 font-display text-3xl">What we can’t tell you</h2>
      <ul className="mt-3 list-disc space-y-2 pl-5">
        <li>That a place is accessible. No reported problem is not the same as no problem, so confirm before you travel.</li>
        <li>What is on Columbia’s own alerts page right now. If you receive those alerts by email, paste one into the checker.</li>
        <li>Whether an entrance has a step, unless a source says so. Most campus doors are not described in map data.</li>
      </ul>
      <h2 className="mt-10 font-display text-3xl">How it works</h2>
      <p className="mt-3">
        Your question is turned into a place, a time and your access needs. The checker picks the tools it needs, compares notices by when they were published, finds a step-free path on the campus map, and drops any statement its sources don’t support. All of this runs in your browser. This site does not use a language model to answer you.
      </p>
      <p className="mt-6">
        <a className="link" href="https://github.com/adityaarun2/accesspath-ai">Read the code and the test results on GitHub</a>
      </p>
    </div>
  );
}
