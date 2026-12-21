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
  robots: { index: true, follow: true, googleBot: { "max-image-preview": "large" } },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <Header />
        {children}
        <Footer />
      </body>
    </html>
  );
}
