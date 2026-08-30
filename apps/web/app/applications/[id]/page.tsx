"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { applications as appsApi, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ArrowLeft, ShieldCheck, AlertCircle, CheckCircle2, XCircle } from "lucide-react";

type FactCheckItem = { claim: string; verdict: "PASS" | "FAIL" | "UNCERTAIN"; reason?: string | null };

type ApplicationDetail = {
  id?: string | null; job_id: string; status: string;
  cv_markdown?: string | null;
  cover_letter?: string | null;
  fact_check_results?: FactCheckItem[] | null;
  fact_check_passed?: boolean | null;
  created_at?: string | null; updated_at?: string | null;
  job?: { title?: { raw: string } | null; company?: { name: string } | null } | null;
};

const STATUS_COLOR: Record<string, string> = {
  QUEUED: "bg-slate-700 text-slate-300",
  TAILORING: "bg-blue-500/20 text-blue-300",
  VALIDATING: "bg-purple-500/20 text-purple-300",
  PREPARED: "bg-cyan-500/20 text-cyan-300",
  NEEDS_ATTENTION: "bg-amber-500/20 text-amber-300",
  SUBMITTED: "bg-emerald-500/20 text-emerald-300",
  FAILED: "bg-red-500/20 text-red-400",
};

const VERDICT_ICON: Record<string, React.ReactNode> = {
  PASS: <CheckCircle2 className="w-4 h-4 text-emerald-400" />,
  FAIL: <XCircle className="w-4 h-4 text-red-400" />,
  UNCERTAIN: <AlertCircle className="w-4 h-4 text-amber-400" />,
};

export default function ApplicationDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [app, setApp] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"cv" | "cover" | "facts">("cv");

  useEffect(() => {
    appsApi.get(id)
      .then(a => setApp(a as ApplicationDetail))
      .catch(e => setError(e instanceof ApiError ? e.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return (
    <div className="space-y-4">
      <Skeleton className="h-8 w-48 bg-slate-800" />
      <Skeleton className="h-32 w-full bg-slate-800 rounded-xl" />
      <Skeleton className="h-80 w-full bg-slate-800 rounded-xl" />
    </div>
  );

  if (error || !app) return (
    <div className="text-center py-20">
      <p className="text-slate-400">{error || "Application not found"}</p>
      <Button onClick={() => router.back()} variant="ghost" className="mt-4 text-cyan-400">Go back</Button>
    </div>
  );

  const facts = app.fact_check_results ?? [];

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <Link href="/applications">
          <Button variant="ghost" size="sm" className="text-slate-400 hover:text-white p-1"><ArrowLeft className="w-4 h-4" /></Button>
        </Link>
        <span className="text-slate-500 text-sm">Applications</span>
        <span className="text-slate-600">/</span>
        <span className="text-slate-300 text-sm truncate">{app.job?.title?.raw ?? app.job_id}</span>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">{app.job?.title?.raw ?? "Application"}</h1>
          <p className="text-slate-400 text-sm mt-0.5">{app.job?.company?.name ?? "—"}</p>
        </div>
        <div className="flex items-center gap-3 flex-wrap justify-end">
          {app.fact_check_passed != null && (
            <span className={`flex items-center gap-1.5 text-xs font-semibold px-2 py-1 rounded-full ${app.fact_check_passed ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30" : "bg-red-500/20 text-red-400 border border-red-500/30"}`}>
              <ShieldCheck className="w-3.5 h-3.5" />
              {app.fact_check_passed ? "Fact-Check Passed" : "Fact-Check Failed"}
            </span>
          )}
          <span className={`px-2 py-1 text-xs font-semibold rounded-full ${STATUS_COLOR[app.status] ?? "bg-slate-700 text-slate-300"}`}>{app.status}</span>
        </div>
      </div>

      <div className="flex gap-1 border-b border-slate-800">
        {(["cv", "cover", "facts"] as const).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px ${tab === t ? "border-cyan-500 text-cyan-400" : "border-transparent text-slate-400 hover:text-slate-200"}`}>
            {t === "cv" ? "CV" : t === "cover" ? "Cover Letter" : `Fact-Check${facts.length ? ` (${facts.length})` : ""}`}
          </button>
        ))}
      </div>

      {tab === "cv" && (
        <div className="bg-slate-950 border border-slate-800 rounded-xl p-5">
          {app.cv_markdown
            ? <pre className="text-sm text-slate-300 whitespace-pre-wrap font-mono leading-relaxed overflow-x-auto">{app.cv_markdown}</pre>
            : <p className="text-slate-500 text-sm text-center py-10">CV not generated yet.</p>}
        </div>
      )}

      {tab === "cover" && (
        <div className="bg-slate-950 border border-slate-800 rounded-xl p-5">
          {app.cover_letter
            ? <div className="text-sm text-slate-300 whitespace-pre-wrap leading-relaxed">{app.cover_letter}</div>
            : <p className="text-slate-500 text-sm text-center py-10">Cover letter not generated yet.</p>}
        </div>
      )}

      {tab === "facts" && (
        <div className="space-y-2">
          {facts.length === 0
            ? <div className="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center text-slate-500 text-sm">No fact-check results.</div>
            : facts.map((f, i) => (
              <div key={i} className={`bg-slate-900 border rounded-xl p-4 flex gap-3 ${f.verdict === "FAIL" ? "border-red-500/30" : f.verdict === "PASS" ? "border-emerald-500/20" : "border-amber-500/20"}`}>
                <div className="mt-0.5 shrink-0">{VERDICT_ICON[f.verdict]}</div>
                <div>
                  <p className="text-sm text-slate-200 font-medium">{f.claim}</p>
                  {f.reason && <p className="text-xs text-slate-500 mt-1">{f.reason}</p>}
                </div>
              </div>
            ))}
        </div>
      )}
    </div>
  );
}
