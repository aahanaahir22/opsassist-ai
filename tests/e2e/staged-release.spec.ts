import { test, expect } from "@playwright/test";

test("fresh investigation stays separate from recorded replay", async ({page}) => {
  await page.goto("/sandbox");
  await expect(page.getByText("Recorded diagnosis", {exact: true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Observed service logs"})).toBeVisible();
  await page.getByRole("button",{name:"Run investigation"}).click();
  await expect(page.getByText("Live diagnosis",{exact:true})).toBeVisible();
  await page.route("**/incidents/simulate", route=>route.abort());
  await page.route("**/api/sandbox", route=>route.abort());
  await page.getByRole("button",{name:"Run investigation"}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("viewing the recorded sample");
  await expect(page.getByText("Recorded diagnosis",{exact:true})).toBeVisible();
  await expect(page.getByText("Live diagnosis",{exact:true})).toHaveCount(0);
  await expect(page.getByRole("heading",{name:"Observed service logs"})).toBeVisible();
});

test("sandbox and engineering remain readable at a narrow viewport with reduced motion", async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.emulateMedia({reducedMotion: "reduce"});
  for (const route of ["/sandbox", "/engineering"]) {
    await page.goto(route);
    await expect(page.getByRole("heading", {level: 1})).toBeVisible();
    expect(await page.locator("body").evaluate(body => body.scrollWidth)).toBeLessThanOrEqual(390);
  }
  await page.goto("/sandbox");
  const citation = page.getByRole("link", {name: /checkout.*QueuePool limit/i}).first();
  await citation.focus();
  await page.keyboard.press("Enter");
  const href = await citation.getAttribute("href");
  await expect(page.locator(href!)).toBeFocused();
});
