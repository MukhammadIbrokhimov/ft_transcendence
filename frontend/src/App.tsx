import type { JSX } from "react";
import { HealthStatus } from "./components/HealthStatus";

export default function App(): JSX.Element {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-950 px-4 text-slate-100">
      <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">ft_transcendence</h1>
      <HealthStatus />
    </main>
  );
}
