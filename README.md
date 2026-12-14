# Jarvis memory, sleep and Evolution dashboard

Development prototype only. No production installer or deployment workflow. The main branch holds a source baseline, development holds the simulator and isolated integration runners, and experiments starts from development.

## Evolution dashboard

Open Jarvis Evolution.cmd on Windows or run python -I run.py lab evolution and visit http://127.0.0.1:18746/. Run the viewer and watcher from the same checkout. The read-only viewer binds only to the local machine. It refreshes every five seconds, reads dated status and reports, and opens each synthetic evidence database read-only. The existing desktop shortcut points at the development checkout. The source archive deliberately excludes run data and credentials. Set dashboard to false in features.json before launch to disable it.

Preflight statistics describe synthetic preparation. Overnight scores are derived only from completed reports. The fixed controls are used for selection. Newer runs also report independent replay separately. Missing replay results mean that independent testing is unconfirmed.

## Overnight model routing

The overnight launcher and its worker use only local Qwen 3.5 4B. They do not read Nous credentials, send remote inference requests or consume previously saved routing plans. Historical reports preserve the provider used at the time. Solar integration through the production Hermes account remains separate and unverified.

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

The Windows AppContainer tests exercise pinned Hermes source, a local Letta Code adapter and selected team components. A full deployment rehearsal with a standalone Letta server and the complete worker stack still requires a disposable environment without host drives, shared user profiles or production network access. Verify the pinned source and dependencies, assign guest-only endpoints, import reviewed source only, and test inaccessible production paths and services. Run full upstream and Jarvis regressions, independent held-out tasks, resource soak and full guest restore. Require human review before any release. Never deploy automatically.

## Windows integration test

    python -I contained.py dev
    python -I contained.py lab

Run one at a time using Windows x64 with Python 3.15, Node 26 and permission to create temporary AppContainer profiles. The staging step reads the pinned Hermes provider source and Letta Code 0.34.98 package from the existing D drive installation. It copies code only into ignored .contained-dev or .contained-lab directories. Test databases, agent IDs and synthetic notes remain local.

Each run assigns a fresh AppContainer identity with no declared capabilities, read/execute access to the staged runtime and modify access to that environment's state. A Windows job bounds worker lifetime. The test verifies the AppContainer token and rejects access to the parent checkout, live Hermes directory and Letta state before starting the local backend. This tests specific access boundaries. It does not establish VM-level isolation.

The harness uses the actual Hermes MemoryProvider base class and a staged Letta Code bundle with a test entry point in place of the CLI. The local Letta backend creates or retrieves an agent. The adapter writes Markdown atomically and uses Letta frontmatter validation and memory scanning. Requests use local files and stdout. The test restarts Node and checks retrieval of a fresh fact and archived turn, supervised-task exclusion and traversal rejection.

Native Git-backed MemFS is disabled in this worker because Git for Windows cannot open the null device in this container. The adapter does not provide native memory commits or rollback. Full Hermes orchestration, the standard Letta server, model behavior and production deployment are outside this test. No automatic release.

## Sleep and morning review

Run these from the development checkout. Both environments use synthetic or explicitly supplied evidence. No production logs, conversations or accounts are imported.

    python -I run.py lab sleep-demo
    python -I run.py lab morning
    python -I run.py lab watch

The demo generates ZIP archives in memory and records a failed delivery and correction. It separately checks two deliveries against their expected bytes. The nightly engine infers a candidate from changed boolean checks and validates against reserved cases. Simulations flip and omit each check. They do not add training evidence. A recommendation can never authorize an action. A pass means the learned checklist passed, not that the task is complete.

The watcher runs in the foreground until Ctrl+C. It polls every 15 seconds on AC power. After 5 idle minutes with CPU below 40% it groups receipts. At 15 minutes below 30% it reflects. At 30 minutes below 20% it tests candidates. It skips notification states indicating full-screen work or presentations and rechecks before committing each workflow. It does not measure GPU load. The existing idle command only runs the legacy simulator. For manual review use sleep. Reports are written to .lab-state/morning.md and dashboard.html. Switch lab to dev for independent state.

### Verifier interface

