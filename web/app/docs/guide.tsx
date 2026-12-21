import { GuideData } from "@/components/structured-data";
import { ArrowLeft, ArrowRight } from "lucide-react";
import Link from "next/link";
import { Sidebar } from "./sidebar";
import { href, topics, type Topic } from "./topics";
import { CopyButton } from "@/components/copy-button";
import "./docs.css";

export function Example({ children }: { children: string }) {
  return (
    <div className="example">
      <pre><code>{children}</code></pre>
      <CopyButton text={children} />
    </div>
  );
}

export function Guide({ slug, children }: { slug: Topic["slug"]; children: React.ReactNode }) {
  const index = topics.findIndex(topic => topic.slug === slug);
  const previous = topics[index - 1];
  const next = topics[index + 1];
  return (
    <main id="main" className="guide wrap">
      <GuideData topic={topics[index]} />
      <Sidebar current={slug} />
      <article>
        <div className="group">Docs / {topics[index].group}</div>
        <h1>{topics[index].title}</h1>
        {children}
        <nav aria-label="Adjacent topics">
          {previous && <Link href={href(previous)}><ArrowLeft size={18} /> {previous.title}</Link>}
          {next && <Link href={href(next)}>{next.title} <ArrowRight size={18} /></Link>}
        </nav>
      </article>
    </main>
  );
}
