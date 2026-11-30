import { test, expect } from "@playwright/test";

test("fresh investigation stays separate from recorded replay", async ({page}) => {
  await page.goto("/");
  await expect(page.getByRole("button",{name:"Explore a sample incident"})).toBeVisible();
  await page.getByRole("link",{name:"Investigate a fresh incident"}).click();
  await page.getByRole("button",{name:"Run investigation"}).click();
  await expect(page.getByRole("heading",{name:"Observed service logs"})).toBeVisible();
  await page.route("**/incidents/simulate", route=>route.abort());
  await page.route("**/api/sandbox", route=>route.abort());
  await page.getByRole("button",{name:"Run investigation"}).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("heading",{name:"Observed service logs"})).toHaveCount(0);
});