Use record with one JSON object on stdin per attempt. Use a unique case_id for each independent example. Pair a failure and correction by case_id. Holdouts must have separate IDs and outcome labels from a trusted verifier. The interface checks structure and identity reuse but cannot establish the truth or independence of supplied evidence. Do not expose it as a model tool.

    {"owner":"forge","workflow":"export_bundle","case_id":"delivery7","role":"failure","observations":{"readable":true,"checksum_matches":false},"outcome":"reject"}

Role is failure, correction or holdout. Outcome is pass or reject. Identical replays have no effect. New evidence suspends advice immediately. Unresolved conflicts require review. Use advise with this input to check a new result.

    {"worker":"argus","workflow":"export_bundle","observed":{"checksum_matches":false}}

The host may attach sleep and worker_id to the staged provider backend and call review_result. Advice is read from current validated evidence, never parsed from conversation text. The contained integration runs an independent cycle using its own state, stores a synthetic summary through the Letta adapter, restarts and tests a fresh corrupted delivery. It does not install an overnight service.

## Offline AI investigations

The AI worker is opt-in and runs only in the Windows AppContainer. Its three switches in dreams.json control model reflection, local research and generated trials. A separate host watcher can start one investigation after 30 idle minutes and at most one per hour. It cancels the Windows job when the existing dream-stage resource check stops passing. No task or service is registered.

Use the pinned Windows x64 CPU archive from [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171), named llama-b13171-bin-win-cpu-x64.zip, as .inference.zip in this checkout. The host verifies the SHA-256 digests in dream_lab.py before using it or the local Qwen3.5 4B GGUF. The model is copied once per environment. Allow about 3 GB per environment. The process uses two CPU threads and no GPU layers. It does not call Ollama or an online model.

    python -B dream_lab.py lab demo
    python -B dream_lab.py lab review
    python -B dream_lab.py lab again
    python -B dream_lab.py lab watch

Demo adds synthetic export receipts. Review processes the first uncached corrected workflow in the contained database. Again regenerates the first workflow with a different seed. Submit accepts a JSON array of up to 32 synthetic verifier receipts on stdin in the record format above. The ordinary simulator database and contained database are intentionally separate. Stop watch with Ctrl+C before another command in that environment.

The worker reads up to two corrected cases from the latest 12 non-holdout receipts. It proposes a hypothesis and question, retrieves relevant Python docstrings and lab contract excerpts and can suggest a follow-up experiment. Source fingerprints describe the excerpts. Word overlap is a retrieval filter, not proof that the answer is correct. This is an offline library, not unrestricted web research.

For export_bundle the model chooses mutations and bounded payload strings. A Python verifier checks the actual contents of generated in-memory ZIPs. Up to three distinct trials can use previous results. A separate search compares checklists on four fixed controls. For other workflows the model can generate a scenario and omit or invert a known field. Without an independent verifier its outcome remains unknown. No generated text is executed. Hypotheses, control results and proposals are separate from training receipts and never auto-promoted.

See .contained-lab/state/investigation.md for the last investigation and morning.md for the combined report. A later run of contained.py refreshes the baseline morning report separately. Model weights, prompts, state and reports are excluded from Git. The 175-second job budget includes at most five model calls of up to 30 seconds each. No live desktop assistant is connected.

## One-night lab run

Run python -B overnight.py YYYY-MM-DD with the local start date. Use --check for preflight only. The watcher prepares the isolated lab, verifies access denials and creates a fresh date-specific SQLite database of synthetic evidence. Between 22:00 and 07:00 local time it attempts up to four investigations, one per hour, ending early when complete. It requires dream-stage idle conditions and at least 5 GiB available memory. It never wakes a sleeping computer. No service or recurring startup entry is installed.

Status is in .night-YYYY-MM-DD.json. Create .night-YYYY-MM-DD.stop in this checkout to end the watcher early. Results are saved separately under .contained-lab/state/night-YYYY-MM-DD. Do not launch other contained lab commands concurrently. CSV, JSON and SQLite test cases use in-memory artifacts and the ZIP workflow runs in memory as well. Model choices are restricted to predefined mutations. Control scores are for candidate selection only. No changes are promoted.

## Development memory and recovery checks

Before the contained integration test, download the pure Python wheel for ruamel.yaml 0.18.16 into the checkout. The staging script checks its SHA-256 against the pinned Hermes lockfile value and extracts only Python sources. Nothing is installed globally.

    Invoke-WebRequest -Uri 'https://files.pythonhosted.org/packages/0f/73/bb1bc2529f852e7bf64a2dec885e89ff9f5cc7bbf6c9340eed30ff2c69c5/ruamel.yaml-0.18.16-py3-none-any.whl' -OutFile .yaml.whl
    python -I run.py dev test
    python -I contained.py dev

