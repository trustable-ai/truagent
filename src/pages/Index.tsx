import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import AgentResults from "@/components/AgentResults";
import Notice from "@/components/Notice";
import { agentLabel, getAgents } from "@/lib/agents";

const Index = () => {
  const [params, setParams] = useSearchParams();
  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: getAgents,
    refetchInterval: 30_000,
  });
  const list = agents.data ?? [];
  const current = list.find((a) => a.name === params.get("agent")) ?? list[0];

  return (
    <div className="mx-auto min-h-screen max-w-5xl px-6 py-8">
      <h1 className="flex items-center gap-3 text-xl font-semibold">
        <img src="/trustant.png" alt="" className="h-8 w-auto" />
        Agents
      </h1>
      <main className="mt-6">
        {agents.isPending ? (
          <p role="status" className="py-12 text-muted-foreground">
            Loading…
          </p>
        ) : !agents.data ? (
          <Notice title="The agents could not be loaded" onRetry={() => agents.refetch()}>
            <p>{agents.error?.message}</p>
          </Notice>
        ) : !current ? (
          <Notice title="No agents yet">
            <p>An agent runs on a schedule, and its results appear here. Ask Hermes for one:</p>
            <p className="rounded-md bg-muted p-4 text-foreground">
              Create an agent that every morning at 9 tells me the latest news from
              https://news.ycombinator.com/rss
            </p>
          </Notice>
        ) : (
          <Tabs.Root
            value={current.name}
            onValueChange={(agent) => setParams({ agent }, { replace: true })}
          >
            <Tabs.List aria-label="Agents" className="flex gap-6 overflow-x-auto border-b">
              {list.map(({ name }) => (
                <Tabs.Trigger
                  key={name}
                  value={name}
                  className="whitespace-nowrap border-b-2 border-transparent py-3 text-sm font-medium text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring data-[state=active]:border-primary data-[state=active]:text-foreground"
                >
                  {agentLabel(name)}
                </Tabs.Trigger>
              ))}
            </Tabs.List>
            {list.map((agent) => (
              <Tabs.Content key={agent.name} value={agent.name} className="pt-6 focus-visible:outline-none">
                {agent.description && (
                  <p className="mb-8 text-sm text-muted-foreground">{agent.description}</p>
                )}
                <AgentResults agent={agent} />
              </Tabs.Content>
            ))}
          </Tabs.Root>
        )}
      </main>
    </div>
  );
};

export default Index;
