import { ProductData } from "@/components/structured-data";
import { description, pageMetadata } from "./site";
import { FieldNotes } from "@/components/field-notes";
import Link from "next/link";
import { CopyButton } from "@/components/copy-button";
import { Doodles } from "@/components/doodles";
import "./home.css";

export const metadata = pageMetadata("/", "Sadhan — Open-source AI coding harness for Linux", description);

const install = "pip install sadhan";

export default function Home() {
  return (
    <main id="main">
      <ProductData />
      <section className="hero" aria-label="Install Sadhan">
        <Doodles />
        <div className="intro">
          <h1>
            Sadhan
            <svg aria-hidden="true" viewBox="0 0 76 74">
              <path d="M9 36Q10 19 17 3Q21 -2 27 3Q29 6 25 13L13 38Q9 43 9 36ZM29 43Q42 26 55 18Q66 16 63 26L33 48Q24 51 29 43ZM39 60Q62 54 71 56Q79 60 72 66L39 67Q33 64 39 60Z" />
            </svg>
          </h1>
          <p>An open-source AI coding harness<br />for your <span>terminal<svg viewBox="0 0 138 13" aria-hidden="true"><path d="M2 8Q50 -2 134 6M30 11Q90 5 123 8"/></svg></span>.</p>
          <div className="install">
            <span aria-hidden="true">$</span>
            <code>{install}</code>
            <CopyButton text={install} />
          </div>
          <Link className="text-link read-docs" href="/docs/">
            Read the docs
            <svg width="35" height="20" viewBox="0 0 35 20" aria-hidden="true">
              <path d="M2 11Q13 9 32 10M22 2L32 10L22 18" />
            </svg>
          </Link>
        </div>
        <a href="#philosophy" aria-label="Scroll to philosophy" className="scroll">
          <svg viewBox="0 0 32 56" width="30" height="50" aria-hidden="true">
            <path d="M15 3Q21 21 14 52M3 36L14 52L29 37"/>
          </svg>
        </a>
      </section>
      <FieldNotes />
    </main>
  );
}
