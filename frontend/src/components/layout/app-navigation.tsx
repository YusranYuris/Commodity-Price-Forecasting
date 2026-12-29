"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BookOpen,
  ChartLine,
  LayoutDashboard,
  Menu,
  Sprout,
  X,
} from "lucide-react";

export function AppNavigation() {
  const pathname = usePathname();
  const [isMenuOpen, setIsMenuOpen] = useState(false);

  function closeMenu() {
    setIsMenuOpen(false);
  }

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh flex-col border-r border-border bg-surface px-4 py-6 md:flex">
        <Brand />

        <div className="mt-10">
          <NavigationLinks pathname={pathname} />
        </div>

        <div className="mt-auto border-t border-border px-2 pt-4">
          <p className="text-xs text-muted">Data source</p>
          <p className="mt-1 text-sm font-medium">PIHPS Indonesia</p>
        </div>
      </aside>

      {/* Mobile navigation */}
      <header className="sticky top-0 z-20 border-b border-border bg-surface md:hidden">
        <div className="flex items-center justify-between px-5 py-4">
          <Brand onNavigate={closeMenu} />

          <button
            type="button"
            aria-label={isMenuOpen ? "Close menu" : "Open menu"}
            aria-expanded={isMenuOpen}
            aria-controls="mobile-navigation"
            onClick={() => setIsMenuOpen((previous) => !previous)}
            className="rounded-md p-2 text-muted hover:bg-brand-soft hover:text-brand"
          >
            {isMenuOpen ? <X size={21} /> : <Menu size={21} />}
          </button>
        </div>

        <div
          id="mobile-navigation"
          hidden={!isMenuOpen}
          className="border-t border-border px-4 py-3"
        >
          <NavigationLinks
            pathname={pathname}
            onNavigate={closeMenu}
          />
        </div>
      </header>
    </>
  );
}

function Brand({ onNavigate }: BrandProps) {
  return (
    <Link
      href="/"
      onClick={onNavigate}
      className="flex items-center gap-2.5 px-2"
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-brand text-white">
        <Sprout size={20} strokeWidth={1.8} />
      </span>

      <span className="text-[15px] leading-tight font-semibold tracking-tight">
        Commodity
        <span className="block text-xs font-normal text-muted">
          Price Forecasting
        </span>
      </span>
    </Link>
  );
}

function NavigationLinks({
  pathname,
  onNavigate,
}: NavigationLinksProps) {
  return (
    <nav aria-label="Main navigation" className="space-y-1">
      {navigationItems.map(({ href, label, icon: Icon }) => {
        const isActive = isActiveRoute(pathname, href);

        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={isActive ? "page" : undefined}
            className={`flex items-center gap-3 rounded-md px-3 py-2.5 text-sm transition-colors ${
              isActive
                ? "bg-brand-soft font-semibold text-brand"
                : "text-muted hover:bg-background hover:text-foreground"
            }`}
          >
            <Icon size={18} strokeWidth={1.8} />
            <span>{label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

// Keep parent navigation active for nested routes.
function isActiveRoute(pathname: string, href: string) {
  if (href === "/") {
    return pathname === "/";
  }

  return pathname === href || pathname.startsWith(`${href}/`);
}

interface BrandProps {
  onNavigate?: () => void;
}

interface NavigationLinksProps {
  pathname: string;
  onNavigate?: () => void;
}

const navigationItems = [
  {
    href: "/",
    label: "Overview",
    icon: LayoutDashboard,
  },
  {
    href: "/forecast",
    label: "Forecast Explorer",
    icon: ChartLine,
  },
  {
    href: "/monitoring",
    label: "Model Monitoring",
    icon: Activity,
  },
  {
    href: "/methodology",
    label: "Methodology",
    icon: BookOpen,
  },
] as const;