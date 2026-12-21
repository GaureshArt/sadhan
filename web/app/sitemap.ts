import type { MetadataRoute } from "next";
import { topics, href } from "./docs/topics";
import { site } from "./site";

export const dynamic = "force-static";

export default function sitemap(): MetadataRoute.Sitemap {
  return ["/", ...topics.map(href)].map(path => ({ url: new URL(path, site).href }));
}
