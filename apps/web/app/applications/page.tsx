"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { applications as appsApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { FileText, Calendar } from "lucide-react";

type Application = {
  id?: string | null;
  job_id: string;
  status: string;
  created_at?: string | null;
  updated_at?: string | null;
  job?: { title?: { raw: string } | null; company?: { name: string } | null } | null;
};

const STATUS_COLOR: Record<string, string> = {
  QUEUED: "bg-slate-700 text-slate-300",
  TAILORING: "bg-blue-500/20 text-blue-300 border border-blue-500/30",
  VALIDATING: "bg-purple-500/20 text-purple-300 border border-purple-500/30",
  PREPARED: "bg-cyan-500/20 text-cyan-300 border border-cyan-500/30",
  NEEDS_ATTENTION: "bg-amber-500/20 text-amber-300 border border-amber-500/30",
  SUBMITTED: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
  FAILED: "bg-red-500/20 text-red-400 border border-red-500/30",
};

export default function ApplicationsPage() {
  const [list, setList] = useState<Application[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (p = 1) => {
    setLoading(true);
    try {
      const res = await appsApi.list({ page: p, page_size: 20, status: statusFilter || undefined }) as { applications: Application[]; total: number; has_more: boolean };
      setList(prev => p === 1 ? res.applications : [...prev, ...res.applications]);
      setTotal(res.total); setHasMore(res.has_more); setPage(p);
    } catch {}
    setLoading(false);
  }, [statusFilter]);

  useEffect(() => { load(1); }, [load]);

  function fmtDate(s?: string | null) {
    if (!s) return null;
    return new Date(s).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Applications</h1>
          <p className="text-slate-400 text-sm mt-1">{total} total</p>
        </div>
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}
          className="bg-slate-900 border border-slate-700 text-slate-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-cyan-500">
          <option value="">All statuses</option>
          {["QUEUED","TAILORING","VALIDATING","PREPARED","NEEDS_ATTENTION","SUBMITTED","FAILED"].map(s => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      </div>

      {loading && page === 1 ? (
        <div className="space-y-3">{[...Array(4)].map((_, i) => <Skeleton key={i} className="h-20 w-full bg-slate-800 rounded-xl" />)}</div>
      ) : list.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-12 text-center text-slate-400">
          No applications yet. Score a job and click "Prepare Application" to start.
        </div>
      ) : (
        <div className="space-y-3">
          {list.map(app => (
            <div key={app.id ?? app.job_id} className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-xl p-5 transition-all">
              <div className="flex items-center justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-1">
                    <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${STATUS_COLOR[app.status] ?? "bg-slate-700 text-slate-300"}`}>{app.status}</span>
                  </div>
                  <h3 className="text-base font-bold text-white">{app.job?.title?.raw ?? "Untitled"}</h3>
                  <div className="flex items-center gap-4 mt-1 text-sm text-slate-400 flex-wrap">
                    <span>{app.job?.company?.name ?? "—"}</span>
                    {app.updated_at && (
                      <span className="flex items-center gap-1"><Calendar className="w-3.5 h-3.5" />Updated {fmtDate(app.updated_at)}</span>
                    )}
                  </div>
                </div>
                {app.id && (
                  <Link href={`/applications/${app.id}`}>
                    <Button variant="outline" size="sm" className="border-slate-700 text-slate-300 hover:border-cyan-500 text-xs shrink-0">
                      <FileText className="w-3.5 h-3.5 mr-1" />View
                    </Button>
                  </Link>
                )}
              </div>
            </div>
          ))}
          {hasMore && (
            <Button onClick={() => load(page + 1)} disabled={loading} variant="outline" className="w-full border-slate-700 text-slate-300">
              {loading ? "Loading…" : "Load more"}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
