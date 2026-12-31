import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { Agent } from "@/lib/agents";
import { agentLabel, formatTime, getRun, getRuns } from "@/lib/agents";
import { cn } from "@/lib/utils";
import Notice from "@/components/Notice";
import RunContent from "@/components/RunContent";

const Loading = () => (
  <p role="status" className="py-12 text-muted-foreground">
    Loading…
  </p>
);

/** The results of one agent: the latest one, or the one chosen from the list. */
const AgentResults = ({ agent }: { agent: Agent }) => {
  const [chosen, setChosen] = useState<string | null>(null);
  const runs = useQuery({
    queryKey: ["runs", agent.name],
    queryFn: () => getRuns(agent.name),
    refetchInterval: 30_000,
  });
  // A chosen run can be deleted meanwhile, because only the last ones are kept.
  const current = runs.data?.find((run) => run.id === chosen)?.id ?? runs.data?.[0]?.id;
  const run = useQuery({
    queryKey: ["run", agent.name, current],
    queryFn: () => getRun(agent.name, current!),
    enabled: Boolean(current),
    staleTime: Infinity,
  });

  if (runs.isPending) return <Loading />;
  if (!runs.data) {
    return (
      <Notice title="The results could not be loaded" onRetry={() => runs.refetch()}>
        <p>{runs.error?.message}</p>
      </Notice>
    );
  }
  if (!current) {
    return (
      <Notice title="No results yet">
        <p>{agentLabel(agent.name)} has not run. Its first result will appear here.</p>
      </Notice>
    );
  }

  return (
    <div className="grid gap-10 md:grid-cols-[minmax(0,1fr)_15rem]">
      <div className="min-w-0">
        {run.data ? (
          <RunContent run={run.data} />
        ) : run.isError ? (
          <Notice title="This result could not be loaded" onRetry={() => run.refetch()}>
            <p>{run.error.message}</p>
          </Notice>
        ) : (
          <Loading />
        )}
      </div>
      <nav aria-label="Results" className="md:border-l md:pl-6">
        <h3 className="mb-2 text-sm font-medium">All results</h3>
        <ul className="max-h-[70vh] space-y-1 overflow-y-auto">
          {runs.data.map(({ id, time, status }) => (
            <li key={id}>
              <button
                type="button"
                aria-current={id === current ? "true" : undefined}
                onClick={() => setChosen(id === runs.data[0].id ? null : id)}
                className={cn(
                  "flex w-full items-baseline justify-between gap-2 rounded-md px-2 py-1.5 text-left text-sm text-muted-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
                  id === current && "bg-muted font-medium text-foreground",
                )}
              >
                <time dateTime={time}>{formatTime(time)}</time>
                {status === "failed" && <span className="text-xs text-red-700">Failed</span>}
              </button>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
};

export default AgentResults;
