# ADR 0001 — LLM runtime and model

- **Status:** Accepted. The model (Qwen 3.5 4B) is a starting point; if the L1 results call for a different one, a new ADR will supersede this part.
- **Date:** 2026-12-14

## Context

The goal of the project is to find out whether simple rules are enough to match invoices with purchase orders, or whether an LLM adds value. To test the LLM side, the project is built as an agent, and the agent needs tool calling. The LLM only decides the match; balances and statuses are calculated in code.

The first choice is to run everything locally: invoices stay on my machine and there is no cost per token. CanIRunAI gives a first estimate of which models fit on my laptop, and the OS confirms the RAM (the tool shows "≥8 GB"; the laptop has 16 GB).

| Machine | CPU / GPU | RAM | Used for |
|---|---|---|---|
| Laptop | Intel Iris Xe (integrated, no dedicated GPU) | 16 GB | Development and first runs |
| Hetzner VPS (CPX22) | 2 vCPU, no GPU | 4 GB | Running the project on a second machine (reproducibility) |

So the requirements are:
1. a runtime that is easy to install locally and runs on CPU;
2. a small model that supports tool calling natively;
3. an agent loop that is not tied to one runtime or one machine, so it can move to another engine or a dedicated server if development needs it.

## Decision

That is why the decision is to use **Ollama**, over HTTP:
1. **Local and CPU:** one-command install, and it downloads compressed (quantized) versions of open models that run on a normal laptop without a GPU.
2. **Tool calling:** native support (`tools` in the request, `tool_calls` in the response).
3. **Portability:** the agent reaches the model only through a URL set in the configuration: `localhost` while developing, or the VPS through an SSH tunnel when needed (the port is never open to the internet). Moving the model to another machine or engine only means changing that URL, not the agent.

I start with the smallest model that does the job and measure it. If the task gets harder and the results show I need a bigger model on a GPU, the point above makes that switch cheap.

**Model:** I start with Qwen 3.5 4B, the smallest candidate that supports tool calling and fits on the laptop. After measuring it on L1 (standard invoices), if the results are not good enough, I will try a 7–9B model in Q4.

## Alternatives considered

- **vLLM:** in a real setting, invoices would arrive in parallel, and vLLM on a GPU is built to handle many requests at once. For now I am solving the simplest version of the problem, one invoice at a time, so it is not worth setting up vLLM yet. 

If I need it later, the switch is easy (I would only need to change the URL), as Ollama and vLLM talk to the agent in the same way.

## Consequences

- Hardware limits the model size: on the laptop, models up to ~7–9B in Q4 fit, but run slowly.
- Each evaluation run saves hardware, model, quantization and Ollama version in its header, so latencies from different machines are never compared with each other.
- If the measurements show that a model bigger than the laptop can handle is needed, the next step is a larger VPS or a GPU server. Thanks to Ollama's portability, changing the URL is enough.