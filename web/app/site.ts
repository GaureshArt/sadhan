import type { Metadata } from "next";

const domain = process.env.VERCEL_PROJECT_PRODUCTION_URL;
export const site = new URL(process.env.SITE_URL || (domain ? `https://${domain}` : "http://localhost:3000"));
export const imageUrl = new URL("/sadhan-og.png", site).href;
export const description = "Sadhan is an open-source AI coding agent for the Linux terminal. Choose a model, inspect edits, run Bash commands and resume work in your project.";

export function pageMetadata(path: string, title: string, description: string): Metadata {
  const url = new URL(path, site).href;
  const image = {
    url: imageUrl, width: 1200, height: 630, type: "image/png",
    alt: "Sadhan — The open-source AI coding harness for your terminal, with a winking green terminal.",
  };
  return {
    title,
    description,
    robots: { index: true, follow: true, googleBot: { "max-image-preview": "large" } },
    alternates: { canonical: url },
    openGraph: {
      type: "website", siteName: "Sadhan", url, title, description, images: [image],
    },
    twitter: { card: "summary_large_image", title, description, images: [image] },
  };
}
