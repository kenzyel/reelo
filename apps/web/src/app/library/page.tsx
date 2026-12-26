"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  ExternalLink,
  Film,
  Layers,
  Loader2,
  Package,
  Palette,
  Plus,
  Search,
  Trash2,
  Upload,
  UserCheck,
} from "lucide-react";
import {
  api,
  deleteAsset,
  mediaStreamUrl,
  type AssetCategory,
  type AssetItem,
  type BrandProfile,
  type CharacterProfile,
  type StockBrollProvider,
  type StockBrollResult,
  type SubtitlePreset,
} from "@/lib/api";
import {
  getTemplatesByNiche,
  MOTION_TEMPLATE_NICHES,
  type OverlayNiche,
} from "@/lib/templates";

type LibraryTab = "assets" | "brands" | "characters";

const ASSET_CATEGORIES: { id: AssetCategory; label: string; accept: string }[] = [
  { id: "sfx", label: "SFX Audio", accept: ".wav,.mp3,.ogg,.m4a,.aac" },
  { id: "bgm", label: "BGM Musik", accept: ".wav,.mp3,.ogg,.m4a,.aac" },
  { id: "lottie", label: "Lottie JSON", accept: ".json" },
  { id: "broll", label: "B-Roll Video", accept: ".mp4,.mov,.webm,.mkv" },
  { id: "watermark", label: "Watermark Logo", accept: ".png,.webp,.jpg,.jpeg,.svg" },
];

