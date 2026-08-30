"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { jobs as jobsApi, applications as appsApi, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ArrowLeft, ExternalLink, MapPin, Building2, Zap, FileText } from "lucide-react";


type JobDetail = {
  id?: string | null; job_hash: string; source: string; url: string;
  company: { name: string; website?: string | null };
  title: { raw: string };
  location: { raw: string; is_remote: boolean };
  compensation?: { salary_min?: number | null; salary_max?: number | null; currency?: string } | null;
  description_raw?: string | null;
  status: string;
  discovered_at?: string | null;
};

type ScoreBreakdown = {
  skill_match: number; experience_match: number; seniority_match: number;
  industry_match: number; location_match: number; salary_match: number;
};

type JobScore = {
  overall_score: number;
  interview_probability: number;
  breakdown: ScoreBreakdown;
  reasons: string[];
  missing_requirements: string[];
  red_flags: string[];
  recommendation: string;
  scored_at?: string | null;
};

function ScoreBar({ pct }: { pct: number }) {
  const color = pct >= 70 ? "bg-emerald-500" : pct >= 40 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="relative h-3 bg-slate-800 rounded-full overflow-hidden w-full">
      <div className={`h-full ${color} rounded-full transition-all duration-700`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [score, setScore] = useState<JobScore | null>(null);
  const [scoring, setScoring] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [prepareMsg, setPrepareMsg] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const [j, s] = await Promise.allSettled([
          jobsApi.get(id) as Promise<JobDetail>,
          jobsApi.getScore(id) as Promise<JobScore>,
        ]);
        if (j.status === "fulfilled") setJob(j.value);
        else { setError("Job not found"); return; }
        if (s.status === "fulfilled") setScore(s.value);
      } catch (e) { setError(e instanceof ApiError ? e.message : "Failed to load"); }
      setLoading(false);
    }
    load();
  }, [id]);

  async function triggerScore() {
    setScoring(true);
    try {
      const s = await jobsApi.score(id) as JobScore;
      setScore(s);
    } catch {}
    setScoring(false);
  }

  async function handlePrepare() {
    if (!job?.id) return;
    setPreparing(true);
    setPrepareMsg("");
    try {
      await appsApi.prepare(job.id);
      setPrepareMsg("Application queued — check Applications.");
    } catch (e) {
      setPrepareMsg(e instanceof ApiError ? e.message : "Failed to queue application");
    }
    setPreparing(false);
  }

  if (loading) return (
    <div className="space-y-4">
      <Skeleton className="h-8 w-48 bg-slate-800" />
      <Skeleton className="h-40 w-full bg-slate-800 rounded-xl" />
      <Skeleton className="h-60 w-full bg-slate-800 rounded-xl" />
    </div>
  );

  if (error || !job) return (
    <div className="text-center py-20">
      <p className="text-slate-400">{error || "Job not found"}</p>
      <Button onClick={() => router.back()} variant="ghost" className="mt-4 text-cyan-400">Go back</Button>
    </div>
  );

  const salary = (() => {
    const c = job.compensation;
    if (!c?.salary_min && !c?.salary_max) return null;
    const k = (n: number) => `$${(n / 1000).toFixed(0)}k`;
    if (c?.salary_min && c?.salary_max) return `${k(c.salary_min)}–${k(c.salary_max)}`;
    return c?.salary_min ? `${k(c.salary_min)}+` : null;
  })();

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <Link href="/jobs"><Button variant="ghost" size="sm" className="text-slate-400 hover:text-white p-1"><ArrowLeft className="w-4 h-4" /></Button></Link>
        <span className="text-slate-500 text-sm">Jobs</span>
        <span className="text-slate-600">/</span>
        <span className="text-slate-300 text-sm truncate">{job.title.raw}</span>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white">{job.title.raw}</h1>
            <div className="flex items-center gap-4 mt-2 text-sm text-slate-400 flex-wrap">
              <span className="flex items-center gap-1"><Building2 className="w-3.5 h-3.5" />{job.company.name}</span>
              <span className="flex items-center gap-1"><MapPin className="w-3.5 h-3.5" />{job.location.is_remote ? "Remote" : job.location.raw}</span>
              {salary && <span className="text-emerald-400 font-medium">{salary}</span>}
              <span className="text-xs font-mono text-slate-500">{job.source}</span>
            </div>
          </div>
          <a href={job.url} target="_blank" rel="noopener noreferrer">
            <Button variant="outline" size="sm" className="border-slate-700 text-slate-300 hover:border-cyan-500 shrink-0">
              <ExternalLink className="w-4 h-4 mr-1.5" />Apply
            </Button>
          </a>
        </div>
        {job.description_raw && (
          <div className="mt-2">
            <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Description</h3>
            <div className="text-sm text-slate-300 whitespace-pre-wrap leading-relaxed max-h-64 overflow-y-auto pr-2">
              {job.description_raw}
            </div>
          </div>
        )}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-base font-bold text-white">AI Score</h2>
          {!score && (
            <Button onClick={triggerScore} disabled={scoring} size="sm" className="bg-cyan-600 hover:bg-cyan-500 text-white text-xs">
              {scoring ? <><Zap className="w-3.5 h-3.5 mr-1 animate-pulse" />Scoring…</> : <><Zap className="w-3.5 h-3.5 mr-1" />Score This Job</>}
            </Button>
          )}
        </div>

        {!score ? (
          <div className="text-center py-8 text-slate-500 text-sm">No score yet. Click "Score This Job" to analyze.</div>
        ) : (
          <div className="space-y-5">
            <div className="flex items-center gap-5">
              <div className="text-center">
                <div className={`text-4xl font-black ${score.overall_score >= 70 ? "text-emerald-400" : score.overall_score >= 40 ? "text-amber-400" : "text-red-400"}`}>
                  {score.overall_score}
                </div>
                <div className="text-xs text-slate-500 mt-0.5">/ 100</div>
              </div>
              <div className="flex-1">
                <ScoreBar pct={score.overall_score} />
                <p className="text-xs text-slate-400 mt-1">Interview probability: {Math.round(score.interview_probability * 100)}%</p>
                <p className="text-sm font-semibold text-cyan-300 mt-2">{score.recommendation}</p>
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-800">
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Breakdown</h3>
              {Object.entries(score.breakdown).map(([key, val]) => (
                <div key={key}>
                  <div className="flex justify-between text-xs text-slate-300 mb-1">
                    <span>{key.replace(/_/g, " ")}</span>
                    <span className="text-slate-500">{Math.round((val as number) * 100)}%</span>
                  </div>
                  <ScoreBar pct={(val as number) * 100} />
                </div>
              ))}
            </div>

            {score.reasons.length > 0 && (
              <div className="pt-2 border-t border-slate-800">
                <h3 className="text-xs font-semibold text-emerald-400 uppercase tracking-wider mb-2">Strengths</h3>
                <ul className="space-y-1">{score.reasons.map((r, i) => <li key={i} className="text-xs text-slate-300">• {r}</li>)}</ul>
              </div>
            )}
            {score.missing_requirements.length > 0 && (
              <div className="pt-2 border-t border-slate-800">
                <h3 className="text-xs font-semibold text-amber-400 uppercase tracking-wider mb-2">Gaps</h3>
                <ul className="space-y-1">{score.missing_requirements.map((r, i) => <li key={i} className="text-xs text-slate-300">• {r}</li>)}</ul>
              </div>
            )}
            {score.red_flags.length > 0 && (
              <div className="pt-2 border-t border-slate-800">
                <h3 className="text-xs font-semibold text-red-400 uppercase tracking-wider mb-2">Red Flags</h3>
                <ul className="space-y-1">{score.red_flags.map((r, i) => <li key={i} className="text-xs text-slate-300">• {r}</li>)}</ul>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex gap-3">
          <Button
            onClick={handlePrepare}
            disabled={preparing || !job?.id}
            variant="outline"
            className="border-slate-700 text-slate-300 hover:border-purple-500 hover:text-purple-300"
          >
            <FileText className="w-4 h-4 mr-1.5" />
            {preparing ? "Queuing…" : "Prepare Application"}
          </Button>
        </div>
        {prepareMsg && (
          <p className={`text-xs ${prepareMsg.startsWith("Application") ? "text-emerald-400" : "text-red-400"}`}>
            {prepareMsg}
          </p>
        )}
      </div>
    </div>
  );
}
