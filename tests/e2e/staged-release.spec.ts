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
