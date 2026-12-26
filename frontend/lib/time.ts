const NY = "America/New_York";

export const when = (iso: string) =>
  new Intl.DateTimeFormat("en-US", { timeZone: NY, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(iso));

export const ago = (iso: string) => {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? "" : "s"} ago`;
  return when(iso);
};

/** Parts of an instant as shown on a New York clock, for prefilling date and time inputs. */
export function nyParts(iso: string): { date: string; time: string } {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { timeZone: NY, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
      .formatToParts(new Date(iso))
      .map((x) => [x.type, x.value]),
  );
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
}

/** The instant when New York clocks read `date` `time`, whatever the visitor's own time zone. */
export function fromNy(date: string, time: string): string {
  let guess = new Date(`${date}T${time}:00Z`).getTime();
  const target = guess;
  for (let i = 0; i < 2; i++) {
    const shown = nyParts(new Date(guess).toISOString());
    guess += target - new Date(`${shown.date}T${shown.time}:00Z`).getTime();
  }
  return new Date(guess).toISOString();
}
