import { useEffect, useState, type JSX } from "react";

type Health = { kind: "loading" } | { kind: "up"; db: string } | { kind: "down" };

export function HealthStatus(): JSX.Element {
  const [health, setHealth] = useState<Health>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/health", { signal: controller.signal })
      .then(async (res) => {
        // 503 still means the backend answered; only the DB check failed.
        if (!res.ok && res.status !== 503) throw new Error(`HTTP ${res.status}`);
        const body = (await res.json()) as { db?: string };
        setHealth({ kind: "up", db: body.db ?? (res.ok ? "ok" : "error") });
      })
      .catch(() => {
        if (!controller.signal.aborted) setHealth({ kind: "down" });
      });
    return () => controller.abort();
  }, []);

  if (health.kind === "loading") {
    return <p className="text-slate-400">Checking backend…</p>;
  }
  if (health.kind === "down") {
    return <p className="font-medium text-red-400">Backend unreachable</p>;
  }
  const healthy = health.db === "ok";
  return (
    <p className={healthy ? "font-medium text-emerald-400" : "font-medium text-amber-400"}>
      Backend: ok · DB: {health.db}
    </p>
  );
}
