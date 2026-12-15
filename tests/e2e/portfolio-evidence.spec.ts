import { expect, test } from "@playwright/test";

test("benchmark filters and downloads work on a phone-width viewport", async ({page}) => {
  await page.setViewportSize({width: 375, height: 812});
  await page.goto("/engineering");
  const panel = page.getByRole("region", {name: "Diagnosis benchmark"});
  await expect(panel.getByRole("status")).toHaveText("39 incidents match these filters.");
  const split = panel.getByLabel("Dataset split");
  await split.focus();
  await expect(split).toBeFocused();
  await split.press("Home");
  await expect(panel.getByRole("status")).toHaveText("132 incidents match these filters.");
  await panel.getByLabel("Ranker").selectOption("candidate");
  await expect(panel.getByRole("columnheader", {name: "Experimental rules"})).toBeVisible();
  await expect(panel.getByRole("columnheader", {name: "Current rules"})).toHaveCount(0);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    panel.getByRole("link", {name: "Download SQL results (CSV)"}).click(),
  ]);
  expect(download.suggestedFilename()).toBe("portfolio-metrics.csv");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
});

test("a recorded citation and an abstention can be inspected without login", async ({page}) => {
  await page.goto("/");
  const entry = page.getByRole("link", {name: "Start a live investigation"});
  await expect(entry).toBeVisible();
  await entry.click();
  await expect(page).toHaveURL(/\/sandbox$/);
  const citation = page.getByRole("link", {name: /Open supporting log/}).first();
  await citation.focus();
  await citation.press("Enter");
  await expect(page).toHaveURL(/#log-/);
  const selectedLog = page.locator("li:target");
  await expect(selectedLog).toContainText("QueuePool limit");
  await expect(selectedLog.locator("code")).toHaveCSS("color", "rgb(57, 38, 51)");
  await page.getByLabel("Inspect captured evidence").selectOption({label: "Generic error · abstention"});
  await expect(page.getByRole("heading", {name: "Evidence is inconclusive"})).toBeVisible();
});
