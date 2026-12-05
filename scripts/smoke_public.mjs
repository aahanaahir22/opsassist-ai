import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

const pages = process.env.OPSASSIST_PAGES_URL ?? "https://aahanaahir22.github.io/opsassist-ai/";
const sandbox = process.env.OPSASSIST_SANDBOX_URL ?? "https://opsassist-ai-fawn.vercel.app/sandbox";
const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH });
try {
  const page = await browser.newPage();
  await page.goto(pages);
  const launch = page.getByRole("link", {name: "Run a fresh investigation", exact: true});
  const links = await launch.evaluateAll(items => items.map(item => item.href));
  assert(links.length && links.every(link => link === sandbox), "Pages links must target the canonical live sandbox");
  await page.goto(sandbox);
  const run = async () => {
    const response = page.waitForResponse(reply => new URL(reply.url()).pathname === "/api/sandbox" && reply.request().method() === "POST");
    await page.getByRole("button", {name: "Run investigation", exact: true}).click();
    const received = await response;
    assert(received.ok());
    const body = await received.json();
    await page.getByText("Live diagnosis", {exact: true}).waitFor();
    assert(body.incident_id && Number.isFinite(Date.parse(body.cutoff)));
    const citation = page.locator('a[href^="#log-"]').first();
    const href = await citation.getAttribute("href");
    await citation.click();
    assert(await page.locator(href).count() === 1);
    return body.incident_id;
  };
  assert.notEqual(await run(), await run());
  await page.route("**/api/sandbox", route => route.abort());
  await page.getByRole("button", {name: "Run investigation", exact: true}).click();
  await page.getByText("You’re viewing the recorded sample.", {exact: false}).waitFor();
  await page.getByText("Recorded diagnosis", {exact: true}).waitFor();
  console.log("Public navigation, fresh incident IDs, evidence link, and recorded fallback passed.");
} finally {
  await browser.close();
}