const SUBTITLE_PRESET_OPTIONS: { id: SubtitlePreset; label: string }[] = [
  { id: "hormozi", label: "Hormozi Bold" },
  { id: "ali_abdaal", label: "Ali Abdaal Clean" },
  { id: "minimalis", label: "Minimalis" },
  { id: "karaoke", label: "Karaoke Highlight" },
];

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/40";
const SURFACE = "rounded-xl border border-white/[0.07] bg-[#111114]";
const SUB_SURFACE = "rounded-lg border border-white/[0.06] bg-zinc-900/70";
const INPUT_CLS = `rounded-lg border border-white/[0.08] bg-[#09090B] text-xs text-zinc-100 placeholder-zinc-500 ${FOCUS_RING}`;
const PRIMARY_BTN = `inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-white text-xs font-semibold text-zinc-950 transition-colors hover:bg-zinc-200 disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;
const SECONDARY_BTN = `inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING}`;

export default function LibraryPage() {
  const [activeTab, setActiveTab] = useState<LibraryTab>("assets");

  // Character Lock state
  const [characters, setCharacters] = useState<CharacterProfile[]>([]);
  const [charName, setCharName] = useState("");
  const [personaDesc, setPersonaDesc] = useState("");
  const [settingDesc, setSettingDesc] = useState("");
  const [lightingStyle, setLightingStyle] = useState("");
  const [wardrobeNotes, setWardrobeNotes] = useState("");
  const [savingChar, setSavingChar] = useState(false);

  // Brand Profiles state
  const [brandProfiles, setBrandProfiles] = useState<BrandProfile[]>([]);
  const [brandName, setBrandName] = useState("");
  const [brandWatermark, setBrandWatermark] = useState("");
  const [brandSubtitle, setBrandSubtitle] = useState<SubtitlePreset>("hormozi");
  const [brandHashtags, setBrandHashtags] = useState("");
  const [brandCta, setBrandCta] = useState("");
  const [brandBgm, setBrandBgm] = useState("");
  const [savingBrand, setSavingBrand] = useState(false);
  const [deletingBrandId, setDeletingBrandId] = useState<string | null>(null);

  // Asset Library + Importer state
  const [assets, setAssets] = useState<AssetItem[]>([]);
  const [assetFilter, setAssetFilter] = useState<AssetCategory | "all">("all");
  const [importCategory, setImportCategory] = useState<AssetCategory>("watermark");
  const [importName, setImportName] = useState("");
  const [importing, setImporting] = useState(false);
  const [deletingAssetId, setDeletingAssetId] = useState<string | null>(null);
  const [initingStarter, setInitingStarter] = useState(false);

  // Stock B-Roll Search & Download state
  const [brollProvider, setBrollProvider] = useState<StockBrollProvider>("pexels");
  const [brollQuery, setBrollQuery] = useState("");
  const [brollResults, setBrollResults] = useState<StockBrollResult[]>([]);
  const [searchingBroll, setSearchingBroll] = useState(false);
  const [downloadingBrollId, setDownloadingBrollId] = useState<string | null>(null);

  // 32-Template Catalog Niche Filter
  const [templateNiche, setTemplateNiche] = useState<OverlayNiche>("trading");

  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadLibrary = useCallback(async () => {
    setError(null);
    try {
      const [charRes, assetRes, brandRes] = await Promise.all([
        api.listCharacters(),
        api.listAssets(),
        api.listBrandProfiles().catch(() => ({ profiles: [] })),
      ]);
      setCharacters(charRes.characters);
      setAssets(assetRes.assets);
      setBrandProfiles(brandRes.profiles);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Gagal memuat data Library dari engine lokal.",
      );
    }
  }, []);

  useEffect(() => {
    void loadLibrary();
  }, [loadLibrary]);

  async function handleCreateCharacter(e: React.FormEvent) {
    e.preventDefault();
    if (!charName.trim() || !personaDesc.trim() || !settingDesc.trim()) return;
    setSavingChar(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.createCharacter({
        name: charName.trim(),
        persona_description: personaDesc.trim(),
        setting_description: settingDesc.trim(),
        lighting_style: lightingStyle.trim(),
        wardrobe_notes: wardrobeNotes.trim(),
      });
      setCharacters((prev) => [created, ...prev]);
      setCharName("");
      setPersonaDesc("");
      setSettingDesc("");
      setLightingStyle("");
      setWardrobeNotes("");
      setNotice(`Profil karakter "${created.name}" tersimpan dan siap dikunci di Affiliate.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan profil karakter.");
    } finally {
      setSavingChar(false);
    }
  }

  async function handleDeleteCharacter(id: string) {
    setError(null);
    setNotice(null);
    try {
      await api.deleteCharacter(id);
      setCharacters((prev) => prev.filter((item) => item.id !== id));
      setNotice("Profil karakter berhasil dihapus.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus profil karakter.");
    }
  }

  async function handleCreateBrand(e: React.FormEvent) {
    e.preventDefault();
    if (!brandName.trim()) return;
    setSavingBrand(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.createBrandProfile({
        name: brandName.trim(),
        watermark_path: brandWatermark || null,
        subtitle_preset: brandSubtitle,
        default_hashtags: brandHashtags.trim(),
        default_cta: brandCta.trim(),
        bgm_path: brandBgm || null,
      });
      setBrandProfiles((prev) => [created, ...prev]);
      setBrandName("");
      setBrandWatermark("");
      setBrandSubtitle("hormozi");
      setBrandHashtags("");
      setBrandCta("");
      setBrandBgm("");
      setNotice(`Brand Kit "${created.name}" siap diterapkan 1-klik di Reelo Studio.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat Brand Kit.");
    } finally {
      setSavingBrand(false);
    }
  }

  async function handleDeleteBrand(id: string) {
    setDeletingBrandId(id);
    setError(null);
    setNotice(null);
    try {
      await api.deleteBrandProfile(id);
      setBrandProfiles((prev) => prev.filter((p) => p.id !== id));
      setNotice("Brand Kit berhasil dihapus.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus Brand Kit.");
    } finally {
      setDeletingBrandId(null);
    }
  }

  async function handleInitStarterPack() {
    setInitingStarter(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.initStarterPack();
      await loadLibrary();
      setNotice(`Starter Pack CC0 siap (${res.assets.length} aset SFX/BGM/Lottie bawaan).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menginisialisasi Starter Pack CC0.");
    } finally {
      setInitingStarter(false);
    }
  }

  async function handleImportAsset(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.importAsset(importCategory, file, importName.trim() || undefined);
      setAssets((prev) => [created, ...prev]);
      setImportName("");
      setNotice(`Aset "${created.name}" (${created.category}) berhasil diimpor ke library lokal.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengimpor aset lokal.");
    } finally {
      setImporting(false);
      e.target.value = "";
    }
  }

  async function handleDeleteAsset(asset: AssetItem) {
    setDeletingAssetId(asset.id);
    setError(null);
    setNotice(null);
    try {
      await deleteAsset(asset.id);
      setAssets((prev) => prev.filter((item) => item.id !== asset.id));
      setNotice(`Aset "${asset.name}" berhasil dihapus dari library lokal.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus aset.");
    } finally {
      setDeletingAssetId(null);
    }
  }

  async function handleSearchBroll(e: React.FormEvent) {
    e.preventDefault();
    if (!brollQuery.trim()) return;
    setSearchingBroll(true);
    setError(null);
    try {
      const res = await api.searchStockBroll(brollQuery.trim(), brollProvider);
      setBrollResults(res.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mencari stock B-Roll.");
      setBrollResults([]);
    } finally {
      setSearchingBroll(false);
    }
  }

  async function handleDownloadStockBroll(item: StockBrollResult) {
    if (!item.download_url) return;
    const key = `${item.provider}-${item.id}`;
    setDownloadingBrollId(key);
    setError(null);
    setNotice(null);
    try {
      const saved = await api.downloadStockBroll(item.download_url, item.title);
      setAssets((prev) => [saved, ...prev]);
      setNotice(`B-Roll "${saved.name}" berhasil diunduh ke Library lokal dan siap dipakai di Studio!`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengunduh B-Roll ke Library.");
    } finally {
      setDownloadingBrollId(null);
    }
  }

  const filteredAssets =
    assetFilter === "all" ? assets : assets.filter((item) => item.category === assetFilter);
  const watermarkAssets = assets.filter((a) => a.category === "watermark");
  const bgmAssets = assets.filter((a) => a.category === "bgm");

  const activeCategorySpec =
    ASSET_CATEGORIES.find((c) => c.id === importCategory) ?? ASSET_CATEGORIES[0];
  const visibleTemplates = getTemplatesByNiche(templateNiche);

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-white">
            Brand &amp; Asset Manager
          </h1>
          <p className="mt-1 text-xs text-zinc-400">
            Kelola aset media lokal, unduh Stock B-Roll, atur Brand Kits 1-klik, dan kunci Karakter Affiliate.
          </p>
        </div>

        <button
          type="button"
          disabled={initingStarter}
          onClick={() => void handleInitStarterPack()}
          className={`${PRIMARY_BTN} px-3.5 py-2`}
        >
          {initingStarter ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Package className="h-3.5 w-3.5" />
          )}
          {initingStarter ? "Menyiapkan Starter Pack..." : "Starter Pack CC0"}
        </button>
      </header>

      {/* 3-Tab Segmented Switcher */}
      <nav
        aria-label="Tab Library"
        className="grid grid-cols-1 gap-1 rounded-xl border border-white/[0.07] bg-[#111114] p-1 sm:grid-cols-3"
      >
        {(
          [
            {
              id: "assets" as const,
              label: "Aset Media & B-Roll",
              count: assets.length,
              icon: Film,
            },
            {
              id: "brands" as const,
              label: "Brand Kits",
              count: brandProfiles.length,
              icon: Palette,
            },
            {
              id: "characters" as const,
              label: "Karakter Lock",
              count: characters.length,
              icon: UserCheck,
            },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-xs transition-colors ${FOCUS_RING} ${
                isActive
                  ? "bg-white font-semibold text-zinc-950"
                  : "font-medium text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
              }`}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{tab.label}</span>
              <span
                className={`rounded-md px-1.5 py-0.5 text-[10px] font-medium tabular-nums ${
                  isActive ? "bg-zinc-950/10 text-zinc-900" : "bg-zinc-800 text-zinc-400"
                }`}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </nav>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-300">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
          <span>{notice}</span>
        </div>
      )}

      {/* TAB 1: ASET MEDIA & B-ROLL */}
      {activeTab === "assets" && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Local Importer & Asset List */}
            <section className={`${SURFACE} p-5 lg:col-span-6`}>
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Upload className="h-4 w-4 text-zinc-300" />
                  <h2 className="text-sm font-semibold text-white">
                    Aset Media Lokal ({assets.length})
                  </h2>
                </div>
              </div>

              <div className={`${SUB_SURFACE} mb-4 space-y-2.5 p-3.5`}>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <label className="block text-[11px] text-zinc-400">
                    Kategori Aset
                    <select
                      value={importCategory}
                      onChange={(e) => setImportCategory(e.target.value as AssetCategory)}
                      className={`mt-1 w-full cursor-pointer px-2.5 py-2 ${INPUT_CLS}`}
                    >
                      {ASSET_CATEGORIES.map((cat) => (
                        <option key={cat.id} value={cat.id}>
                          {cat.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-[11px] text-zinc-400">
                    Nama Aset (Opsional)
                    <input
                      type="text"
                      value={importName}
                      onChange={(e) => setImportName(e.target.value)}
                      placeholder="cth: Logo Brand PNG"
                      className={`mt-1 w-full px-2.5 py-2 ${INPUT_CLS}`}
                    />
                  </label>
                </div>

                <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.12] bg-[#09090B]/80 px-4 py-3 text-xs text-zinc-300 transition-colors hover:border-white/30 hover:text-white">
                  {importing ? (
                    <Loader2 className="h-4 w-4 animate-spin text-amber-400" />
                  ) : (
                    <Upload className="h-4 w-4 text-zinc-400" />
                  )}
                  <span>
                    {importing
                      ? "Mengimpor aset..."
                      : `Pilih file ${activeCategorySpec.label} (${activeCategorySpec.accept})`}
                  </span>
                  <input
                    type="file"
                    accept={activeCategorySpec.accept}
                    onChange={handleImportAsset}
                    disabled={importing}
                    className="hidden"
                  />
                </label>
              </div>

              <div className="mb-3 flex flex-wrap gap-1.5">
                {(["all", "sfx", "bgm", "lottie", "broll", "watermark"] as const).map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setAssetFilter(cat)}
                    className={`cursor-pointer rounded-md px-2.5 py-1 text-[11px] font-medium uppercase transition-colors ${FOCUS_RING} ${
                      assetFilter === cat
                        ? "bg-white text-zinc-950 font-semibold"
                        : "border border-white/[0.06] bg-zinc-900/70 text-zinc-400 hover:text-white"
                    }`}
                  >
                    {cat === "all" ? "Semua" : cat}
                  </button>
                ))}
              </div>

              {filteredAssets.length === 0 ? (
                <div className="rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 py-10 text-center text-xs text-zinc-500">
                  Belum ada aset pada kategori ini. Klik{" "}
                  <strong className="text-zinc-200">Starter Pack CC0</strong> atau unggah file lokal.
                </div>
              ) : (
                <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
                  {filteredAssets.map((asset) => {
                    const isAudio = asset.category === "sfx" || asset.category === "bgm";
                    const isWatermark = asset.category === "watermark";
                    return (
                      <div
                        key={asset.id}
                        className={`${SUB_SURFACE} px-3 py-2.5 text-xs transition-colors hover:border-white/[0.12]`}
                      >
                        <div className="flex items-center justify-between gap-2.5">
                          <div className="flex min-w-0 flex-1 items-center gap-2.5">
                            {isWatermark && (
                              <img
                                src={mediaStreamUrl(asset.file_path)}
                                alt={`Preview watermark ${asset.name}`}
                                className="h-10 w-10 shrink-0 rounded-md border border-white/[0.08] bg-[#09090B] object-contain p-1"
                              />
                            )}
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5">
                                <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] font-medium uppercase text-zinc-300">
                                  {asset.category}
                                </span>
                                <span className="truncate font-medium text-white">
                                  {asset.name}
                                </span>
                                {asset.is_starter && (
                                  <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium text-emerald-400">
                                    CC0
                                  </span>
                                )}
                              </div>
                              <div className="mt-0.5 truncate font-mono text-[10px] text-zinc-500">
                                {asset.file_path}
                              </div>
                            </div>
                          </div>

                          {!asset.is_starter && (
                            <button
                              type="button"
                              disabled={deletingAssetId === asset.id}
                              onClick={() => void handleDeleteAsset(asset)}
                              aria-label={`Hapus aset ${asset.name}`}
                              title="Hapus aset"
                              className={`inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md border border-white/[0.08] bg-[#111114] text-zinc-400 transition-colors hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-400 disabled:opacity-50 ${FOCUS_RING}`}
                            >
                              {deletingAssetId === asset.id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Trash2 className="h-3.5 w-3.5" />
                              )}
                            </button>
                          )}
                        </div>

                        {isAudio && (
                          <audio
                            controls
                            preload="none"
                            src={mediaStreamUrl(asset.file_path)}
                            className="mt-2 h-8 w-full"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Stock B-Roll Search + Download to Library */}
            <section className={`${SURFACE} p-5 lg:col-span-6`}>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Film className="h-4 w-4 text-violet-400" />
                  <h2 className="text-sm font-semibold text-white">
                    Stock B-Roll Search (Pexels / Pixabay)
                  </h2>
                </div>
                <span className="text-[11px] text-zinc-500">1-Klik Unduh ke Library</span>
              </div>

              <form onSubmit={handleSearchBroll} className="mb-4 flex flex-wrap gap-2">
                <select
                  value={brollProvider}
                  onChange={(e) => setBrollProvider(e.target.value as StockBrollProvider)}
                  className={`cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="pexels">Pexels Video</option>
                  <option value="pixabay">Pixabay Video</option>
                </select>
                <div className="relative min-w-[180px] flex-1">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-zinc-500" />
                  <input
                    type="text"
                    value={brollQuery}
                    onChange={(e) => setBrollQuery(e.target.value)}
                    placeholder="cth: coffee pouring, city night, workspace..."
                    className={`w-full py-2 pl-9 pr-3 ${INPUT_CLS}`}
                  />
                </div>
                <button
                  type="submit"
                  disabled={searchingBroll || !brollQuery.trim()}
                  className={`${PRIMARY_BTN} px-4 py-2`}
                >
                  {searchingBroll ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Search className="h-3.5 w-3.5" />
                  )}
                  Cari
                </button>
              </form>

              {brollResults.length === 0 ? (
                <div className="rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 py-14 text-center text-xs text-zinc-500">
                  Masukkan kata kunci B-Roll (pastikan API key Pexels/Pixabay sudah diisi di Pengaturan).
                </div>
              ) : (
                <div className="grid max-h-[420px] grid-cols-1 gap-3 overflow-y-auto pr-1 sm:grid-cols-2">
                  {brollResults.map((item) => {
                    const key = `${item.provider}-${item.id}`;
                    const isDownloading = downloadingBrollId === key;
                    return (
                      <div
                        key={key}
                        className={`${SUB_SURFACE} flex flex-col justify-between p-3 text-xs transition-colors hover:border-white/[0.12]`}
                      >
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate font-semibold text-white">{item.title}</span>
                            <span className="shrink-0 rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-zinc-300">
                              {item.duration.toFixed(0)}s
                            </span>
                          </div>
                          <div className="mt-1 text-[10px] uppercase text-zinc-500">
                            {item.provider}
                          </div>
                        </div>

                        <div className="mt-3 flex items-center justify-between gap-2">
                          {item.download_url && (
                            <button
                              type="button"
                              disabled={isDownloading}
                              onClick={() => void handleDownloadStockBroll(item)}
                              className={`${PRIMARY_BTN} flex-1 px-2.5 py-1.5 text-[11px]`}
                            >
                              {isDownloading ? (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              ) : (
                                <Download className="h-3 w-3" />
                              )}
                              {isDownloading ? "Mengunduh..." : "Unduh ke Library"}
                            </button>
                          )}
                          {item.download_url && (
                            <a
                              href={item.download_url}
                              target="_blank"
                              rel="noreferrer"
                              aria-label={`Buka MP4 ${item.title}`}
                              className={`${SECONDARY_BTN} h-7 w-7 shrink-0 p-0`}
                            >
                              <ExternalLink className="h-3.5 w-3.5" />
                            </a>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>

          {/* 32 Motion Graphic Templates Reference */}
          <section className={`${SURFACE} p-5`}>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-violet-400" />
                <h2 className="text-sm font-semibold text-white">
                  Katalog 32 Template Motion Graphic Remotion
                </h2>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {MOTION_TEMPLATE_NICHES.map((niche) => (
                  <button
                    key={niche.id}
                    type="button"
                    onClick={() => setTemplateNiche(niche.id)}
                    className={`cursor-pointer rounded-lg px-3 py-1.5 text-xs transition-colors ${FOCUS_RING} ${
                      templateNiche === niche.id
                        ? "bg-white font-semibold text-zinc-950"
                        : "border border-white/[0.06] bg-zinc-900/70 font-medium text-zinc-400 hover:text-white"
                    }`}
                  >
                    {niche.label} (8)
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
              {visibleTemplates.map((tpl) => (
                <div
                  key={tpl.id}
                  className={`${SUB_SURFACE} p-4 transition-colors hover:border-white/[0.12]`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] font-medium text-zinc-400">
                      {tpl.id}
                    </span>
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: tpl.defaultAccent }}
                    />
                  </div>
                  <div className="mt-1.5 text-xs font-semibold text-white">{tpl.label}</div>
                  <p className="mt-1 text-[11px] leading-relaxed text-zinc-400">
                    {tpl.description}
                  </p>
                  <div className="mt-3 rounded-md border border-white/[0.06] bg-[#111114] px-3 py-2 text-xs">
                    <div className="text-[10px] text-zinc-500">{tpl.badgeLabel}</div>
                    <div className="font-medium text-zinc-200">{tpl.defaultTitle}</div>
                    <div className="font-bold" style={{ color: tpl.defaultAccent }}>
                      {tpl.defaultValue}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* TAB 2: BRAND KITS CRUD */}
      {activeTab === "brands" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <section className={`${SURFACE} p-5 lg:col-span-5`}>
            <div className="mb-4 flex items-center gap-2">
              <Palette className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold text-white">Buat Brand Kit Baru</h2>
            </div>

            <form onSubmit={handleCreateBrand} className="space-y-3">
              <label className="block text-xs text-zinc-400">
                Nama Brand / Klien
                <input
                  type="text"
                  required
                  value={brandName}
                  onChange={(e) => setBrandName(e.target.value)}
                  placeholder="cth: Brand Kopi Lokal — Reels Clean"
                  className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                />
              </label>

              <label className="block text-xs text-zinc-400">
                Preset Subtitle Default
                <select
                  value={brandSubtitle}
                  onChange={(e) => setBrandSubtitle(e.target.value as SubtitlePreset)}
                  className={`mt-1 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  {SUBTITLE_PRESET_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs text-zinc-400">
                Watermark Default (dari Library)
                <select
                  value={brandWatermark}
                  onChange={(e) => setBrandWatermark(e.target.value)}
                  className={`mt-1 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="">— Tanpa Watermark —</option>
                  {watermarkAssets.map((wm) => (
                    <option key={wm.id} value={wm.file_path}>
                      {wm.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs text-zinc-400">
                Custom BGM Default (dari Library)
                <select
                  value={brandBgm}
                  onChange={(e) => setBrandBgm(e.target.value)}
                  className={`mt-1 w-full cursor-pointer px-3 py-2 ${INPUT_CLS}`}
                >
                  <option value="">— BGM Bawaan / Tanpa Custom BGM —</option>
                  {bgmAssets.map((bgm) => (
                    <option key={bgm.id} value={bgm.file_path}>
                      {bgm.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs text-zinc-400">
                Default Hashtags
                <input
                  type="text"
                  value={brandHashtags}
                  onChange={(e) => setBrandHashtags(e.target.value)}
                  placeholder="#kopilokal #reelsindonesia #fyp"
                  className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                />
              </label>

              <label className="block text-xs text-zinc-400">
                Default CTA
                <input
                  type="text"
                  value={brandCta}
                  onChange={(e) => setBrandCta(e.target.value)}
                  placeholder="Klik keranjang kuning sekarang!"
                  className={`mt-1 w-full px-3 py-2 ${INPUT_CLS}`}
                />
              </label>

              <button
                type="submit"
                disabled={savingBrand || !brandName.trim()}
                className={`${PRIMARY_BTN} w-full px-4 py-2.5`}
              >
                <Plus className="h-3.5 w-3.5" />
                {savingBrand ? "Menyimpan..." : "Simpan Brand Kit"}
              </button>
            </form>
          </section>

          <section className={`${SURFACE} p-5 lg:col-span-7`}>
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">
                Daftar Brand Kits ({brandProfiles.length})
              </h2>
              <span className="text-[11px] text-zinc-500">
                Terapkan 1-klik di Reelo Studio
              </span>
            </div>

            {brandProfiles.length === 0 ? (
              <div className="rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 py-14 text-center text-xs text-zinc-500">
                Belum ada Brand Kit. Buat satu di sebelah kiri agar watermark, subtitle, dan BGM bisa diterapkan 1-klik di Studio.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {brandProfiles.map((profile) => (
                  <div
                    key={profile.id}
                    className={`${SUB_SURFACE} flex flex-col justify-between p-4 text-xs transition-colors hover:border-white/[0.12]`}
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="text-sm font-semibold text-white">{profile.name}</h3>
                        <button
                          type="button"
                          disabled={deletingBrandId === profile.id}
                          onClick={() => void handleDeleteBrand(profile.id)}
                          aria-label={`Hapus brand ${profile.name}`}
                          className={`inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md border border-white/[0.08] bg-[#111114] text-zinc-400 transition-colors hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-400 disabled:opacity-50 ${FOCUS_RING}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      <div className="mt-2 flex flex-wrap gap-1.5">
                        <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium uppercase text-emerald-400">
                          {profile.subtitle_preset}
                        </span>
                        {profile.watermark_path && (
                          <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] font-medium text-zinc-300">
                            Watermark
                          </span>
                        )}
                        {profile.bgm_path && (
                          <span className="rounded bg-violet-500/15 px-2 py-0.5 text-[10px] font-medium text-violet-400">
                            Custom BGM
                          </span>
                        )}
                      </div>
                    </div>

                    {(profile.default_cta || profile.default_hashtags) && (
                      <div className="mt-3 space-y-1 border-t border-white/[0.06] pt-2.5">
                        {profile.default_cta && (
                          <div className="text-zinc-300">
                            <span className="text-zinc-500">CTA: </span>
                            {profile.default_cta}
                          </div>
                        )}
                        {profile.default_hashtags && (
                          <div className="truncate font-mono text-[11px] text-violet-400">
                            {profile.default_hashtags}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 3: KARAKTER LOCK */}
      {activeTab === "characters" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <section className={`${SURFACE} p-5 lg:col-span-5`}>
            <div className="mb-4 flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold text-white">
                Buat Character &amp; Setting Lock
              </h2>
            </div>

            <form onSubmit={handleCreateCharacter} className="space-y-3">
              <input
                type="text"
                required
                value={charName}
                onChange={(e) => setCharName(e.target.value)}
                placeholder="Nama Profil Karakter (cth: Host Review Gadget Minimalis)"
                className={`w-full px-3 py-2 ${INPUT_CLS}`}
              />
              <textarea
                rows={3}
                required
                value={personaDesc}
                onChange={(e) => setPersonaDesc(e.target.value)}
                placeholder="Deskripsi Persona (usia, gaya bicara, ekspresi...)"
                className={`w-full p-2.5 ${INPUT_CLS}`}
              />
              <textarea
                rows={3}
                required
                value={settingDesc}
                onChange={(e) => setSettingDesc(e.target.value)}
                placeholder="Deskripsi Setting (ruangan, meja kayu, latar...)"
                className={`w-full p-2.5 ${INPUT_CLS}`}
              />
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                <input
                  type="text"
                  value={lightingStyle}
                  onChange={(e) => setLightingStyle(e.target.value)}
                  placeholder="Lighting (cth: natural window)"
                  className={`w-full px-3 py-2 ${INPUT_CLS}`}
                />
                <input
                  type="text"
                  value={wardrobeNotes}
                  onChange={(e) => setWardrobeNotes(e.target.value)}
                  placeholder="Wardrobe (cth: linen sage)"
                  className={`w-full px-3 py-2 ${INPUT_CLS}`}
                />
              </div>
              <button
                type="submit"
                disabled={savingChar}
                className={`${PRIMARY_BTN} w-full px-4 py-2.5`}
              >
                <Plus className="h-3.5 w-3.5" />
                {savingChar ? "Menyimpan..." : "Simpan Karakter Lock"}
              </button>
            </form>
          </section>

          <section className={`${SURFACE} p-5 lg:col-span-7`}>
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">
                Daftar Karakter Terkunci ({characters.length})
              </h2>
              <span className="text-[11px] text-zinc-500">SQLite Lokal</span>
            </div>

            {characters.length === 0 ? (
              <div className="rounded-lg border border-dashed border-white/[0.08] bg-zinc-900/40 py-14 text-center text-xs text-zinc-500">
                Belum ada Karakter Lock. Buat satu di sebelah kiri untuk menjaga konsistensi wajah &amp; latar di Affiliate Ad Lab.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {characters.map((profile) => (
                  <div
                    key={profile.id}
                    className={`${SUB_SURFACE} p-4 transition-colors hover:border-white/[0.12]`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-sm font-semibold text-white">{profile.name}</h3>
                      <button
                        type="button"
                        onClick={() => void handleDeleteCharacter(profile.id)}
                        className={`inline-flex h-7 w-7 shrink-0 cursor-pointer items-center justify-center rounded-md border border-white/[0.08] bg-[#111114] text-zinc-400 transition-colors hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-400 ${FOCUS_RING}`}
                        title="Hapus profil"
                        aria-label={`Hapus karakter ${profile.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-zinc-300">
                      <span className="text-zinc-500">Persona: </span>
                      {profile.persona_description}
                    </p>
                    <p className="mt-1.5 text-xs leading-relaxed text-zinc-300">
                      <span className="text-zinc-500">Setting: </span>
                      {profile.setting_description}
                    </p>
                    {(profile.lighting_style || profile.wardrobe_notes) && (
                      <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-zinc-400">
                        {profile.lighting_style && (
                          <span className="rounded bg-zinc-800 px-2 py-0.5">
                            Lighting: {profile.lighting_style}
                          </span>
                        )}
                        {profile.wardrobe_notes && (
                          <span className="rounded bg-zinc-800 px-2 py-0.5">
                            Wardrobe: {profile.wardrobe_notes}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
