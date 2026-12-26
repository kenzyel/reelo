"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowUpRight,
  Film,
  FolderKanban,
  HardDrive,
  Loader2,
  Plus,
  RefreshCw,
  Scissors,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import {
  api,
  deleteProject,
  listAllStudioClips,
  type Project,
  type StorageSummary,
} from "@/lib/api";

type ProjectFilter = "all" | "clipper" | "affiliate";

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";

function getStatusBadgeStyle(status: string): string {
  const s = status.toLowerCase();
  if (s === "ready" || s === "completed" || s === "done") {
    return "border-emerald-400/25 bg-emerald-500/10 text-emerald-400";
  }
  if (s === "processing" || s === "running" || s === "analyzing") {
    return "border-amber-400/25 bg-amber-500/10 text-amber-400";
  }
  if (s === "failed" || s === "error") {
    return "border-rose-400/25 bg-rose-500/10 text-rose-400";
  }
  return "border-white/[0.08] bg-zinc-900 text-zinc-400";
}

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [totalClips, setTotalClips] = useState<number>(0);
  const [storage, setStorage] = useState<StorageSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [engineOnline, setEngineOnline] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<ProjectFilter>("all");

  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  async function loadDashboard() {
    setLoading(true);
    setError(null);
    try {
      const [pingRes, list, clipsRes, storageRes] = await Promise.all([
        api.ping(),
        api.listProjects(),
        listAllStudioClips().catch(() => ({ clips: [] })),
        api.getStorageSummary().catch(() => null),
      ]);
      setEngineOnline(pingRes.status === "ok");
      setProjects(list);
      setTotalClips(clipsRes.clips.length);
      setStorage(storageRes);
    } catch (err) {
      setEngineOnline(false);
      setError(
        err instanceof Error
          ? err.message
          : "Tidak dapat terhubung ke Reelo Engine lokal (127.0.0.1:8765).",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadDashboard();
  }, []);

  async function handleDeleteProject(projectId: string) {
    setDeletingId(projectId);
    setError(null);
    try {
      await deleteProject(projectId);
      setConfirmDeleteId(null);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus proyek.");
    } finally {
      setDeletingId(null);
    }
  }

  const clipperCount = useMemo(
    () => projects.filter((p) => p.type === "clipper").length,
    [projects],
  );
  const affiliateCount = useMemo(
    () => projects.filter((p) => p.type === "affiliate").length,
    [projects],
  );

  const filteredProjects = useMemo(() => {
    if (filter === "all") return projects;
    return projects.filter((p) => p.type === filter);
  }, [projects, filter]);

  return (
    <div className="mx-auto max-w-6xl space-y-6 pb-10">
      {/* Top Header Bar */}
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/[0.06] pb-5">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Workspace Saya
          </h1>
          <p className="mt-1 text-xs text-zinc-400">
            Kelola proyek klip pendek AI, sesi Reelo Studio 9:16, dan blueprint Affiliate lokal Anda.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/affiliate"
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
          >
            <Plus className="h-3.5 w-3.5" />
            Affiliate Lab
          </Link>
          <Link
            href="/clipper"
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-white px-3.5 py-2 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 ${FOCUS_RING}`}
          >
            <Plus className="h-3.5 w-3.5" />
            AI Clipper
          </Link>
        </div>
      </header>

      {/* Slim 4-Column KPI Strip */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-white/[0.07] bg-[#111114] px-4 py-3.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-zinc-400">
            <span>Total Proyek</span>
            <FolderKanban className="h-3.5 w-3.5 text-zinc-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold tabular-nums text-white">
            {projects.length}
          </div>
          <div className="mt-1 text-[11px] tabular-nums text-zinc-500">
            {clipperCount} Clipper · {affiliateCount} Affiliate
          </div>
        </div>

        <div className="rounded-xl border border-white/[0.07] bg-[#111114] px-4 py-3.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-zinc-400">
            <span>Klip Studio</span>
            <Film className="h-3.5 w-3.5 text-violet-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold tabular-nums text-white">
            {totalClips}
          </div>
          <Link
            href="/studio"
            className={`mt-1 inline-flex items-center gap-1 text-[11px] text-zinc-400 transition-colors hover:text-white ${FOCUS_RING}`}
          >
            Buka Studio
            <ArrowUpRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="rounded-xl border border-white/[0.07] bg-[#111114] px-4 py-3.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-zinc-400">
            <span>Pemakaian Disk</span>
            <HardDrive className="h-3.5 w-3.5 text-zinc-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold tabular-nums text-white">
            {storage ? storage.total_human : "—"}
          </div>
          <Link
            href="/settings"
            className={`mt-1 inline-flex items-center gap-1 text-[11px] text-zinc-400 transition-colors hover:text-white ${FOCUS_RING}`}
          >
            Kelola Storage
            <ArrowUpRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="rounded-xl border border-white/[0.07] bg-[#111114] px-4 py-3.5">
          <div className="flex items-center justify-between text-[11px] font-medium text-zinc-400">
            <span>Status Engine</span>
            <Activity className="h-3.5 w-3.5 text-zinc-500" />
          </div>
          <div className="mt-2 flex items-center gap-2 text-base font-semibold text-white">
            <span
              className={`h-2 w-2 rounded-full ${
                engineOnline === true
                  ? "bg-emerald-400"
                  : engineOnline === false
                    ? "bg-rose-400"
                    : "bg-amber-400"
              }`}
            />
            <span>
              {engineOnline === true
                ? "Online"
                : engineOnline === false
                  ? "Offline"
                  : "Memeriksa"}
            </span>
          </div>
          <div className="mt-1 font-mono text-[11px] text-zinc-500">
            127.0.0.1:8765
          </div>
        </div>
      </section>

      {error && (
        <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Projects Section with Filter Tabs */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div
            role="tablist"
            aria-label="Filter proyek"
            className="inline-flex items-center gap-1 rounded-lg border border-white/[0.07] bg-[#111114] p-1"
          >
            {(
              [
                { id: "all" as const, label: "Semua", count: projects.length },
                { id: "clipper" as const, label: "Clipper", count: clipperCount },
                { id: "affiliate" as const, label: "Affiliate", count: affiliateCount },
              ] as const
            ).map((tab) => {
              const active = filter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setFilter(tab.id)}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${FOCUS_RING} ${
                    active
                      ? "bg-white/[0.1] text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  <span>{tab.label}</span>
                  <span
                    className={`rounded px-1.5 py-0.2 text-[10px] tabular-nums ${
                      active ? "bg-white/[0.12] text-zinc-100" : "bg-white/[0.04] text-zinc-500"
                    }`}
                  >
                    {tab.count}
                  </span>
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => void loadDashboard()}
            aria-label="Muat ulang daftar proyek"
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Muat Ulang
          </button>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((n) => (
              <div
                key={n}
                className="h-36 animate-pulse rounded-xl border border-white/[0.06] bg-[#111114]"
              />
            ))}
          </div>
        ) : filteredProjects.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/[0.1] bg-[#111114] px-6 py-12 text-center">
            <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-lg border border-white/[0.08] bg-zinc-900 text-zinc-400">
              {filter === "affiliate" ? (
                <ShoppingBag className="h-5 w-5" />
              ) : (
                <Scissors className="h-5 w-5" />
              )}
            </div>
            <p className="mt-3 text-sm font-medium text-zinc-200">
              {projects.length === 0
                ? "Belum ada proyek di workspace lokal."
                : `Belum ada proyek untuk kategori ${filter === "clipper" ? "Clipper" : "Affiliate"}.`}
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              Mulai proyek baru lewat AI Clipper atau Affiliate Lab di kanan atas.
            </p>
            <div className="mt-5 flex items-center justify-center gap-2">
              <Link
                href="/clipper"
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-white px-3.5 py-2 text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 ${FOCUS_RING}`}
              >
                <Plus className="h-3.5 w-3.5" />
                Buat Proyek Clipper
              </Link>
              <Link
                href="/affiliate"
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
              >
                <Plus className="h-3.5 w-3.5" />
                Buat Affiliate Lab
              </Link>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
            {filteredProjects.map((project) => {
              const targetHref =
                project.type === "clipper"
                  ? `/clipper?projectId=${encodeURIComponent(project.id)}`
                  : `/affiliate?projectId=${encodeURIComponent(project.id)}`;
              const isClipper = project.type === "clipper";

              return (
                <article
                  key={project.id}
                  className="group flex flex-col justify-between rounded-xl border border-white/[0.07] bg-[#111114] p-4 transition-colors hover:border-white/[0.15]"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                          isClipper
                            ? "border-violet-400/25 bg-violet-500/10 text-violet-400"
                            : "border-emerald-400/25 bg-emerald-500/10 text-emerald-400"
                        }`}
                      >
                        {isClipper ? (
                          <Scissors className="h-2.5 w-2.5" />
                        ) : (
                          <ShoppingBag className="h-2.5 w-2.5" />
                        )}
                        {project.type}
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 text-[10px] font-medium capitalize ${getStatusBadgeStyle(
                          project.status,
                        )}`}
                      >
                        {project.status}
                      </span>
                    </div>

                    <h2 className="mt-3 line-clamp-1 text-sm font-semibold text-white">
                      {project.name}
                    </h2>
                    <p className="mt-1 text-[11px] tabular-nums text-zinc-500">
                      Diperbarui{" "}
                      {new Date(project.updated_at).toLocaleString("id-ID", {
                        day: "2-digit",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </p>
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-2 border-t border-white/[0.06] pt-3">
                    {confirmDeleteId === project.id ? (
                      <div className="flex w-full items-center justify-between gap-2">
                        <span className="text-[11px] text-rose-400">Hapus proyek?</span>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={deletingId === project.id}
                            onClick={() => void handleDeleteProject(project.id)}
                            className={`inline-flex cursor-pointer items-center gap-1 rounded-md bg-rose-500 px-2.5 py-1 text-[11px] font-semibold text-white transition-colors hover:bg-rose-600 disabled:opacity-50 ${FOCUS_RING}`}
                          >
                            {deletingId === project.id ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <Trash2 className="h-3 w-3" />
                            )}
                            Ya, Hapus
                          </button>
                          <button
                            type="button"
                            disabled={deletingId === project.id}
                            onClick={() => setConfirmDeleteId(null)}
                            className={`cursor-pointer rounded-md border border-white/[0.1] bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-zinc-300 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                          >
                            Batal
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(project.id)}
                          aria-label={`Hapus proyek ${project.name}`}
                          title="Hapus proyek"
                          className={`inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-md border border-white/[0.07] bg-zinc-900/70 text-zinc-500 transition-colors hover:border-rose-500/30 hover:bg-rose-500/10 hover:text-rose-400 ${FOCUS_RING}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>

                        <Link
                          href={targetHref}
                          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-white/[0.1] bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white ${FOCUS_RING}`}
                        >
                          Buka
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </Link>
                      </>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
