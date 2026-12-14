# Developer documentation

Each document is the single source for one kind of truth. They link to each other by ID and never
repeat each other.

| Document | Answers | Changes |
|---|---|---|
| [`REQUIREMENTS.md`](REQUIREMENTS.md) | **What** rigwarden must do: feature (`F-`), safety (`S-`) and non-functional (`N-`) requirements with acceptance criteria | Rarely; IDs are never reused |
| [`DESIGN.md`](DESIGN.md) | **How** it works: architecture, modules, data formats, safety analysis | Kept current with the code |
| [`DECISIONS.md`](DECISIONS.md) | **Why** it is this way (`D-` entries) | Append-only |
| [`IMPLEMENTATION-PLAN.md`](IMPLEMENTATION-PLAN.md) | **In what order** it is built: milestones, iterations, spikes | Until 1.0, then archived |
| [`archive/`](archive/) | The original planning document | Frozen |

Work status (what's done, in progress, scheduled) lives only in GitHub issues and the Project.
Development setup and rules are in [`CONTRIBUTING.md`](../../CONTRIBUTING.md).
