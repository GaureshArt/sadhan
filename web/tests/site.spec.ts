import { expect, test, type Page } from "@playwright/test";
import { href, topics } from "../app/docs/topics";

async function checkWidth(page: Page) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test("install command copies without the prompt, and benchmark details expand", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Copy to clipboard" }).click();
  await expect(page.getByRole("status")).toHaveText("Copied!");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("pip install sadhan");
  await page.getByLabel("Scroll to philosophy").click();
  await expect(page.locator("#philosophy h2")).toBeInViewport();
  await page.getByText("See each issue").click();
  await expect(page.getByRole("rowheader", { name: /Django #33374/ })).toBeVisible();
  await checkWidth(page);
});

test("navigate from the hero to a skill and copy its Markdown", async ({ page, isMobile }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Read the docs" }).click();
  if (isMobile) await page.getByRole("button", { name: "Documentation" }).click();
  const input = page.getByRole("searchbox");
  await input.fill("zzz");
  await page.getByRole("button", { name: "Clear filter" }).click();
  await input.fill("markdown");
  await page.getByRole("link", { name: "Project skills" }).click();
  await expect(page).toHaveURL("/docs/skills/");
  await page.getByRole("button", { name: "Copy to clipboard" }).nth(1).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/^---\ndescription: Review/);
});

test("every topic loads directly and fits the viewport", async ({ page }) => {
  for (const topic of topics) {
    const response = await page.goto(href(topic));
    expect(response?.status()).toBe(200);
    await expect(page.locator("h1")).toHaveText(topic.title);
    await checkWidth(page);
  }
});

test("the exported error page links back home", async ({ page }) => {
  await page.goto("/404.html");
  await expect(page.locator("#main h1")).toHaveText("Page not found");
  await page.getByRole("link", { name: "Back to Sadhan" }).click();
  await expect(page.locator("h1")).toHaveText("Sadhan");
});

test("Ctrl+K opens the topic filter and selects a previous query", async ({ page }) => {
  await page.goto("/docs/");
  const input = page.getByRole("searchbox");
  await page.keyboard.press("Control+k");
  await expect(input).toBeFocused();
  await page.keyboard.type("skill.md");
  await expect(page.getByRole("navigation", { name: "Documentation" }).getByRole("link")).toHaveText("Project skills");
  await page.keyboard.press("Control+k");
  await expect.poll(() => input.evaluate((el: HTMLInputElement) => el.selectionEnd! - el.selectionStart!)).toBe(8);
  await page.keyboard.type("ollama");
  await expect(input).toHaveValue("ollama");
});

test("Sonnet rerun reports three resolutions and one ungraded attempt", async ({ page }) => {
  await page.goto("/#benchmarks");
  await expect(page.getByRole("row", { name: /Claude Sonnet 5.5 Attempt 2/ })).toContainText("3 / 5");
  await page.getByText("See each issue").click();
  await expect(page.getByRole("row", { name: /Sphinx/ }).getByRole("cell").nth(1)).toContainText("Cost limit");
});

test("chart switches between resolutions, calls and recorded costs", async ({ page }) => {
  await page.goto("/#benchmarks");
  const last = page.getByRole("row", { name: /Claude Sonnet 5.5 Attempt 2/ });
  await page.getByRole("button", { name: "Tool calls" }).click();
  await expect(last.getByRole("cell").last()).toHaveText("28");
  await page.getByRole("button", { name: "Model cost" }).click();
  await expect(last.getByRole("cell").last()).toHaveText("$0.3726");
  await checkWidth(page);
});

test("docs filter finds prose and commands outside the topic labels", async ({ page }) => {
  await page.goto("/docs/");
  await page.keyboard.press("Control+k");
  const input = page.getByRole("searchbox");
  const results = page.getByRole("navigation", { name: "Documentation" }).getByRole("link");
  await input.fill("megapixels");
  await expect(results).toHaveText("Images & vision");
  await input.fill("site:docs.python.org");
  await expect(results).toHaveText("Web tools");
});

test("benchmark rows keep both attempts for each model together", async ({ page }) => {
  await page.goto("/#benchmarks");
  await expect(page.locator(".chart tbody th")).toHaveText([
    "Claude Sonnet 5.5 Attempt 1", "Claude Sonnet 5.5 Attempt 2",
    "DeepSeek V4.1 Flash Attempt 1", "DeepSeek V4.1 Flash Attempt 2",
  ]);
});

test("each issue shows recorded model costs in attempt order", async ({ page }) => {
  await page.goto("/#benchmarks");
  await page.getByText("See each issue").click();
  await expect(page.locator(".issue-cost")).toHaveCount(20);
  await expect(page.locator(".issue-list tbody tr").first().locator(".issue-cost"))
    .toHaveText(["$0.067506", "$0.110600", "$0.002460", "$0.022675"]);
});

test("issue steps include interrupted and limited runs", async ({ page }) => {
  await page.goto("/#benchmarks");
  await page.getByText("See each issue").click();
  await expect(page.locator(".issue-steps")).toHaveCount(20);
  await expect(page.locator(".issue-list tbody tr").first().locator(".issue-steps"))
    .toHaveText(["6 steps", "8 steps", "8 steps", "50 steps"]);
});

test("per-issue limits stay visible alongside the benchmark comparison", async ({ page }) => {
  await page.goto("/#benchmarks");
  const limits = page.getByRole("region", { name: "Limits per issue" });
  await expect(limits.locator("dd")).toHaveText(["50", "80", "15 min", "$0.10"]);
  await page.getByRole("button", { name: "Model cost" }).click();
  await expect(limits).toBeVisible();
  await checkWidth(page);
});
