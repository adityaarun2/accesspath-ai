"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { monitor, useSaved } from "@/lib/store";

const NAV = [
  ["/plans/", "My plans"],
  ["/settings/", "Accessibility settings"],
  ["/about/", "About"],
] as const;

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { alerts, read } = useSaved();
  const unread = alerts.filter((a) => !read.includes(a.id)).length;
  useEffect(monitor, []);

  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col px-5 sm:px-8">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-10 focus:bg-white focus:p-3">
        Skip to main content
      </a>
      <header className="flex flex-wrap items-center justify-between gap-x-8 gap-y-1 py-4 sm:py-6">
        {/* A plain link: returning home always starts a new check. */}
        <Link href="/" className="flex min-h-11 items-center gap-2.5 text-lg font-bold" onClick={() => window.dispatchEvent(new Event("accesspath:new"))}>
          <svg viewBox="0 0 32 32" className="size-7 text-accent" aria-hidden="true">
            <path d="M5 25h8l6-18h8" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
            <circle cx="5" cy="25" r="3.4" fill="currentColor" />
            <circle cx="27" cy="7" r="3.4" fill="currentColor" />
          </svg>
          AccessPath
        </Link>
        <nav aria-label="Main">
          <ul className="-mx-2 flex flex-wrap">
            {NAV.map(([href, name]) => (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={path === href ? "page" : undefined}
                  className="flex min-h-11 items-center px-2 text-[0.95rem] font-medium text-muted underline-offset-8 hover:text-ink aria-[current=page]:text-ink aria-[current=page]:underline sm:px-3"
                >
                  {name === "Accessibility settings" ? (
                    <>
                      <span className="sr-only sm:not-sr-only">Accessibility&nbsp;</span>
                      <span className="capitalize sm:normal-case">settings</span>
                    </>
                  ) : (
                    name
                  )}
                  {href === "/plans/" && unread > 0 && (
                    <span className="ml-1.5 rounded-full bg-stop px-2 text-sm font-bold text-white">
                      {unread}
                      <span className="sr-only"> new {unread === 1 ? "alert" : "alerts"}</span>
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main id="main" tabIndex={-1} className="flex-1 pb-20 outline-none">
        {children}
      </main>
      <p role="status" className="sr-only">
        {unread > 0 ? `${unread} new ${unread === 1 ? "alert" : "alerts"} in My plans` : ""}
      </p>
      <footer className="border-t border-line py-6 text-sm text-muted">
        Independent project, not affiliated with Columbia University or the MTA. Map data ©{" "}
        <a className="underline" href="https://www.openstreetmap.org/copyright">
          OpenStreetMap contributors
        </a>
        .
      </footer>
    </div>
  );
}
