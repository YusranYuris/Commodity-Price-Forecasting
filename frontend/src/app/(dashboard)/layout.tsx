import type { ReactNode } from "react";

import { AppNavigation } from "@/components/layout/app-navigation";

export default function DashboardLayout({
  children,
}: DashboardLayoutProps) {
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[232px_minmax(0,1fr)]">
      <AppNavigation />

      <main
        id="main-content"
        className="min-w-0 px-5 py-7 md:px-8 md:py-9 xl:px-12"
      >
        <div className="mx-auto max-w-[1440px]">
          {children}
        </div>
      </main>
    </div>
  );
}

interface DashboardLayoutProps {
  children: ReactNode;
}