# Jarvis offline development

Development prototype only. No production installer or deployment workflow. The main branch holds a source baseline, development holds the simulator, and experiments starts from development.

## Run on Windows

Use a clean checkout on C with Python 3.15. Create environments once per checkout.

    python -m venv --without-pip .dev
    python -m venv --without-pip .lab
    python -I run.py dev test
    python -I run.py lab test
    python -I run.py dev demo
    python -I run.py lab benchmark

Replace dev with lab for a separate database and profiles. Each demo writes a static dashboard.html in the corresponding .dev-state or .lab-state folder. Run dashboard to refresh. Run idle for foreground polling until Ctrl+C, or review for a single consolidation. Stop other processes before backup or restore. Backup replaces the previous SQLite snapshot. Restore replaces the current simulated database. Refresh the dashboard afterwards.

## Boundaries

Only run reviewed code. The launcher strips inherited service credentials and the offline audit hook rejects common network, subprocess and non-C drive operations. These are application checks, not OS containment. No ports are opened. The simulated Hermes configuration and Letta-compatible SQLite operations are for tests only. Never load live plugins or credentials here. Upstream Hermes revision is in hermes.lock. The provider requires an injected backend and is exercised with a stub Hermes interface.

The nine settings in features.json control simulator behavior. Memory gates the file API. Reflection and learning gate extraction of missing checks. Consolidation gates idle processing. Skills gates checklist creation and use. Improvement gates activation and execution. Sharing allows cross-worker use. Previously collected history remains when switches are off. Benchmarks use disposable data. Dashboard controls generation, not deletion of old snapshots.

The two simulated tasks supply predefined verification criteria. Learned checklists only replay those criteria. No model training, arbitrary code generation or external operations are performed.

## Release blocked

Require a disposable VM without host drives, shared user profiles or production network access before integrating real Hermes, a new Letta server and worker plugins. Verify the pinned source and dependencies, assign guest-only endpoints, import reviewed source only, and test inaccessible production paths and services. Run full upstream and Jarvis regressions, independent held-out tasks, resource soak and full guest restore. Require human review before any release. Never deploy automatically.

## Windows integration test

    python -I contained.py dev
    python -I contained.py lab

Run one at a time using Windows x64 with Python 3.15, Node 26 and permission to create temporary AppContainer profiles. The staging step reads the pinned Hermes provider source and Letta Code 0.34.98 package from the existing D drive installation. It copies code only into ignored .contained-dev or .contained-lab directories. Test databases, agent IDs and synthetic notes remain local.

Each run assigns a fresh AppContainer identity with no declared capabilities, read/execute access to the staged runtime and modify access to that environment's state. A Windows job bounds worker lifetime. The test verifies the AppContainer token and rejects access to the parent checkout, live Hermes directory and Letta state before starting the local backend. This tests specific access boundaries. It does not establish VM-level isolation.

The harness uses the actual Hermes MemoryProvider base class and a staged Letta Code bundle with a test entry point in place of the CLI. The local Letta backend creates or retrieves an agent. The adapter writes Markdown atomically and uses Letta frontmatter validation and memory scanning. Requests use local files and stdout. The test restarts Node and checks retrieval of a fresh fact and archived turn, supervised-task exclusion and traversal rejection.

Native Git-backed MemFS is disabled in this worker because Git for Windows cannot open the null device in this container. The adapter does not provide native memory commits or rollback. Full Hermes orchestration, the standard Letta server, model behavior and production deployment are outside this test. No automatic release.
