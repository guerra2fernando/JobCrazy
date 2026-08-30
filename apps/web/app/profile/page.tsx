"use client";

import { useEffect, useRef, useState } from "react";
import { profileApi, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Save,
  Download,
  CheckCircle2,
  Upload,
  AlertTriangle,
} from "lucide-react";

// ── Types ────────────────────────────────────────────────────────────────────

type Profile = {
  user_id: string;
  full_name?: string | null;
  headline?: string | null;
  summary?: string | null;
  location?: string | null;
  email?: string | null;
  phone?: string | null;
  linkedin_url?: string | null;
  github_url?: string | null;
  portfolio_url?: string | null;
  target_titles?: string[] | null;
  target_locations?: string[] | null;
  target_salary_min?: number | null;
  target_salary_max?: number | null;
};

type FormState = Omit<Profile, "target_titles" | "target_locations"> & {
  target_titles_str: string;
  target_locations_str: string;
};

// Shape of the parsed document returned by /upload-resume
type ParsedProfile = {
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  summary?: string | null;
  linkedin_url?: string | null;
  github_url?: string | null;
  portfolio_url?: string | null;
  skills?: string[] | null;
  work_experiences?: unknown[] | null;
  education?: unknown[] | null;
  certifications?: unknown[] | null;
  preferences?: {
    target_titles?: string[] | null;
    desired_locations?: string[] | null;
    min_salary?: number | null;
    max_salary?: number | null;
    work_authorization?: {
      status?: string | null;
      requires_sponsorship?: boolean | null;
    } | null;
  } | null;
};

// ── Helpers ──────────────────────────────────────────────────────────────────

function toForm(p: Profile): FormState {
  return {
    ...p,
    target_titles_str: (p.target_titles ?? []).join(", "),
    target_locations_str: (p.target_locations ?? []).join(", "),
  };
}

function fromForm(f: FormState): Partial<Profile> {
  const { target_titles_str, target_locations_str, ...rest } = f;
  return {
    ...rest,
    target_titles: target_titles_str
      ? target_titles_str.split(",").map((s) => s.trim()).filter(Boolean)
      : [],
    target_locations: target_locations_str
      ? target_locations_str.split(",").map((s) => s.trim()).filter(Boolean)
      : [],
  };
}

function applyParsed(current: FormState, parsed: ParsedProfile): FormState {
  const prefs = parsed.preferences ?? {};
  return {
    ...current,
    full_name: parsed.full_name ?? current.full_name,
    email: parsed.email ?? current.email,
    phone: parsed.phone ?? current.phone,
    location: parsed.location ?? current.location,
    summary: parsed.summary ?? current.summary,
    linkedin_url: parsed.linkedin_url ?? current.linkedin_url,
    github_url: parsed.github_url ?? current.github_url,
    portfolio_url: parsed.portfolio_url ?? current.portfolio_url,
    target_titles_str: prefs.target_titles?.length
      ? prefs.target_titles.join(", ")
      : current.target_titles_str,
    target_locations_str: prefs.desired_locations?.length
      ? prefs.desired_locations.join(", ")
      : current.target_locations_str,
    target_salary_min:
      prefs.min_salary != null ? prefs.min_salary : current.target_salary_min,
    target_salary_max:
      prefs.max_salary != null ? prefs.max_salary : current.target_salary_max,
  };
}

// ── Component ─────────────────────────────────────────────────────────────────

