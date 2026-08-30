"use client";

import { useEffect, useRef, useState } from "react";
import { settingsApi, ApiError } from "@/lib/api";
import type { DiscoverySettings, BoardConfig } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Settings, CheckCircle2, Trash2, Plus } from "lucide-react";

const BOARD_SOURCES = ["greenhouse", "lever", "ashby"] as const;
type BoardSource = (typeof BOARD_SOURCES)[number];

const SCHEDULE_OPTIONS: { label: string; value: number | null }[] = [
  { label: "Manual only", value: null },
  { label: "Every 6 hours", value: 6 },
  { label: "Every 12 hours", value: 12 },
  { label: "Daily (24h)", value: 24 },
];

const inputCls =
  "bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none rounded-md px-3 py-2 text-sm w-full border";

export default function SettingsPage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [settings, setSettings] = useState<DiscoverySettings | null>(null);

  // New board row state
  const [newSource, setNewSource] = useState<BoardSource>("greenhouse");
  const [newToken, setNewToken] = useState("");

  const successTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function showSuccess(msg: string) {
    setSuccess(msg);
    if (successTimer.current) clearTimeout(successTimer.current);
    successTimer.current = setTimeout(() => setSuccess(""), 3000);
  }

  useEffect(() => {
    settingsApi
      .getDiscovery()
      .then((data) => setSettings(data))
      .catch((e) =>
        setError(e instanceof ApiError ? e.message : "Failed to load settings")
      )
      .finally(() => setLoading(false));
  }, []);

  async function persist(updated: DiscoverySettings) {
    setSaving(true);
    setError("");
    try {
      const saved = await settingsApi.updateDiscovery(updated);
      setSettings(saved);
      showSuccess("Settings saved.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Save failed");
    }
    setSaving(false);
  }

  function updateSettings(patch: Partial<DiscoverySettings>) {
    if (!settings) return;
    return { ...settings, ...patch };
  }

  // ── Board helpers ──────────────────────────────────────────────────────────
  async function addBoard() {
    if (!settings || !newToken.trim()) return;
    const updated: DiscoverySettings = {
      ...settings,
      board_configs: [
        ...settings.board_configs,
        { source: newSource, board_token: newToken.trim() },
      ],
    };
    setNewToken("");
    await persist(updated);
  }

  async function deleteBoard(idx: number) {
    if (!settings) return;
    const updated: DiscoverySettings = {
      ...settings,
      board_configs: settings.board_configs.filter((_, i) => i !== idx),
    };
    await persist(updated);
  }

  // ── Search helpers ─────────────────────────────────────────────────────────
  function patchSearch(patch: Partial<DiscoverySettings["search_config"]>) {
    if (!settings) return;
    setSettings({
      ...settings,
      search_config: { ...settings.search_config, ...patch },
    });
  }

  async function saveSearch() {
    if (!settings) return;
    await persist(settings);
  }

  // ── Schedule helpers ───────────────────────────────────────────────────────
  function setSchedule(val: number | null) {
    if (!settings) return;
    setSettings({ ...settings, schedule_hours: val });
  }

  async function saveSchedule() {
    if (!settings) return;
    await persist(settings);
  }

  if (loading) {
    return (
      <div className="space-y-4 max-w-2xl">
        <Skeleton className="h-8 w-36 bg-slate-800" />
        <Skeleton className="h-10 w-full bg-slate-800 rounded-xl" />
        <Skeleton className="h-60 w-full bg-slate-800 rounded-xl" />
      </div>
    );
  }

  if (!settings) {
    return (
      <Alert className="border-red-500/30 bg-red-500/10 max-w-2xl">
        <AlertDescription className="text-red-400">
          {error || "Failed to load settings."}
        </AlertDescription>
      </Alert>
    );
  }

  const sc = settings.search_config;

  return (
    <div className="space-y-6 max-w-2xl">
      {/* Page header */}
      <div className="flex items-center gap-3">
        <Settings className="w-6 h-6 text-cyan-400" />
        <h1 className="text-2xl font-bold text-white">Settings</h1>
      </div>

      {/* Alerts */}
      {error && (
        <Alert className="border-red-500/30 bg-red-500/10">
          <AlertDescription className="text-red-400">{error}</AlertDescription>
        </Alert>
      )}
      {success && (
        <div className="flex items-center gap-2 text-emerald-400 text-sm bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-4 py-2.5">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {success}
        </div>
      )}

      <Tabs defaultValue="boards">
        <TabsList className="bg-slate-900 border border-slate-800 p-1 rounded-xl w-full justify-start">
          <TabsTrigger
            value="boards"
            className="data-[state=active]:bg-slate-800 data-[state=active]:text-cyan-400 text-slate-400 rounded-lg text-sm"
          >
            Job Boards
          </TabsTrigger>
          <TabsTrigger
            value="discovery"
            className="data-[state=active]:bg-slate-800 data-[state=active]:text-cyan-400 text-slate-400 rounded-lg text-sm"
          >
            Search Discovery
          </TabsTrigger>
          <TabsTrigger
            value="schedule"
            className="data-[state=active]:bg-slate-800 data-[state=active]:text-cyan-400 text-slate-400 rounded-lg text-sm"
          >
            Schedule
          </TabsTrigger>
        </TabsList>

        {/* ── Tab 1: Job Boards ─────────────────────────────────────────────── */}
        <TabsContent value="boards" className="mt-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
            <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Configured Job Boards
            </h2>

            {settings.board_configs.length === 0 ? (
              <p className="text-sm text-slate-500 py-4 text-center">
                No job boards configured yet.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800">
                      <th className="text-left text-xs font-semibold text-slate-400 uppercase tracking-wider pb-2 pr-4">
                        Source
                      </th>
                      <th className="text-left text-xs font-semibold text-slate-400 uppercase tracking-wider pb-2 pr-4">
                        Board Token
                      </th>
                      <th className="pb-2 w-10" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {settings.board_configs.map((bc: BoardConfig, i) => (
                      <tr key={i} className="group">
                        <td className="py-3 pr-4 text-slate-200 capitalize font-medium">
                          {bc.source}
                        </td>
                        <td className="py-3 pr-4 text-slate-300 font-mono text-xs">
                          {bc.board_token}
                        </td>
                        <td className="py-3">
                          <button
                            onClick={() => deleteBoard(i)}
                            disabled={saving}
                            className="text-slate-600 hover:text-red-400 transition-colors disabled:opacity-40"
                            aria-label="Delete board"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Add new board row */}
            <div className="pt-2 border-t border-slate-800 space-y-3">
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                Add Board
              </h3>
              <div className="flex gap-3 items-end">
                <div className="space-y-1.5 w-40 shrink-0">
                  <Label className="text-slate-300 text-xs">Source</Label>
                  <select
                    value={newSource}
                    onChange={(e) => setNewSource(e.target.value as BoardSource)}
                    className={inputCls}
                  >
                    {BOARD_SOURCES.map((s) => (
                      <option key={s} value={s} className="bg-slate-900">
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5 flex-1">
                  <Label className="text-slate-300 text-xs">Board Token</Label>
                  <Input
                    value={newToken}
                    placeholder="e.g. stripe"
                    onChange={(e) => setNewToken(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && addBoard()}
                    className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
                  />
                </div>
                <Button
                  onClick={addBoard}
                  disabled={saving || !newToken.trim()}
                  size="sm"
                  className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs shrink-0"
                >
                  <Plus className="w-3.5 h-3.5 mr-1.5" />
                  Add
                </Button>
              </div>
            </div>
          </div>
        </TabsContent>

        {/* ── Tab 2: Search Discovery ───────────────────────────────────────── */}
        <TabsContent value="discovery" className="mt-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
            <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Search Discovery
            </h2>

            {/* Master enable toggle */}
            <label className="flex items-center gap-3 cursor-pointer group">
              <div className="relative">
                <input
                  type="checkbox"
                  checked={sc.enabled}
                  onChange={(e) => patchSearch({ enabled: e.target.checked })}
                  className="sr-only peer"
                />
                <div className="w-10 h-6 bg-slate-700 peer-checked:bg-cyan-600 rounded-full transition-colors" />
                <div className="absolute left-1 top-1 w-4 h-4 bg-white rounded-full transition-transform peer-checked:translate-x-4" />
              </div>
              <span className="text-sm font-medium text-slate-200">
                Enable search-based discovery
              </span>
            </label>

            {sc.enabled && (
              <div className="space-y-5 pt-1">
                {/* Provider checkboxes */}
                <div className="space-y-3">
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                    Search Providers
                  </p>
                  {(
                    [
                      { key: "use_serpapi", label: "SerpAPI" },
                      { key: "use_duckduckgo", label: "DuckDuckGo" },
                      { key: "use_google_cse", label: "Google CSE" },
                    ] as { key: keyof typeof sc; label: string }[]
                  ).map(({ key, label }) => (
                    <label
                      key={key}
                      className="flex items-center gap-2.5 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={sc[key] as boolean}
                        onChange={(e) =>
                          patchSearch({ [key]: e.target.checked })
                        }
                        className="w-4 h-4 rounded border-slate-600 bg-slate-950 accent-cyan-500"
                      />
                      <span className="text-sm text-slate-200">{label}</span>
                    </label>
                  ))}
                </div>

                {/* Max results slider */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <Label className="text-slate-300 text-xs">Max Results</Label>
                    <span className="text-sm font-semibold text-cyan-400 tabular-nums">
                      {sc.max_results}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={10}
                    max={200}
                    step={10}
                    value={sc.max_results}
                    onChange={(e) =>
                      patchSearch({ max_results: Number(e.target.value) })
                    }
                    className="w-full h-1.5 bg-slate-700 rounded-full appearance-none cursor-pointer accent-cyan-500"
                  />
                  <div className="flex justify-between text-xs text-slate-600">
                    <span>10</span>
                    <span>200</span>
                  </div>
                </div>

                {/* Keyword override */}
                <div className="space-y-1.5">
                  <Label className="text-slate-300 text-xs">
                    Keyword Override{" "}
                    <span className="text-slate-600 normal-case font-normal">
                      (optional — overrides auto-generated query)
                    </span>
                  </Label>
                  <textarea
                    value={sc.keyword_override ?? ""}
                    placeholder="e.g. Senior TypeScript Engineer Remote"
                    rows={2}
                    onChange={(e) =>
                      patchSearch({
                        keyword_override: e.target.value || null,
                      })
                    }
                    className="w-full bg-slate-950 border border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none rounded-md px-3 py-2 text-sm resize-none"
                  />
                </div>
              </div>
            )}

            <div className="pt-2 flex justify-end">
              <Button
                onClick={saveSearch}
                disabled={saving}
                size="sm"
                className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs"
              >
                {saving ? "Saving…" : "Save"}
              </Button>
            </div>
          </div>
        </TabsContent>

        {/* ── Tab 3: Schedule ───────────────────────────────────────────────── */}
        <TabsContent value="schedule" className="mt-4">
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
            <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Discovery Schedule
            </h2>

            <div className="space-y-3">
              {SCHEDULE_OPTIONS.map(({ label, value }) => (
                <label
                  key={String(value)}
                  className="flex items-center gap-3 cursor-pointer group"
                >
                  <input
                    type="radio"
                    name="schedule"
                    checked={settings.schedule_hours === value}
                    onChange={() => setSchedule(value)}
                    className="w-4 h-4 border-slate-600 bg-slate-950 accent-cyan-500"
                  />
                  <span className="text-sm text-slate-200">{label}</span>
                </label>
              ))}
            </div>

            <p className="text-xs text-slate-500 pt-1">
              Changes take effect immediately for background runs.
            </p>

            <div className="pt-2 flex justify-end">
              <Button
                onClick={saveSchedule}
                disabled={saving}
                size="sm"
                className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs"
              >
                {saving ? "Saving…" : "Save"}
              </Button>
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
