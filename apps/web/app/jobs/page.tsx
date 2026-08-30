"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { jobs as jobsApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Search, RefreshCw, ExternalLink, MapPin, Building2, Zap } from "lucide-react";

type Job = {
  id?: string | null; job_hash: string; source: string; url: string;
  company: { name: string }; title: { raw: string };
  location: { raw: string; is_remote: boolean };
  compensation?: { salary_min?: number | null; salary_max?: number | null } | null;
  status: string;
};

const STATUS_COLOR: Record<string, string> = {
  DISCOVERED: "bg-slate-700 text-slate-300",
  SCORED: "bg-blue-500/20 text-blue-300 border border-blue-500/30",
  PREPARED: "bg-purple-500/20 text-purple-300 border border-purple-500/30",
  APPLIED: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
  SKIPPED: "bg-slate-600/30 text-slate-500",
  REJECTED: "bg-red-500/20 text-red-400 border border-red-500/30",
};

function fmtSalary(c?: Job["compensation"]) {
  if (!c?.salary_min && !c?.salary_max) return null;
  const k = (n: number) => `$${(n / 1000).toFixed(0)}k`;
  if (c?.salary_min && c?.salary_max) return `${k(c.salary_min)}–${k(c.salary_max)}`;
  if (c?.salary_min) return `${k(c.salary_min)}+`;
  return null;
}

export default function JobsPage() {
  const [list, setList] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);

  const fetch = useCallback(async (p = 1) => {
    setLoading(true);
    try {
      const res = await jobsApi.list({ page: p, page_size: 20, keyword: keyword || undefined, status: statusFilter || undefined }) as { jobs: Job[]; total: number; has_more: boolean };
      setList(prev => p === 1 ? res.jobs : [...prev, ...res.jobs]);
      setTotal(res.total); setHasMore(res.has_more); setPage(p);
    } catch {}
    setLoading(false);
  }, [keyword, statusFilter]);

  useEffect(() => { fetch(1); }, [fetch]);

  async function discover() {
    setDiscovering(true);
    try { await jobsApi.discover(false); setTimeout(() => fetch(1), 2000); } catch {}
    setDiscovering(false);
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Jobs</h1>
          <p className="text-slate-400 text-sm mt-1">{total} discovered</p>
        </div>
        <Button onClick={discover} disabled={discovering} className="bg-cyan-600 hover:bg-cyan-500 text-white text-sm">
          {discovering ? <RefreshCw className="w-4 h-4 mr-2 animate-spin" /> : <Zap className="w-4 h-4 mr-2" />}
          Trigger Discovery
        </Button>
      </div>

      <div className="flex gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
          <Input value={keyword} onChange={e => setKeyword(e.target.value)} placeholder="Search jobs…"
            className="pl-9 bg-slate-900 border-slate-700 text-slate-100 placeholder-slate-500" />
        </div>
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}
          className="bg-slate-900 border border-slate-700 text-slate-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-cyan-500">
          <option value="">All statuses</option>
          {["DISCOVERED","SCORED","PREPARED","APPLIED","SKIPPED","REJECTED"].map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      {loading && page === 1 ? (
        <div className="space-y-3">{[...Array(5)].map((_, i) => <Skeleton key={i} className="h-20 w-full bg-slate-800 rounded-xl" />)}</div>
      ) : list.length === 0 ? (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-12 text-center text-slate-400">
          No jobs found. Trigger a discovery run to get started.
        </div>
      ) : (
        <div className="space-y-3">
          {list.map(job => (
            <div key={job.job_hash} className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-xl p-5 transition-all">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap mb-1">
                    <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${STATUS_COLOR[job.status] ?? "bg-slate-700 text-slate-300"}`}>{job.status}</span>
                    <span className="text-xs text-slate-500 font-mono">{job.source}</span>
                  </div>
                  <h3 className="text-base font-bold text-white">{job.title.raw}</h3>
                  <div className="flex items-center gap-4 mt-1 text-sm text-slate-400 flex-wrap">
                    <span className="flex items-center gap-1"><Building2 className="w-3.5 h-3.5" />{job.company.name}</span>
                    <span className="flex items-center gap-1"><MapPin className="w-3.5 h-3.5" />{job.location.is_remote ? "Remote" : job.location.raw}</span>
                    {fmtSalary(job.compensation) && <span className="text-emerald-400 font-medium">{fmtSalary(job.compensation)}</span>}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {job.id && <Link href={`/jobs/${job.id}`}><Button variant="outline" size="sm" className="border-slate-700 text-slate-300 hover:border-cyan-500 text-xs">View</Button></Link>}
                  <a href={job.url} target="_blank" rel="noopener noreferrer">
                    <Button variant="ghost" size="sm" className="text-slate-400 hover:text-cyan-400 p-1"><ExternalLink className="w-4 h-4" /></Button>
                  </a>
                </div>
              </div>
            </div>
          ))}
          {hasMore && (
            <Button onClick={() => fetch(page + 1)} disabled={loading} variant="outline" className="w-full border-slate-700 text-slate-300">
              {loading ? "Loading…" : "Load more"}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
