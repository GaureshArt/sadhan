import { site } from "./site";
import type { Metadata } from "next";
import "@fontsource/cherry-bomb-one/latin-400.css";
import "@fontsource/gaegu/latin-400.css";
import "@fontsource/gaegu/latin-700.css";
import "@fontsource-variable/geist-mono/index.css";
import "./globals.css";
import { Header, Footer } from "@/components/navigation";

export const metadata: Metadata = {
  metadataBase: site,
  applicationName: "Sadhan",
  title: "Sadhan",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Restore the chosen palette before the first paint. */}
        <script dangerouslySetInnerHTML={{ __html: `
          try {
            const theme = localStorage.getItem("sadhan-theme");
            if (theme === "dark" || theme === "light") document.documentElement.dataset.theme = theme;
          } catch {}
        ` }} />
      </head>
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <Header />
        {children}
        <Footer />
      </body>
    </html>
  );
}