The development test registers the provider with the pinned Hermes MemoryManager in the AppContainer. Ranked recall uses lexical matches, a small related-word dictionary and a same-session boost. It does not use embeddings. Fact revisions are content-addressed. Only a verified revision is indexed, and the host can restore an earlier verified revision. Old revision files stay on disk.

After shutdown, the test backs up the synthetic Letta directory, agent ID and sleep database under the contained state directory in memory-backup. The restore drill uses a new temporary profile, runs SQLite integrity checks, opens the restored agent and verifies recall and shared advice. These archives omit credentials, Hermes configuration and external services. Keep them local. They do not provide full installation rollback.

Recorder accepts short assignment identifiers, boolean verifier observations and a separate verdict. A durable delivery queue replays interrupted writes on the next recorder startup. Only paired failures and corrections plus distinct holdouts support checklist validation. The dashboard shows capture counts for newly staged nights. The four synthetic workflows demonstrate the interface. Live worker events are disconnected pending a separate release review.

## Semantic recall and learned transformations

The contained development check now uses the local Nomic embedding GGUF and the same pinned CPU archive as the dream worker. The model hash is in contained.py. Staging requires approximately 300 MB of additional disk space and does not start or contact Ollama. The native interface in semantic.py is specific to the verified Windows x64 b13171 build. Changing it requires checking the ABI again. Vectors live in the process and are rebuilt from active Letta revisions on restart. The encoder caches up to 512 inputs in memory. The index performs a linear search and may be expensive for large histories.

Use intelligence.json to switch semantic retrieval, skill synthesis and skill application independently. Setting semantic to false skips staging the encoder for the next contained run and retains lexical recall. The four paraphrase comparisons and the 64-document timing check are synthetic smoke tests. Results are in the development state directory as semantic.json and encoder-benchmark.json when enabled.

The trusted host can call Recorder.verified_transform with a verified reference and reserve independent examples with holdout=True. During dream consolidation Jarvis infers field mappings and text operations from training examples only. At least two distinct training inputs, one unambiguous operation per output field and two successful holdouts are required. The database stores field names, input fingerprints and matching operation names. It omits raw values. These fingerprints are not an anonymization guarantee. Use synthetic data only.

Recorder.run_transform verifies every proposed output against a host reference before returning it. A failure suspends the skill and invokes the host's normal method, whose result must also pass. Use a new workflow name for a revised contract after suspension. Skills cannot execute generated Python, call external services or change files. Future staged nights include a record-normalization demonstration. Evolution shows validation separately from sleep investigations. Existing running processes are left alone.
The contained test also writes retrieval.json with a separate 12-question comparison and four unrelated probes. The hybrid ranker suppresses common function words and can accept a lower similarity score when one passage clearly outranks the rest. This development set is small and has been used to adjust ranking. Use independent evaluation before release.

## Skill transfer and follow-up research

The sleep learner can infer ordered pairs of fields joined with a space, dash, slash or comma and optional case conversion. Empty components cause abstention. The transfer switch in intelligence.json allows a validated recipe to serve an unfamiliar workflow with the same schema. All visible recipes for that schema must agree with the independent host answer. A workflow with its own pending or suspended recipe cannot borrow one. Transfer never promotes the borrowed recipe.

With follow_up enabled, a newly staged worker passes replay observations back to local Qwen for a revised hypothesis and a new question. It can search local documentation and replay failures for up to three excerpts and propose a falsifiable next test. Each run allows at most two additional model calls. The watcher timeout allows 235 seconds per investigation. Solar planning stays separate. Reports label follow-up output and keep the original replay if inference times out. Questions are deduplicated within each evidence database. Dated nights have separate databases. Generated text cannot approve skills or become verifier evidence. This research path has no external search access.

## Secondary storage for live development checks

On this Windows host the development Qwen runner can use a dedicated D:/Jarvis-Offline-Dev directory when C lacks space. It validates the directory marker, rejects links, copies the pinned GGUF, checks its digest and launches an offline AppContainer. The worker checks access denial for the checkout, production Hermes, Letta and model storage. Run one at a time.

    python -B dream_lab.py dev demo --secondary
    python -B dream_lab.py dev again --secondary
    python -B dream_lab.py dev validate --secondary

