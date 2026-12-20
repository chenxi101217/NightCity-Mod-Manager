# Native behavior evaluation for RC.6

This is an unpublished development harness. It creates test-only candidates in a separate build area. Choose **Steam for Mac**, then **Mac Ports & AI → Inspect & Test → Local behavior trial**. This trial produces no installable ZIP. For the separate export workflow, see [Single DLL](../docs/PORTING.md).

## Scope and evidence

The first test family is [Input Loader v0.2.3](https://github.com/jackhumbert/cyberpunk2077-input-loader/releases/tag/v0.2.3) under MIT. The entire family is excluded from training. The [reference source](https://github.com/jackhumbert/cyberpunk2077-input-loader/blob/v0.2.3/src/Main.cpp) was used to author the test contract. The generator receives raw DLL bytes through stdin. Its sandbox denies network access and reads of the test directory, release fixtures, training files, Git history and the earlier RC.5 checkout. A preflight verifies two read denials. The original archive is retained only as a test fixture. No third-party mod is distributed here.

The generation process uses frozen Qwen2.5-Coder 1.5B 4-bit weights. It does not use the arithmetic adapter. LLVM 21 supplies import and export listings and bounded x64 disassembly. An SDK-aware analysis tracks argument values, stack slots, indirect calls and chained unwind regions. It associates string references and likely initializer groups with call sites. These heuristics are incomplete and do not establish semantic equivalence.

The local model proposes the transformation, schema, routing, extra argument type and record policies. A hand-authored XML runtime implements generic operations. Build 38 needed three downstream corrections. Build 39 supplies structured observations to the model and keeps name, order and mutation checks as independent safeguards. The generated evidence.json records decisions, comparison scores and checks. Neither the XML runtime nor the SDK interpreter was learned. No family name, hash or fixed DLL offset selects an implementation. Several prompts and heuristics were refined during development on this case. This is a development holdout excluded from training, not an unbiased estimate on unseen families.

## Reproduce locally

Use an Apple Silicon Mac with the command line tools, Homebrew LLVM 21 and the [offline AI environment](../docs/LOCAL_AI.md). Place the pinned [RED4ext Mac 0.3.0](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0) and Input Loader archives outside the repo. Run from the repository root.

~~~sh
/opt/homebrew/bin/python3.14 -B evaluation/prepare.py /path/to/input_loader_v0.2.3.zip /path/to/RED4ext-macOS-arm64-0.3.0.zip
/opt/homebrew/bin/python3.14 -B evaluation/input_oracle.py
bash evaluation/reproduce.sh .local-ai/eval/inputs/input_loader.dll
bash evaluation/reproduce.sh .local-ai/eval/inputs/only.zip
~~~

Pass the two resulting directories under .local-ai/eval/generated-* to evaluation/audit.py. A nonzero status indicates failure. No network, game launch, Windows code execution, live installation or package export is part of these commands. The native host loads only constrained, regenerated and compared test code. Do not pass arbitrary native plugins to this host.

## Round one

Both input forms generated identical source and proposals. Four exports were checked in two newly compiled arm64 libraries. The signed candidates passed the pinned official checker. It reported that the address database was inapplicable. The native test host exercised the actual SDK function-pointer layout and checked registration, event ordering, two process launches with changed inputs, dynamic paths, replacement, append, routing, invalid entries, fallback and original file integrity. Each run passed all 14 cases. The empty control passed the official checker but failed registration as intended. A previous candidate passed 7 of the first 9 cases. Its incorrect replacement and ordering decisions were retained in the experiment log.

## Round two

The signed build now includes the generation worker and a separately selected test contract. Selection uses the SHA-256 of the raw DLL after generation. The worker does not see the verification manifest or reference source. It emits a C++ project without taking C++ code from the model. Unknown builds lack an admission contract and cannot enter the native host. The trial never executes a Windows DLL.

The [Mac loader](https://github.com/codeman101/RED4ext-macos/blob/v0.3.0/src/dll/PluginBase.cpp) passes a dynamic library handle into Main. The runtime resolves the owning module and peer modules through their Query symbols. The host uses a different working directory and a second signed library to exercise relative file registration. Three additional cases cover peer-relative input, traversal rejection and a missing cache directory. All 17 cases passed for the raw DLL and a ZIP with a renamed copy. This is still one development family.

The signed app test reads two target XML files, checks the target identity and pins the checker and database before copying them. It stages only the generated test candidate through the manager's real native preview and journal code. The temporary directory uses the host executable's UUID and a non-installable in-memory payload. The run checks a new install, replacement, two rollbacks, the full XML record tree and two newly added records. On the local 2.5.0 configuration, 414 context records and 571 mapping records were preserved. Neither the game executable nor the original mod is run.

## Round three

The test journal reserves two exact XML paths. Each generated file carries a transaction ID, path and content digest before the atomic rename. Rollback verifies these values and restores the previous file and attributes, or removes a new file. A mismatched receipt or external content change blocks rollback. These attributes track provenance in the test directory. They are not a security boundary against an actor with write access.

Two additional MIT families are held out from training. [RedData 0.11.1](https://github.com/rayshader/cp2077-red-data/releases/tag/v0.11.1) provides a DLL and separate scripts. Only the DLL enters the trial. No supported game-state registration is recovered. [Lunar Phases 1.0.5](https://github.com/rmkmodding/lunar-phases/releases/tag/v1.0.5) has three observed callbacks. Build 33 could only report the callback names. Build 35 verifies a subset of their shared state. These are two failures of end-to-end recovery. Neither passes a full independent behavior contract. The baseline predates the new diagnostic messages. No model tuning used these families.

For the packaged check, supply an optional third argument to evaluation/prepare.py pointing to a directory containing both original archives named in holdouts.json. Preparation checks archive and DLL digests and copies only the selected files into the ignored evaluation area.

Run the packaged test after provisioning the above fixtures and building the full local app. It requires NIGHTCITY_TEST_ROOT to point to an explicitly prepared /private/tmp/nc-regress.*/executable-only fixture. Automatic game discovery is disabled.

~~~sh
/opt/homebrew/bin/python3.14 -B scripts/check_behavior_app.py "dist/Night City Mod Manager Preview.app"
~~~

## Local fallback rehearsal

Build 34 derives one backup location from the ordered source paths of the regenerated project. The backup must have the same filename as an already validated local XML snapshot and a single plugin subdirectory. The temporary installer stages the snapshot and candidate together, then restores both on rollback. This is a manager policy. The model did not recover missing assets.

The native host checks primary preference, missing and malformed primary files, rejection of two invalid copies and refusal to overwrite external changes. It compares file identity and contents to rule out stale output. The initial local configuration must be valid. No game XML is embedded in either distribution.

The reference contract comes from source review. At that stage there was no Windows execution trace. Round nine adds an independent comparison. Tests do not establish that the game selects the generated cache files. The Windows archive contains a platform INI and an external fallback XML. Mac routing and in-game loading remain open. The snapshot preserves the local version and does not establish equivalence to the original external XML. Cache cleanup has been exercised only in temporary directories. The trial binds the generated library to the disposable installation and its host using the manager journal. The app removes its workspace on normal exit and refuses to issue an installable package.

## Round four

The [Lunar Phases registration and update code](https://github.com/rmkmodding/lunar-phases/blob/v1.0.5/src/Main.cpp) and [phase count](https://github.com/rmkmodding/lunar-phases/blob/v1.0.5/src/LunarPhases.hpp) inform only the test expectations. The generator matches aligned writable globals, instructions on all normal return paths, one directly called operation shared with an initializer and a bounded increment. A generic SDK adapter preserves grouped event slots and is also used by the XML candidate. The standalone executable observes call counts without performing the opaque operation. It uses the SDK convention for enter and exit returns when the binary result is unknown. Only the update return is recovered here.

The partial trial checks two SDK registrations, three callbacks, an activation flag and the counter during entry, updates, shutdown and re-entry. It does not recover texture loading, resource lifetime, lighting or engine interaction. Both the original DLL and a renamed ZIP must still report an incomplete result. No state-probe library is created or installed. There is no neural inference on this path.

After preparing the test fixtures, run the following from the repository root.

~~~sh
bash evaluation/reproduce.sh .local-ai/eval/inputs/lunar-phases.dll state
~~~

The probe is regenerated from bounded integers and trusted sources before compilation. The independent suite also changes two limits, an activation value, the update return and a generated file to verify rejection. The partial trace cannot authorize a package.

## Round five

The Mac loader keeps a separate list per phase. Its [registration bridge](https://github.com/codeman101/RED4ext-macos/blob/v0.3.0/src/dll/v1/Funcs.cpp) passes through the three function pointers. [StateSystem::Run](https://github.com/codeman101/RED4ext-macos/blob/v0.3.0/src/dll/Systems/StateSystem.cpp) removes a callback returning true from its own list. The running state [forwards each phase](https://github.com/codeman101/RED4ext-macos/blob/v0.3.0/src/dll/States/RunningState.cpp) to that system.

Build 36 distinguishes eight direct-call scenarios from three simulated dispatch scenarios. A direct second entry resets the counter. In a continuing loader session the completed entry has already been removed, while the update that returned false remains active. This does not prove that a live game re-registers callbacks across sessions. The XML host also dispatches an exit twice in one process and verifies that the second event leaves the cache untouched. A separate launch must process fresh input. The XML result binds both the test host source and the independent contract to the run.

## Round six

Build 37 removes the test-only environment switch. The manager records the installation directory and executable identity, the library path and digest, the expected committed journal digest and the cache baselines in the staged library's extended attributes. The runtime checks the binding under the installer lock at load and again at dispatch. This guards against stale copies and accidental changes. It cannot protect against a writer that can replace both the library and its metadata.

Nine negative checks cover a busy transaction, a missing binding, relocation, host replacement, pending and rollback states, journal changes and journal removal. Both new and replacement installations also roll back between registration and dispatch. These checks run only in temporary roots. Platform routing and live consumption of the XML remain unverified.

## Round seven

Build 38 sends the two in-memory staging slots through the normal scanner, dependency resolver and destination preview. It checks the expected hashes even when an ordinary size and CRC comparison reports no change. The approved library and a local fallback move only into temporary installations.

The SDK host observes file identities and SHA-256 values at registration, after each of eight transitions and at unload. Both files must change on BaseInitialization.OnExit alone. A bounded parser accepts one complete sequence of enter and exit events from the local milestone log. It rejects extra or reordered transitions and uses an explicitly simulated sequence when necessary. No per-frame events or actual plugin dispatch can be inferred from that log.

The platform check reads direct INI files under the Mac platform directory. Matching Player/Input keys are only configuration hints. The independent test contract uses the PC archive to identify expected settings. No settings or archive XML are supplied to the generator. The developer runner separately checks the unmodified archive trees, replacement of existing named records and an append with the primary mapping file missing. These three cases exercise 830 original records. They are separate from the 18 tests that run inside the app. The archived XML and local XML differ, so the app retains the local snapshot policy. No Windows code runs and no archive assets are redistributed.

## Round eight

Build 39 rotates the labels of two to four options and averages the model scores for each option. The score margin is not a probability. The XML development holdout includes four comparisons. Each comparison had an individual winner that varied with label position. The aggregated choices were stable on both input forms. An unrelated control with meaningless names assigned both groups to the same file, which would leave an output uncovered. The project builder still requires a nonempty assignment for every destination.

The new developer check takes an isolated run directory. It removes the call-order and mutation overrides and disables lexical matching after inference. It regenerates a constrained project, compares C++ bytes and runs the native host and independent archive checks. The model still receives instruction-derived observations, including the sibling rewrites and repeated calls identified by hand-authored analysis. It does not infer those facts directly from raw bytes.

~~~sh
.local-ai/venv/bin/python3 -B evaluation/compare_decisions.py .local-ai/eval/generated-EXAMPLE
~~~

The 18 host cases and three archive cases passed with downstream corrections disabled for both input forms. This covers one plugin version twice. It does not establish general recovery, live loading or cache consumption. No package was authorized.

## Round nine

Build 40 compares native behavior with **recorded execution of the pinned Windows DLL**. Two runs under CrossOver 26.3.0 produced identical registration and callback transcripts and 26 matching XML trees per run. The Windows DLL reported the legacy compatibility value 0 and registered BaseInitialization.OnExit. The Mac candidate uses the current v1 interface. Both hosts check the callback slots and dispatch timing. The comparison covers behavior and normalized XML structure, including record order. It does not require identical bytes, SDK version numbers, comments or formatting.

The 13 scenarios shared by both hosts include nested replacement, appending children, dynamic and relative registration, fallback after invalid input and a load-time snapshot. Five more tests run on Mac only. They cover callback removal, existing cache replacement, calls from a second module, rejection of path traversal and a missing cache directory. These five are excluded from the Windows match count.

The app checks the pinned trace after isolated generation. It verifies the DLL identity, exact set of shared cases, input digests, the recorded registration and timing sequence, and both normalized output digests for every shared case. The app does not ship the original DLL, the Windows test executable, a bottle or any game XML. Changing the comparison data, fixture input or output fails verification. The developer audit also rejects a stale or partial report.

The game launch is explicitly skipped. CrossOver runs the Windows plugin inside a controlled SDK fixture, not a live engine. Neither host proves platform configuration selection or actual engine consumption. Installation and rollback remain confined to disposable copies. No installable mod is authorized by these results.

The separate developer fixture under windows/ is excluded from the app. It uses a standalone console program built with LLVM and LLD 21 for x86-64 Windows and a private, disposable CrossOver prefix. Its capture driver accepts only the locked release fixture and test executable. The macOS profile denies TCP and reads of user directories apart from the CrossOver app. It limits writes to the temporary prefix, its local Wine socket directory and the null device. The checks require the pinned build, sandbox and input identities before running. Two captures are compared before the non-executable digest table is accepted. Each run requires empty cache outputs before dispatch. The table is a test artifact and never enters the generator or training corpus.

## Round ten

Build 41 retains the 13 Windows measurements from round nine. A second fixture recorded the remaining five scenarios twice in a disposable CrossOver environment. Both captures agreed. The app checks the original trace and `windows_extra.json` against separate digests. It verifies both launches of the stale-cache case. The peer test uses a second loaded module. The completion test observes the DLL returning success and simulates callback removal in the host.

The new Mac build matched 16 of 18 Windows observations. The two expected differences stay visible. The Mac runtime creates the missing cache directory and rejects a peer path containing a parent component. The Windows fixture produced no cache files in the first case and merged the parent-relative file in the second. Both differences must match the explicit Mac expectations. Unexpected changes fail the comparison.

`evaluation/isolated_transaction.py` reuses an archived model proposal and generates a new temporary binary. It requires the ignored round-nine inputs. It checks the real installer binding and rollback on an independent executable copy with synthetic XML. A separate signed SDK host receives its own transaction, loads the candidate and verifies the log, configuration references, cache outputs and rollback. The host never inherits the executable copy's identity. The Mac INI and log paths are explicit manager policy. The model did not infer them.

The supplied executable is never launched. Loader inspection and SDK host results do not establish live activation, settings precedence or engine consumption. No installable plugin is emitted. No new model training or new plugin family is claimed.
