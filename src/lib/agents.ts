export interface Agent {
  name: string;
  description: string;
}

export interface RunSummary {
  id: string;
  time: string;
  status: "done" | "failed";
  title: string;
}

export interface Run extends RunSummary {
  content: string;
  error: string | null;
}

async function get<T>(params: Record<string, string>): Promise<T> {
  const response = await fetch(`/api/my/v1/agents?${new URLSearchParams(params)}`);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data || data.error) {
    throw new Error(data?.error || `Request failed: ${response.status}`);
  }
  return data;
}

export const getAgents = () => get<{ agents: Agent[] }>({}).then((d) => d.agents);

export const getRuns = (agent: string) =>
  get<{ runs: RunSummary[] }>({ agent }).then((d) => d.runs);

export const getRun = (agent: string, run: string) =>
  get<{ run: Run }>({ agent, run }).then((d) => d.run);

/** "repo-issues" → "Repo issues" */
export const agentLabel = (name: string) =>
  name.charAt(0).toUpperCase() + name.slice(1).replace(/-/g, " ");

export const formatTime = (time: string) =>
  new Date(time).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
