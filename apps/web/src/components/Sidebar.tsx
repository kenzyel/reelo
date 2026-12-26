"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Clapperboard,
  FolderKanban,
  LayoutDashboard,
  Scissors,
  Settings,
  ShoppingBag,
} from "lucide-react";

const WORKSPACE_NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/clipper", label: "AI Clipper", icon: Scissors },
  { href: "/studio", label: "Reelo Studio", icon: Clapperboard },
  { href: "/affiliate", label: "Affiliate Lab", icon: ShoppingBag },
] as const;

const RESOURCES_NAV = [
  { href: "/library", label: "Brand & Aset", icon: FolderKanban },
  { href: "/settings", label: "Engine & Queue", icon: Settings },
] as const;

export function Sidebar() {
  const pathname = usePathname();

  function renderNavLink(item: {
    href: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
  }) {
    const Icon = item.icon;
    const isActive =
      item.href === "/"
        ? pathname === "/" || pathname === ""
        : pathname.startsWith(item.href);

    return (
      <Link
        key={item.href}
        href={item.href}
        className={`group relative flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40 ${
          isActive
            ? "bg-white/[0.08] font-medium text-white"
            : "font-normal text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200"
        }`}
      >
        {isActive && (
          <span
            aria-hidden="true"
            className="absolute bottom-1.5 left-0 top-1.5 w-[2px] rounded-r-full bg-white"
          />
        )}
        <Icon
          className={`h-4 w-4 shrink-0 transition-colors ${
            isActive ? "text-white" : "text-zinc-500 group-hover:text-zinc-300"
          }`}
        />
        <span className="truncate">{item.label}</span>
      </Link>
    );
  }

  return (
    <aside className="flex h-screen w-[216px] shrink-0 flex-col border-r border-white/[0.06] bg-[#0C0C0E]">
      {/* Compact Brand Header */}
      <div className="flex h-14 items-center gap-2.5 border-b border-white/[0.06] px-4">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-white text-xs font-bold tracking-tight text-zinc-950">
          R
        </div>
        <div className="flex min-w-0 items-center gap-1.5">
          <span className="truncate text-sm font-semibold tracking-tight text-white">
            Reelo
          </span>
          <span className="rounded border border-white/[0.1] bg-white/[0.06] px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-zinc-300">
            PRO
          </span>
        </div>
      </div>

      {/* Navigation Groups */}
      <nav
        className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4"
        aria-label="Navigasi Utama"
      >
        <div>
          <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
            Workspace
          </div>
          <div className="space-y-0.5">
            {WORKSPACE_NAV.map((item) => renderNavLink(item))}
          </div>
        </div>

        <div>
          <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
            Resources
          </div>
          <div className="space-y-0.5">
            {RESOURCES_NAV.map((item) => renderNavLink(item))}
          </div>
        </div>
      </nav>

      {/* Compact Footer Status Pill */}
      <div className="border-t border-white/[0.06] p-3">
        <div className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-[#111114] px-2.5 py-2 text-[11px]">
          <span className="inline-flex items-center gap-2 font-medium text-zinc-300">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            Engine Lokal
          </span>
          <span className="font-mono text-[10px] text-zinc-500">v1.0</span>
        </div>
      </div>
    </aside>
  );
}
