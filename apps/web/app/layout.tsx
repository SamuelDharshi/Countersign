import type { Metadata } from "next";
import { GeistPixelSquare } from "geist/font/pixel";
import { Bricolage_Grotesque, Instrument_Serif, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import "./globals.css";

const instrument = Instrument_Serif({ weight: "400", style: ["normal", "italic"], subsets: ["latin"], variable: "--font-instrument" });
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage" });
const spaceGrotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-space" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono-num" });

export const metadata: Metadata = {
  title: "Countersign",
  description: "A month-end close run by agents. Nothing moves until a deterministic gate countersigns it.",
  icons: { icon: "/logo-mark.png" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${instrument.variable} ${bricolage.variable} ${spaceGrotesk.variable} ${mono.variable} ${GeistPixelSquare.variable} h-full antialiased`}>
      <body className="min-h-full">{children}</body>
    </html>
  );
}
