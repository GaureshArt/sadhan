import { description, imageUrl, site } from "@/app/site";
import { href, type Topic } from "@/app/docs/topics";
import { repo } from "./navigation";

function JsonLd({ data }: { data: Record<string, unknown> }) {
  const json = JSON.stringify({ "@context": "https://schema.org", ...data });
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: json.replace(/</g, "\\u003c") }} />;
}

const software = new URL("/#software", site).href;

export function ProductData() {
  return <JsonLd data={{
    "@graph": [
      { "@type": "WebSite", name: "Sadhan", url: site.href, about: { "@id": software } },
      {
        "@type": "SoftwareApplication",
        "@id": software,
        name: "Sadhan",
        description,
        url: site.href,
        image: imageUrl,
        applicationCategory: "DeveloperApplication",
        operatingSystem: "Linux",
        softwareRequirements: "Python 3.12+, Bash, Git",
        license: repo + "/blob/main/LICENSE",
        sameAs: [repo, "https://pypi.org/project/sadhan/"],
        installUrl: new URL("/docs/", site).href,
        isAccessibleForFree: true,
      },
    ],
  }} />;
}

export function GuideData({ topic }: { topic: Topic }) {
  const url = new URL(href(topic), site).href;
  const pages = [
    { name: "Sadhan", item: site.href },
    { name: "Documentation", item: new URL("/docs/", site).href },
  ];
  if (topic.slug) pages.push({ name: topic.title, item: url });
  return <JsonLd data={{
    "@graph": [
      { "@type": "TechArticle", headline: topic.title, url, inLanguage: "en", about: { "@id": software, name: "Sadhan" } },
      {
        "@type": "BreadcrumbList",
        itemListElement: pages.map((page, i) => ({ "@type": "ListItem", position: i + 1, ...page })),
      },
    ],
  }} />;
}
