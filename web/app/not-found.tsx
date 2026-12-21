import Link from "next/link";
import { ArrowLeft } from "lucide-react";

export default function NotFound() {
  return (
    <main id="main" className="missing wrap">
      <h1>Page not found</h1>
      <p>Check the address or browse the <Link href="/docs/">documentation</Link>.</p>
      <Link className="text-link" href="/"><ArrowLeft size={20} /> Back to Sadhan</Link>
    </main>
  );
}
