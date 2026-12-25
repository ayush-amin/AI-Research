# AI-Research

Ask one question, get a report that cites its sources and says how much to trust it.

AI-Research is a multi-agent research system that runs on a local model. A Go API handles sessions and live progress, and a Python service runs the agents. It is currently tuned for questions about AI in healthcare.

## How it works

```mermaid
flowchart LR
    Client -->|POST /research| API[Go API]
    API -->|SSE progress| Client
    API <--> Redis[(Redis<br/>sessions + events)]
    API -->|NDJSON stream| Planner

    subgraph AI[Python agent service]
        Planner --> Search[Search agent]
        Planner --> RAG[RAG agent]
        Search --> Summarizer
        RAG --> Summarizer
        Summarizer --> Validator
        Validator --> Formatter
    end

    Planner -.-> Ollama[Ollama<br/>local model]
    Search -.-> Web[Web search]
    RAG -.-> Chroma[(ChromaDB)]
```

| Agent | What it does |
| --- | --- |
| Planner | Asks the local model for steps, search queries and focus areas |
| Search | Finds web pages, filters weak or off-topic sources, and scores the rest |
| RAG | Retrieves matching passages from local documents in ChromaDB |
| Summarizer | Groups evidence by focus area and picks the strongest sentences |
| Validator | Flags thinly sourced sections and lowers the confidence score |
| Formatter | Builds the final report with deduplicated sources |

## Design choices

- **Search and retrieval run at the same time**, so a slow web search does not hold up local lookups.
- **The run survives a bad model response.** If the local model is down or returns invalid JSON, the planner uses a default plan and says so in the event stream.
- **Weak evidence is reported, not hidden.** A run with fewer than three sources, or fewer than two from the web, ends as `partial` instead of `completed`. Without any web source, confidence is capped at 0.4.
- **Progress is replayable.** Events are stored in Redis, so a client that connects late still gets the whole run.

## Run it locally

1. Make sure Ollama is available and pull a model that exists locally.
   Example: `ollama pull qwen2.5:3b`
2. Optionally override the compose default:

```bash
export OLLAMA_MODEL=qwen2.5:3b
```

3. Start the stack:

```bash
docker compose up --build
```

4. Create a research session:

```bash
curl -X POST http://localhost:8080/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"query":"Explain impact of AI on healthcare with recent research and stats"}'
```

5. Stream progress:

```bash
curl -N http://localhost:8080/api/v1/research/<session-id>/stream
```

6. Fetch the final result:

```bash
curl http://localhost:8080/api/v1/research/<session-id>
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/research` | Create a session and start the run |
| `GET` | `/api/v1/research/:sessionId` | Latest state and final report |
| `GET` | `/api/v1/research/:sessionId/stream` | Live progress over SSE |

## Tests

```bash
cd app/ai && pip install -r requirements-dev.txt && pytest
cd app/backend && go test ./...
```

The tests need no model, Redis server or network access.

## Limits

- The model is only used for planning. Summaries are built by selecting sentences from the sources, not by generating text.
- The web filter favors healthcare and AI sources, so other topics return few results.
- There is no frontend yet.

## Repo layout

```text
app/backend/   Go API server
app/ai/        Python agent service
packages/      Shared Zod schemas and OpenAPI contracts
```

## License

[MIT](LICENSE)
