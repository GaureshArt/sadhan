import { expect, test } from "@playwright/test";
import { href, topics } from "../app/docs/topics";

test("search and social metadata match the exported routes without JavaScript", async ({ browser, baseURL }) => {
  const page = await browser.newPage({ javaScriptEnabled: false, baseURL });
  const titles = new Set<string>();
  const descriptions = new Set<string>();
  const routes = ["/", ...topics.map(href)];
  const sitemap = await (await page.request.get("/sitemap.xml")).text();
  const robots = await (await page.request.get("/robots.txt")).text();
  const guide = await (await page.request.get("/llms.txt")).text();
  for (const path of routes) {
    await page.goto(path);
    const url = new URL((await page.locator('link[rel="canonical"]').getAttribute("href"))!);
    expect(url.pathname).toBe(path);
    expect(sitemap).toContain(`<loc>${url.href}</loc>`);
    expect(robots).toContain(`Sitemap: ${url.origin}/sitemap.xml`);
    if (path !== "/") expect(guide).toContain(url.href);
    titles.add(await page.title());
    descriptions.add((await page.locator('meta[name="description"]').getAttribute("content"))!);
    await expect(page.locator('meta[property="og:url"]')).toHaveAttribute("content", url.href);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", url.origin + "/sadhan-og.png");
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    const json = await page.locator('script[type="application/ld+json"]').textContent();
    expect(JSON.parse(json!)["@graph"]).toContainEqual(expect.objectContaining({
      "@type": path === "/" ? "SoftwareApplication" : "TechArticle", url: url.href,
    }));
  }
  expect(titles.size).toBe(routes.length);
  expect(descriptions.size).toBe(routes.length);
  await page.goto("/404.html");
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex");
  await page.close();
});
