import type { Metadata } from "next";
import Link from "next/link";
import { Inter, JetBrains_Mono } from "next/font/google";

import { ReviewBanner } from "@/components/ReviewBanner";
import { EditsProvider } from "@/components/edits/EditsProvider";
import { SiteFooter } from "@/components/SiteFooter";
import { ThemeProvider } from "@/components/ThemeProvider";
import { ThemeToggle } from "@/components/ThemeToggle";
import { themeInitScript } from "@/lib/theme";
import "./globals.css";
import styles from "./layout.module.css";

// The --font-sans / --font-mono tokens in globals.css point at these two
// variables by name, so the names here are load-bearing.
const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });
const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "EarTwin",
  description:
    "An anatomical ear explorer over real audiometric cases. Every finding is derived from measurements by a cited rule.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning because the pre-paint script below sets
    // data-theme on this element; it is not a React-controlled prop and React
    // would otherwise strip it on hydration.
    <html
      lang="en"
      suppressHydrationWarning
      className={`${inter.variable} ${jetbrainsMono.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body>
        <ThemeProvider>
          {/* Clinician corrections and the staff session, shared by every editable
              block. Fetched in the browser so pages stay static. */}
          <EditsProvider>
            {/* Golden rule 4: everything ships pending expert review, and the UI says so
                until an ENT or audiologist signs off. */}
            <ReviewBanner />
            <header className={styles.header}>
              <Link href="/" className={styles.brand}>
                Ear<span className={styles.brandAccent}>Twin</span>
              </Link>
              <nav className={styles.nav}>
                <Link href="/">Cases</Link>
                <Link href="/disorders">Disorders</Link>
                <Link href="/atlas">Atlas</Link>
                <Link href="/staff">Staff</Link>
              </nav>
              <div className={styles.spacer} />
              <ThemeToggle />
            </header>
            <main className={styles.main}>{children}</main>
            {/* CC BY-SA attribution for the Z-Anatomy meshes is a licence
                obligation, so it sits in the layout and ships on every page. */}
            <SiteFooter />
          </EditsProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
