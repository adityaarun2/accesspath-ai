import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const fixture = (name: string) => readFileSync(path.join(__dirname, `../../tests/fixtures/${name}.json`), "utf8");
const live = !!process.env.SITE_URL;

/** Local runs use recorded feeds so results do not depend on today's outages. Live runs do not. */
async function mockFeeds(page: Page, mta = fixture("mta")) {
  const json = (body: string) => ({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body });
  await page.context().route(/nyct_ene\.json/, (r) => r.fulfill(json(mta)));
  await page.context().route(/i6b5-j7bu/, (r) => r.fulfill(json(fixture("streets"))));
  await page.context().route(/data\/snapshot\.json/, (r) => r.fulfill({ status: 404 }));
}
const outageNow = () => {
  const us = (d: Date) => d.toLocaleString("en-US", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).replace(",", "");
  const row = JSON.parse(fixture("mta"))[0];
  return JSON.stringify([{ ...row, isupcomingoutage: "N", outagedate: us(new Date(Date.now() - 864e5)), estimatedreturntoservice: us(new Date(Date.now() + 20 * 864e5)) }]);
};

test.beforeEach(async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => m.type() === "error" && !m.text().includes("404") && problems.push(m.text()));
  (page as Page & { problems?: string[] }).problems = problems;
  if (!live) await mockFeeds(page);
});
test.afterEach(async ({ page }) => {
  if (test.info().annotations.some((a) => a.type === "expects-errors")) return;
  expect((page as Page & { problems?: string[] }).problems).toEqual([]);
});

const headline = (page: Page) => page.getByRole("heading", { level: 1 });
async function check(page: Page, text: string) {
  await page.getByLabel("Tell us your plan").fill(text);
  await page.getByRole("button", { name: "Check my journey" }).click();
  await expect(page.getByRole("heading", { name: "Sources" })).toBeVisible({ timeout: 60_000 });
}
async function clean(page: Page) {
  const found = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(found.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}

test("a campus question gets a cited answer, and a follow-up keeps context", async ({ page }) => {
  await page.goto("./");
  await expect(headline(page)).toHaveText("Where do you need to be?");
  await clean(page);
  await check(page, "I have a class in Dodge Hall tomorrow at 10 AM. I need step-free access.");
  await expect(headline(page)).toContainText("Dodge Hall");
  await expect(headline(page)).toBeFocused();
  await expect(page.getByText("We can't read Columbia's own alerts automatically")).toBeVisible();
  await expect(page.locator("#source-1")).toBeVisible();
  await clean(page);
  await page.getByLabel("Ask a follow-up").fill("What about Friday at 2 PM in Butler Library?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(headline(page)).toContainText("Butler Library");
});

test("the example is labelled as invented and shows the outage", async ({ page }) => {
  await page.goto("./");
  await page.getByRole("button", { name: /example with invented notices/ }).click();
  await expect(headline(page)).toHaveText("An elevator outage is likely to affect your class.", { timeout: 60_000 });
  await expect(page.getByText("Example only.")).toBeVisible();
  await clean(page);
});

test("a pasted notice is read, and a message can be drafted", async ({ page }) => {
  await page.goto("./");
  await check(page, "I got this email about my class in Kent Hall tomorrow at 2pm: The elevator in Kent Hall is out of service until further notice.");
  await expect(headline(page)).toContainText("elevator outage is likely to affect your class");
  await page.getByRole("button", { name: "Draft a message to confirm access" }).click();
  await expect(page.getByText("Nothing has been sent.")).toBeVisible();
  await expect(page.locator("pre")).toContainText("Kent Hall");
  await clean(page);
});

test("an empty form explains itself and an unknown place gets a question", async ({ page }) => {
  await page.goto("./");
  await page.getByRole("button", { name: "Check my journey" }).click();
  await expect(page.locator("#plan-error")).toContainText("Type a building or station first");
  await expect(page.getByLabel("Tell us your plan")).toBeFocused();
  await page.getByLabel("Tell us your plan").fill("Is Barnard Hall accessible?");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter"); // keyboard only
  await expect(headline(page)).toContainText("don't cover Barnard", { timeout: 60_000 });
});

test("a saved plan raises one alert, survives reload and can be deleted", async ({ page }) => {
  test.skip(live, "needs a recorded outage");
  await mockFeeds(page, outageNow());
  await page.goto("./plans/");
  await clean(page);
  await page.getByRole("button", { name: "Add a plan" }).click();
  await page.getByLabel("What is it?").fill("Commute");
  await expect(page.locator("#places option").first()).toBeAttached({ timeout: 60_000 });
  await page.getByLabel("Building or station").fill("125 St (A/C/B/D)");
  const day = new Date(Date.now() + 3 * 864e5).toISOString().slice(0, 10);
  await page.getByLabel("Date").fill(day);
  await page.getByLabel("Time (New York)").fill("10:00");
  await clean(page);
  await page.getByRole("button", { name: "Save plan" }).click();
  await expect(page.getByText("is reported out of service")).toHaveCount(1);
  await page.reload();
  await expect(page.getByText("Weekly from").or(page.getByRole("button", { name: "Pause Commute" }))).toBeVisible();
  await page.waitForTimeout(6000); // long enough for the re-check after loading
  await expect(page.getByText("is reported out of service")).toHaveCount(1);
  await clean(page);
  await page.getByRole("button", { name: "Delete Commute" }).click();
  await expect(page.getByText("Nothing saved yet.")).toBeVisible();
});

test("a calendar is read only after consent", async ({ page }) => {
  await page.goto("./plans/");
  await expect(page.getByLabel("Calendar file", { exact: true })).toBeDisabled();
  await page.getByLabel(/read my calendar file/).check();
  const ics = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;TZID=America/New_York:20300107T101000\nDTEND;TZID=America/New_York:20300107T112500\nSUMMARY:Algebra\nLOCATION:Mathematics 312\nEND:VEVENT\nEND:VCALENDAR";
  await page.getByLabel("Calendar file", { exact: true }).setInputFiles({ name: "c.ics", mimeType: "text/calendar", buffer: Buffer.from(ics) });
  await expect(page.getByText("Found 1 upcoming event, 1 at places we cover.")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Monitor this event" }).click();
  await expect(page.getByText("Added 1 plan.")).toBeVisible();
});

test("settings persist and everything can be deleted", async ({ page }) => {
  await page.goto("./settings/");
  await page.getByLabel(/Avoid elevators/).check();
  await page.reload();
  await expect(page.getByLabel(/Avoid elevators/)).toBeChecked();
  await clean(page);
  await page.getByRole("button", { name: "Delete my settings and plans" }).click();
  await page.getByRole("button", { name: "Yes, delete everything" }).click();
  await expect(page.getByLabel(/Avoid elevators/)).not.toBeChecked();
});

test("a failed feed is shown as a problem, not as good news", async ({ page }) => {
  test.skip(live, "breaks the feed on purpose");
  await page.context().route(/nyct_ene\.json/, (r) => r.abort());
  test.info().annotations.push({ type: "expects-errors" }); // the aborted request logs one by design
  await page.goto("./about/");
  await expect(page.getByText("Could not be read")).toBeVisible({ timeout: 60_000 });
  await clean(page);
  await page.getByRole("link", { name: "AccessPath", exact: true }).click();
  await check(page, "Is the 96 St station on the 1 train ok tomorrow at noon?");
  await expect(headline(page)).toContainText("don't have a recent elevator status");
});

test("large text reflows without sideways scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const url of ["./", "./plans/", "./settings/", "./about/"]) {
    await page.goto(url);
    await page.addStyleTag({ content: "html{font-size:125%}" });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  }
});
