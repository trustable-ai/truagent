# truagent

A [Trustant](https://trustant.ai) starter for apps made of agents.

An **agent** is a function that runs on a schedule, does one job and saves its
result. The app shows the results: one tab for each agent, with the latest
result and the previous ones.

## Create an agent

Open the app in Trustant, choose Hermes in the chat and ask, for example:

> Create an agent that every morning at 9 lists the new issues of trustant/trustant

Hermes follows the [create-agent](.agents/skills/create-agent/SKILL.md) skill: it
writes the function, tests it and schedules it. The new tab appears by itself.

The `news` agent is an example. Its sites are in
[packages/agents/news/agent.py](packages/agents/news/agent.py). It is not scheduled
until you ask Hermes to do it.

## Good to know

- **Anyone who has the address of the app can read the results.** Agents cannot
  be run from the web, but there is no login: do not show private data.
- Agents run only while Trustant is on, because Hermes runs inside it. A published
  app shows the results saved there, but gets no new ones.
- Schedules are stored by Hermes, not in this repository. In a new copy of the
  app, ask Hermes to schedule its agents.
- The last 50 results of each agent are kept.

## How it works

| Part | Where |
|---|---|
| Agents, labelled `agent=<name>` | `packages/agents/<name>/` |
| Results | `agents/<name>/<UTC time>.json` in the data bucket |
| Function that lists the agents and reads their results | `packages/v1/agents/` |
| UI | `src/` |

Tests: `python3 -m unittest tests/test_agents.py`
