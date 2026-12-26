import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";

export const metadata: Metadata = {
  title: "Reelo Pro — Local-First AI Short-Form Video Studio",
  description:
    "Workspace desktop lokal untuk AI Clipper, Reelo Studio 9:16, dan Affiliate Lab.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id" className="dark">
      <body className="flex h-screen overflow-hidden bg-[#09090B] text-zinc-100 antialiased selection:bg-white/20 selection:text-white">
        <Sidebar />
        <main className="flex-1 overflow-y-auto bg-[#09090B]">
          <div className="mx-auto max-w-[1440px] px-5 py-6 lg:px-8">{children}</div>
        </main>
      </body>
    </html>
  );
}