The first two commands exercise a synthetic ZIP delivery and retain inquiry history. Four independent probes vary member order and whether the extra file has an extension. The validation command exercises JSON record verification with local Qwen and saves validation.json under the secondary state directory. Model interpretations require review. Neither test promotes a checklist. Secondary storage is unavailable to the lab mode.

## Hermes development checks

Run the YAML wheel preparation above first. The development launcher also needs verified wheels for the pinned Hermes source tree. The fetch command uses the exact package hashes in the pinned uv.lock and writes to .hermes-wheels in this checkout. The worker uses its own Python package directory.

    python -I hermes_wheels.py
    python -I contained.py dev
    python -I contained.py dev turn
    python -I contained.py dev soak

The turn harness uses its own .contained-turn314 directory and copies Python 3.14.9 from the local uv runtime for pinned Pydantic compatibility. The development launcher reads tracked Python files from the pinned Hermes Git revision and verifies their blob IDs. The agent test uses a scripted provider transport, a fixed synthetic context window and a dedicated memory manager. It does not use existing user conversations, gateway accounts or service credentials.

The jarvis_transform tool returns unverified proposals. The trusted batch adapter requires explicit one-to-one column maps and an independent expected record for every row. It accepts CSV and JSON inputs up to 128 rows and 65536 characters. If a row fails verification the adapter withholds the entire batch.

The soak runs four concurrent callers for five minutes, rotating sessions and exercising delegation hooks, tool calls and recall. It records Python worker handles, thread count and working set in .contained-dev/state/soak.json. It checks SQLite integrity, a 512-request floor, a final handle increase of at most 32 and a sampled working set increase below 64 MiB. It samples the Letta Node worker separately with a 128 MiB growth limit. These measurements do not replace overnight endurance testing.


## Independent replay and recovery

The nightly verifier evaluates candidate checklists on eight additional cases per workflow after proposal selection. Compound errors include reordered rows, extra fields, JSON boolean versus integer values, changed IDs and additional ZIP members. These challenges do not select proposals. They test whether a proposal improves accuracy, rejects invalid cases, accepts the clean case and asks for review when a required observation is missing. The dashboard keeps these results separate from the four original controls. No automatic deployment is enabled.

The contained backup drill stores the synthetic profile's memory files, sessions, skills, SOUL.md when present, agent ID, sleep database, feature configuration and pinned Hermes revision. The archive carries per-file hashes. Restoration checks a separate digest and refuses an existing target. Environment files, live credentials, installed software and production services are outside the drill. Restore only trusted archives. A digest detects corruption and does not authenticate an untrusted sender.

### Live local turn

    python -I contained.py dev live

This stages an isolated Python 3.14 profile under D:/Jarvis-Hermes-Dev314 and verifies the pinned CPU runtime and Qwen weights. The Hermes conversation loop and tool dispatcher run against the local Letta adapter. A constrained transport uses Qwen to extract a lookup term and answer from the tool response. Qwen selects either a read-only lookup or no lookup. The host requires an exact project-name match, permits one retry with the original question and checks the answer against a randomly selected synthetic fact. A greeting must produce no lookup. This is a targeted integration test, not a drop-in provider for unrestricted conversations.

The Evolution viewer shows aggregate statistics for the latest development load check separately from dated sleep cycles. Its completion marker covers load assertions only. The full integration check also requires database integrity and recovery to pass.

### Development regression checks

    python -I team_regression.py
    python -I contained.py dev regress

The team check requires the local jarvis-team source and its isolated Python 3.12 runtime. It copies selected source, the team policy plugin and synthetic tests into D:/Jarvis-Team-Dev312. It exercises QA correction for CSV, Markdown and plain text, reopens the evidence database in a fresh sleep engine and verifies recall while the work remains in QA. It never releases tasks to production.

The second command runs the pinned Hermes tests matching tests/agent/test_memory*.py in the Python 3.14 AppContainer. It disables external pytest plugin discovery and repository-wide conftest fixtures. The recovery warning tests run in a second fresh AppContainer to isolate discovery state. Review .contained-turn314/state/upstream.txt and .contained-turn314/state/providers.txt together for outcomes and timings. Use python -I contained.py dev providers to rerun only the warning suite. This is a scoped compatibility check. The live turn, soak and recovery checks remain separate.

