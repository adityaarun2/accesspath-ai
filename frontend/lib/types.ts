export type Notice = {
  id: string;
  source: string;
  url: string;
  title: string;
  text: string;
  origin: "live" | "curated" | "user" | "synthetic";
  published: string | null;
  retrieved: string | null;
};
export type Claim = { text: string; kind: "fact" | "recommendation" | "limitation"; evidence: string[] };
export type Route = {
  found: boolean;
  origin: string;
  destination: string;
  distance_m: number | null;
  steps: string[];
  line: [number, number][];
};
export type Prefs = {
  step_free: boolean;
  avoid_elevators: boolean;
  max_walk_m: number | null;
};
export type Request = {
  text: string;
  places: string[];
  window: { start: string; end: string; assumed: boolean } | null;
  recurrence: "weekly" | null;
  label: string;
};
export type Status =
  | "Documented access"
  | "Reported disruption"
  | "Alternative documented"
  | "Verification needed"
  | "Information unavailable";
export type Answer = {
  status: Status;
  headline: string;
  happening: Claim[];
  effect: Claim[];
  access: Claim[];
  options: Claim[];
  checklist: Record<string, Claim[]> | null;
  clarification: string | null;
  draft: string | null;
  route: Route | null;
  actions: { kind: "monitor" | "contact" | "draft" | "link" | "ask"; label: string; value: string }[];
  sources: Notice[];
  activity: { tool: string; ok: boolean; summary: string }[];
  checked: string | null;
  request: Request | null;
};
export type Source = {
  id: string;
  name: string;
  url: string;
  status: "ok" | "stale" | "failed" | "not_connected";
  retrieved: string | null;
  detail: string | null;
};
export type Place = { id: string; name: string; kind: "building" | "station" };
export type Plan = {
  id: string;
  label: string;
  place: string;
  start: string;
  minutes: number;
  weekly: boolean;
  until: string | null;
  prefs: Prefs;
  paused: boolean;
  seen: string[];
};
export type Alert = {
  id: string;
  plan_id: string;
  kind: "disruption" | "update";
  title: string;
  detail: string;
  created: string;
  url: string;
};
export type CalendarEvent = {
  title: string;
  location: string;
  place: string | null;
  start: string;
  minutes: number;
  weekly: boolean;
  until: string | null;
};
