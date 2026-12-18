import type { Metadata } from "next";
import { SiteFooter, SiteHeader } from "@/app/components/SiteChrome";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pirat | Цифровые подписки и аккаунты",
  description: "Простой маркетплейс для AI-подписок, готовых аккаунтов и цифровых товаров.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ru" className="h-full antialiased">
      <body className="flex min-h-full flex-col bg-slate-950 text-white">
        <SiteHeader />
        <div className="flex flex-1 flex-col">{children}</div>
        <SiteFooter />
      </body>
    </html>
  );
}