When history is enabled, reflection can read earlier questions from up to 14 prior dated evidence stores in the same isolated environment. Prior answers are excluded. The provider also respects the memory, semantic retrieval and skill switches.


### Interpreting the development checks

Run python -I hermes_wheels.py to cache hash-checked dependencies before the Windows tests. The Python 3.12 team runtime has its own wheel selection. Its external bridge endpoint is disabled. Only the staged Hermes copy changes Windows path diagnostics so logged profile names are readable without doubled backslashes. Test cases use a fresh plugin registry, and recovery scenarios create disposable Hermes homes. No upstream assertions are rewritten.

Run python -I contained.py dev extended for ten minutes of concurrent replay followed by integrity and restore checks. The original dev soak runs for five minutes. The Evolution viewer shows the latest load measurements and separate retrieval benchmarks. A match on an unrelated query counts against precision. The transfer questions are held apart from threshold selection. Neither benchmark measures production accuracy.

The jarvis_checklist tool exposes validated check names for the worker bound by the host. It accepts only a workflow and always returns verified=false. The host still checks current evidence. Learned record transformations support conversion from ISO calendar dates and splitting a field at exactly one supported delimiter. Malformed inputs yield no proposal.


The live conversation probe selects the current synthetic project fact from the recall response, excludes archived chat and rejects ambiguous evidence or an answer unsupported by the fact. This checks a constrained conversation with the real local model. The model has no write or execution option in this probe. Broader multi-tool routing needs separate evaluation.

Research references are scoped to the active workflow. The CSV, JSON and SQLite cases have their own local contracts and library references. A reference must match both the evidence context and the question. A source match cannot establish that a model hypothesis is true.


### Team QA with live local inference

    python -I contained.py dev crew

The offline development profile stages the local team source for three synthetic task types. It exercises planning, a simulated human plan approval, a failed submission, a corrected artifact and two independent examples per type. Each test reopens the sleep database, starts a fresh Hermes memory manager bound to Argus and lets local Qwen select a checklist for the artifact. A mismatched workflow fails closed. The host formats the returned check and verifies that tasks stay in QA. This command cannot authorize release.

Before plain-text training, two related workflows can suggest shared checks from their validated checklists. The host supplies compatible workflow names and supported checks. A suggestion cannot become an approval, and any target evidence suppresses it. The 30-night unit replay uses simulated dates and reopened databases. Elapsed overnight stability is a separate measurement.

### Eight-hour stability run

    python -I contained.py dev endurance

This runs one paced development test in D:/Jarvis-Stability-Dev with no scheduler or production connection. It requires 4 GiB of free disk space before staging. Batches of 16 transformations run with four callers, followed by a pause of up to 20 seconds. The worker stops if available physical memory falls below 2 GiB at a batch boundary. To stop at the next boundary, create an empty file named stop in D:/Jarvis-Stability-Dev/state. Remove only that stop file before a later run.

The development panel reads aggregate samples every two minutes. If the dashboard was already open on an older version, the updated panel becomes available at its next launch. The final sample alone does not prove success. Require a matching soak-summary.json, a PASS in state/result.txt covering restoration and a successful launcher exit. This test measures paced activity over elapsed time, not sustained peak throughput.

### Recovery rehearsal and release boundary

1. Use the separate development profile. Confirm the worker rejected production and checkout access before accepting results. Finish all writes and close the backing processes before saving.
2. Save into a new archive with a unique name. A pending SQLite journal or WAL blocks the snapshot. Close remaining writers and verify the database has settled before trying again. Never delete a journal to force the test through.
3. Keep the trusted SHA-256 receipt separate from the archive. Restore into a new empty location. Verify the manifest, pinned Hermes revision, database integrity, a known memory, a saved conversation, a checklist and a learned transformation with the restored backend.
4. On failure, leave the original profile intact. Keep the failed rehearsal isolated for diagnosis. A successful rehearsal validates only the covered synthetic state.
5. Before a release, rehearse the complete service stack on a disconnected guest, including its database, queues, worker state and configuration. Verify a rollback to the pre-upgrade copy there. Record any excluded state and confirm that no pending work is delivered twice. Deployment requires separate approval. Production Solar verification is deferred by request.

For continuation, see [Jarvis handoff](JARVIS_HANDOFF.md). Run python -I handoff_status.py for read-only endurance triage.
