# FlowDoctor — Architecture Notes

## Decisions Log

| Decision | Choice | Rationale |
|---|---|---|
| Kubernetes hosting | Minikube (local) | No cost, no risk of surprise cloud bills; sufficient to demonstrate real K8s manifests and cluster management |
| LLM approach | Ollama (local) | Free, offline, consistent with existing LangGraph-Brain project experience |
| CI/CD data source | GitHub Actions API | Real run data pulled from own repos |

## System Overview

_To be filled in as phases land._

## Phase Log

### Phase 0 — Repo & scaffolding
Initial folder structure, README, .gitignore created. No functional code yet.