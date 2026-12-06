"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Compass, Menu, X, Search, Library, Plus } from "lucide-react";
import ThemeToggle from "./ThemeToggle";

export default function Navbar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isResearchActive = pathname === "/" || pathname === "/research";
  const isLibraryActive = pathname.startsWith("/report");

  return (
    <header className="sticky top-3 z-40 w-full px-4 sm:px-6 lg:px-8 print:hidden">
      <div className="max-w-6xl mx-auto">
        <div className="glass-pill px-4 sm:px-5 h-14 flex items-center justify-between gap-3">
          {/* Brand */}
          <Link
            href="/"
            className="flex items-center gap-2.5 hover:opacity-85 transition-opacity shrink-0"
          >
            <span className="glass-prism flex h-8 w-8 items-center justify-center rounded-full bg-surface-elevated border border-border text-accent">
              <Compass className="h-4 w-4" />
            </span>
            <span className="font-serif text-lg font-medium tracking-tight text-text-primary">
              Anveshaka
            </span>
          </Link>

          {/* Desktop Capsule Nav */}
          <nav
            aria-label="Primary navigation"
            className="hidden md:flex items-center gap-1 rounded-full border border-border-subtle bg-surface-secondary/75 p-1"
          >
            <Link
              href="/research"
              className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-medium transition-all ${
                isResearchActive
                  ? "bg-surface-elevated text-text-primary shadow-xs border border-border"
                  : "text-text-secondary hover:text-text-primary"
              }`}
            >
              <Search className="h-3.5 w-3.5" />
              <span>Research</span>
            </Link>
            <Link
              href="/reports"
              className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-medium transition-all ${
                isLibraryActive
                  ? "bg-surface-elevated text-text-primary shadow-xs border border-border"
                  : "text-text-secondary hover:text-text-primary"
              }`}
            >
              <Library className="h-3.5 w-3.5" />
              <span>Library</span>
            </Link>
          </nav>

          {/* Right Controls */}
          <div className="flex items-center gap-2.5">
            <ThemeToggle className="hidden sm:inline-flex" />

            <Link
              href="/research"
              className="glass-cta hidden sm:inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-medium"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>New Research</span>
            </Link>

            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-label="Toggle navigation menu"
              aria-expanded={mobileOpen}
              className="md:hidden flex h-9 w-9 items-center justify-center rounded-full border border-border bg-surface-elevated text-text-secondary hover:text-text-primary transition-colors cursor-pointer"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Glass Drawer */}
        {mobileOpen && (
          <div className="md:hidden mt-2 glass-bubble p-3 flex flex-col gap-2 animate-glass-in">
            <Link
              href="/research"
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-2 px-3.5 py-2.5 rounded-2xl text-sm font-medium transition-colors ${
                isResearchActive
                  ? "bg-accent-subtle text-accent"
                  : "text-text-secondary hover:text-text-primary hover:bg-surface-secondary"
              }`}
            >
              <Search className="h-4 w-4" />
              <span>Research</span>
            </Link>
            <Link
              href="/reports"
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-2 px-3.5 py-2.5 rounded-2xl text-sm font-medium transition-colors ${
                isLibraryActive
                  ? "bg-accent-subtle text-accent"
                  : "text-text-secondary hover:text-text-primary hover:bg-surface-secondary"
              }`}
            >
              <Library className="h-4 w-4" />
              <span>Library</span>
            </Link>
            <div className="pt-2 border-t border-border-subtle flex items-center justify-between px-1">
              <span className="text-xs text-text-muted">Appearance</span>
              <ThemeToggle />
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