export default function ProfilePage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [form, setForm] = useState<FormState>({
    user_id: "",
    full_name: "",
    headline: "",
    summary: "",
    location: "",
    email: "",
    phone: "",
    linkedin_url: "",
    github_url: "",
    portfolio_url: "",
    target_salary_min: null,
    target_salary_max: null,
    target_titles_str: "",
    target_locations_str: "",
  });

  // Resume import state
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [parsedData, setParsedData] = useState<ParsedProfile | null>(null);
  const [parseWarnings, setParseWarnings] = useState<string[]>([]);
  const [dialogOpen, setDialogOpen] = useState(false);

  const successTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  function showSuccess(msg: string) {
    setSuccess(msg);
    if (successTimer.current) clearTimeout(successTimer.current);
    successTimer.current = setTimeout(() => setSuccess(""), 3000);
  }

  useEffect(() => {
    profileApi
      .get()
      .then((p) => setForm(toForm(p as Profile)))
      .catch((e) =>
        setError(e instanceof ApiError ? e.message : "Failed to load profile")
      )
      .finally(() => setLoading(false));
  }, []);

  function set<K extends keyof FormState>(k: K, v: FormState[K]) {
    setForm((prev) => ({ ...prev, [k]: v }));
  }

  async function save() {
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const updated = (await profileApi.update(fromForm(form))) as Profile;
      setForm(toForm(updated));
      showSuccess("Profile saved.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Save failed");
    }
    setSaving(false);
  }

  async function exportCanonical() {
    setExporting(true);
    setError("");
    try {
      const res = await profileApi.exportCanonical();
      showSuccess(`Exported to ${res.s3_uri}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Export failed");
    }
    setExporting(false);
  }

  // ── Resume import handlers ─────────────────────────────────────────────────

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0] ?? null;
    setSelectedFile(file);
    setUploadError("");
  }

  async function handleUpload() {
    if (!selectedFile) return;
    setUploading(true);
    setUploadError("");
    try {
      const result = await profileApi.uploadResume(selectedFile);
      setParsedData(result.parsed as ParsedProfile);
      setParseWarnings(result.warnings ?? []);
      setDialogOpen(true);
    } catch (e) {
      setUploadError(e instanceof ApiError ? e.message : "Upload failed");
    }
    setUploading(false);
  }

  function handleApplyParsed() {
    if (!parsedData) return;
    setForm((prev) => applyParsed(prev, parsedData));
    setDialogOpen(false);
    setParsedData(null);
    setSelectedFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    showSuccess("Parsed data applied — review the fields, then save.");
  }

  function handleDialogCancel() {
    setDialogOpen(false);
    setParsedData(null);
    setParseWarnings([]);
  }

  // ── Loading state ──────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-40 bg-slate-800" />
        <Skeleton className="h-60 w-full bg-slate-800 rounded-xl" />
      </div>
    );
  }

  // ── Diff summary for dialog ────────────────────────────────────────────────

  const parsed = parsedData;
  const workCount = parsed?.work_experiences?.length ?? 0;
  const skillCount = parsed?.skills?.length ?? 0;
  const eduCount = parsed?.education?.length ?? 0;
  const certCount = parsed?.certifications?.length ?? 0;

  return (
    <div className="space-y-6 max-w-2xl">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-white">Profile</h1>
        <div className="flex gap-2">
          <Button
            onClick={exportCanonical}
            disabled={exporting}
            variant="outline"
            size="sm"
            className="border-slate-700 text-slate-300 hover:border-cyan-500 text-xs"
          >
            <Download className="w-3.5 h-3.5 mr-1.5" />
            {exporting ? "Exporting…" : "Export to S3"}
          </Button>
          <Button
            onClick={save}
            disabled={saving}
            size="sm"
            className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs"
          >
            <Save className="w-3.5 h-3.5 mr-1.5" />
            {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>

      {/* Global alerts */}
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

      {/* ── Import from Resume card ─────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 p-2 bg-cyan-500/10 rounded-lg">
            <Upload className="w-4 h-4 text-cyan-400" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">
              Import from Resume
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Upload a PDF, TXT, or Markdown file to auto-fill your profile.
            </p>
          </div>
        </div>

        {/* Hidden file input */}
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.txt,.md"
          className="hidden"
          onChange={handleFileChange}
        />

        <div className="flex items-center gap-3 flex-wrap">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
            className="border-slate-700 text-slate-300 hover:border-cyan-500 text-xs"
          >
            Choose File
          </Button>

          {selectedFile && (
            <>
              <span className="text-xs text-slate-300 truncate max-w-[200px]">
                {selectedFile.name}
              </span>
              <Button
                type="button"
                size="sm"
                onClick={handleUpload}
                disabled={uploading}
                className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs"
              >
                <Upload className="w-3.5 h-3.5 mr-1.5" />
                {uploading ? "Parsing…" : "Upload & Parse"}
              </Button>
            </>
          )}
        </div>

        {uploadError && (
          <Alert className="border-red-500/30 bg-red-500/10">
            <AlertDescription className="text-red-400 text-xs">
              {uploadError}
            </AlertDescription>
          </Alert>
        )}
      </div>

      {/* ── Parsed data review dialog ─────────────────────────────────────────── */}
      <Dialog open={dialogOpen} onOpenChange={(open) => !open && handleDialogCancel()}>
        <DialogContent className="bg-slate-900 border border-slate-800 text-white max-w-md">
          <DialogHeader>
            <DialogTitle className="text-white">Review parsed data</DialogTitle>
          </DialogHeader>

          {parsed && (
            <div className="space-y-4 py-1">
              {/* What was found */}
              <div className="space-y-2">
                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                  Found
                </p>
                <ul className="space-y-1 text-sm text-slate-300">
                  {parsed.full_name && (
                    <li>
                      <span className="text-slate-500">Name:</span>{" "}
                      {parsed.full_name}
                    </li>
                  )}
                  {parsed.email && (
                    <li>
                      <span className="text-slate-500">Email:</span>{" "}
                      {parsed.email}
                    </li>
                  )}
                  {parsed.phone && (
                    <li>
                      <span className="text-slate-500">Phone:</span>{" "}
                      {parsed.phone}
                    </li>
                  )}
                  {parsed.location && (
                    <li>
                      <span className="text-slate-500">Location:</span>{" "}
                      {parsed.location}
                    </li>
                  )}
                  {workCount > 0 && (
                    <li>
                      <span className="text-slate-500">Work experience:</span>{" "}
                      {workCount} position{workCount !== 1 ? "s" : ""}
                    </li>
                  )}
                  {skillCount > 0 && (
                    <li>
                      <span className="text-slate-500">Skills:</span>{" "}
                      {skillCount} detected
                    </li>
                  )}
                  {eduCount > 0 && (
                    <li>
                      <span className="text-slate-500">Education:</span>{" "}
                      {eduCount} entr{eduCount !== 1 ? "ies" : "y"}
                    </li>
                  )}
                  {certCount > 0 && (
                    <li>
                      <span className="text-slate-500">Certifications:</span>{" "}
                      {certCount}
                    </li>
                  )}
                </ul>
              </div>

              {/* Warnings */}
              {parseWarnings.length > 0 && (
                <div className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-3 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-400 uppercase tracking-wider">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Warnings
                  </div>
                  <ul className="space-y-1">
                    {parseWarnings.map((w, i) => (
                      <li key={i} className="text-xs text-amber-300">
                        {w}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <p className="text-xs text-slate-500">
                Fields will be populated but not saved until you click Save.
              </p>
            </div>
          )}

          <DialogFooter className="gap-2 sm:gap-2 flex-col sm:flex-row">
            <Button
              variant="outline"
              size="sm"
              onClick={handleDialogCancel}
              className="border-slate-700 text-slate-300 hover:border-slate-500 text-xs"
            >
              Cancel
            </Button>
            <Button
              size="sm"
              onClick={handleApplyParsed}
              className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs"
            >
              Apply to Profile
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ── Personal Info ──────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-5">
        <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
          Personal Info
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <Label className="text-slate-300 text-xs">Full Name</Label>
            <Input
              value={form.full_name ?? ""}
              placeholder="Alex Johnson"
              onChange={(e) => set("full_name", e.target.value || null)}
              className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-slate-300 text-xs">Email</Label>
            <Input
              type="email"
              value={form.email ?? ""}
              placeholder="you@example.com"
              onChange={(e) => set("email", e.target.value || null)}
              className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-slate-300 text-xs">Phone</Label>
            <Input
              value={form.phone ?? ""}
              placeholder="+1 555 000 0000"
              onChange={(e) => set("phone", e.target.value || null)}
              className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-slate-300 text-xs">Location</Label>
            <Input
              value={form.location ?? ""}
              placeholder="San Francisco, CA"
              onChange={(e) => set("location", e.target.value || null)}
              className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
            />
          </div>
        </div>
        <div className="space-y-1.5">
          <Label className="text-slate-300 text-xs">Headline</Label>
          <Input
            value={form.headline ?? ""}
            placeholder="Senior Software Engineer · Full-Stack"
            onChange={(e) => set("headline", e.target.value || null)}
            className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-slate-300 text-xs">Summary</Label>
          <textarea
            value={form.summary ?? ""}
            placeholder="Brief professional summary…"
            onChange={(e) => set("summary", e.target.value || null)}
            rows={4}
            className="w-full bg-slate-950 border border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500 focus:outline-none rounded-md px-3 py-2 text-sm resize-none"
          />
        </div>
      </div>

      {/* ── Online Presence ────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4">
        <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
          Online Presence
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {(["linkedin_url", "github_url", "portfolio_url"] as const).map((k) => (
            <div key={k} className="space-y-1.5">
              <Label className="text-slate-300 text-xs capitalize">
                {k.replace("_url", "").replace("_", " ")}
              </Label>
              <Input
                type="url"
                value={form[k] ?? ""}
                placeholder={`https://${k.replace("_url", "").replace("_", "")}.com/...`}
                onChange={(e) => set(k, e.target.value || null)}
                className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
              />
            </div>
          ))}
        </div>
      </div>

      {/* ── Job Preferences ────────────────────────────────────────────────────── */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4">
        <h2 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
          Job Preferences
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <Label className="text-slate-300 text-xs">Min Salary (USD)</Label>
            <Input
              type="number"
              value={form.target_salary_min ?? ""}
              placeholder="120000"
              onChange={(e) =>
                set(
                  "target_salary_min",
                  e.target.value ? Number(e.target.value) : null
                )
              }
              className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-slate-300 text-xs">Max Salary (USD)</Label>
            <Input
              type="number"
              value={form.target_salary_max ?? ""}
              placeholder="200000"
              onChange={(e) =>
                set(
                  "target_salary_max",
                  e.target.value ? Number(e.target.value) : null
                )
              }
              className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
            />
          </div>
        </div>
        <div className="space-y-1.5">
          <Label className="text-slate-300 text-xs">
            Target Titles (comma-separated)
          </Label>
          <Input
            value={form.target_titles_str}
            placeholder="Software Engineer, Staff Engineer"
            onChange={(e) => set("target_titles_str", e.target.value)}
            className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
          />
        </div>
        <div className="space-y-1.5">
          <Label className="text-slate-300 text-xs">
            Target Locations (comma-separated)
          </Label>
          <Input
            value={form.target_locations_str}
            placeholder="Remote, San Francisco, New York"
            onChange={(e) => set("target_locations_str", e.target.value)}
            className="bg-slate-950 border-slate-700 text-slate-100 placeholder-slate-600 focus:border-cyan-500"
          />
        </div>
      </div>
    </div>
  );
}
