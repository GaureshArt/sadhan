import { ThemeToggle } from "./theme-toggle";
import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import logo from "@/app/icon.svg";

export const repo = "https://github.com/GaureshArt/sadhan";

function Brand() {
  return (
    <Link className="brand" href="/" aria-label="Sadhan home">
      <Image unoptimized src={logo} width={40} height={36} alt="" />
      Sadhan
    </Link>
  );
}

export function Header() {
  return (
    <header className="site-header wrap">
      <Brand />
      <nav aria-label="Main">
        <Link className="wide-link" href="/#philosophy">Philosophy</Link>
        <Link className="wide-link" href="/#benchmarks">Benchmarks</Link>
        <Link href="/docs/">Docs</Link>
        <ThemeToggle />
        <a aria-label="GitHub" className="github" href={repo}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 .3a12 12 0 0 0-3.79 23.39c.6.11.82-.26.82-.58v-2.24c-3.34.73-4.04-1.41-4.04-1.41-.55-1.39-1.33-1.76-1.33-1.76-1.09-.75.08-.73.08-.73 1.2.09 1.84 1.24 1.84 1.24 1.07 1.84 2.81 1.31 3.49 1 .11-.78.42-1.31.76-1.61-2.66-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.24-3.22-.12-.3-.54-1.52.12-3.18 0 0 1.01-.32 3.3 1.23a11.5 11.5 0 0 1 6.01 0c2.29-1.55 3.29-1.23 3.29-1.23.66 1.66.25 2.88.13 3.18.77.84 1.23 1.91 1.23 3.22 0 4.61-2.81 5.62-5.49 5.92.43.37.82 1.1.82 2.22v3.3c0 .32.21.7.83.58A12 12 0 0 0 12 .3Z"/>
          </svg>
          GitHub <ArrowUpRight size={17} />
        </a>
      </nav>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="wrap">
      <Brand />
      <nav aria-label="Footer">
        <Link href="/#philosophy">Philosophy</Link>
        <Link href="/#benchmarks">Benchmarks</Link>
        <Link href="/docs/">Docs</Link>
        <a href={repo}>GitHub</a>
        <a href={repo + "/blob/main/LICENSE"}>MIT License</a>
      </nav>
    </footer>
  );
}
