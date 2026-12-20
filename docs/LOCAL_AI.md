# NightCity offline AI

In Build 54, open **Mac Ports & AI**. Use **AI Source Port** for C++ edits, **Inspect & Test** for read-only DLL review or a [local behavior trial](../evaluation/README.md), and **Single DLL** for [supported exports](PORTING.md). The results below describe specific experiments. Arithmetic accuracy does not predict plugin compatibility.

## DLL Lite 0.1

Choose **Mac Ports & AI → Inspect & Test → Quick DLL review → Choose DLL or ZIP…**. The reader accepts a Windows x64 DLL or up to eight DLLs in a ZIP, up to 64 MiB of DLL data. It reads exports without loading the library. Configuration strings do not establish whether a file is read, written or even used.

The decoder recognizes a limited set of straight-line operations on the low 32 bits of ECX and EDX through RET. Up to 64 candidates are sent to the offline model as normalized instructions. Names and paths stay out of the prompt. The model must match the deterministic decoder's expression exactly. Only the decoder's expression reaches C++ output. This check can already derive the supported expressions by itself. The model comparison measures agreement and does not demonstrate an advantage over the decoder alone.

A snippet describes only the low 32 bits of EAX. Original types, ABI, initialization, callbacks, file operations and game compatibility remain unknown. Even complete export coverage cannot certify a plugin. No DLL is executed, uploaded, installed or converted to a dylib by this tool.

### Evidence

- The [Qwen model](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct) fits the existing MLX runtime. Two adapters share one frozen 4-bit base. [LLM4Decompile](https://huggingface.co/LLM4Binary/llm4decompile-6.7b-v2) reports function-level re-executability on a different benchmark. No direct comparison on Windows plugins was performed.
- The new adapter used 1,135 training and 80 validation items, including 108 rejection examples across both splits. The source was synthetic. The run used 300 steps, rank 8 and 311,296 trainable parameters. Adapter SHA-256 is 57f5a2d93970dc7214992871dcaf3a175baa8bc49dc62fd5bdd8f4db93c74dcf.
- A separately linked DLL contained 80 original test functions with no exact normalized input overlap. Most use familiar formula families with new constants. Of 52 eligible exports, the untuned model matched 3 and the tuned model matched 52. The other 28 were excluded before inference. Compiled C++ matched the original formulas on 3,328 boundary cases. These tests used reference formulas, without executing Windows code.
- Separately reviewed [Input Loader v0.2.3](https://github.com/jackhumbert/cyberpunk2077-input-loader/releases/tag/v0.2.3), DLL SHA-256 33a57a4bacfe8a677de98b8fe338e0d9ddb184b851b6bd48587641d3423c9394. Four exports and five XML path strings were found. None qualified for inference. The [matching source](https://github.com/jackhumbert/cyberpunk2077-input-loader/blob/v0.2.3/src/Main.cpp) confirms callback registration and XML merging. Neither behavior was recovered. The third-party files are excluded from training and distribution.

### Reproduce the DLL evaluation

Prepare the environment and frozen weights as described below. Set LLVM_BIN to the directory containing LLVM 21 clang and llvm-objdump. Set ZIG to the absolute path of Zig 0.14.1 for its COFF linker. Evaluation uses the packaged adapter. Training writes separate checkpoints under .local-ai/training/dll/adapters.

~~~sh
.local-ai/venv/bin/python training/dll_examples.py
HF_HUB_OFFLINE=1 .local-ai/venv/bin/python -m mlx_lm.lora --config training/dll-lora.yaml
.local-ai/venv/bin/python training/evaluate_dll.py
~~~

## Port Lite 0.1

### Try source review

Open **Mac Ports & AI → AI Source Port → Choose source folder…**, choose the [example folder](../examples/PortLite) and click **Preview local changes**. Inspect the diff and export a patch if useful. The full build includes the model. The smaller build offers a one-time verified download from Hugging Face with ModelScope as a fallback. Neither path sends project files to a model service. Other providers require a separate selection and confirmation.

The local model handles selected Windows fixed-width types, literal millisecond delays, process identifiers, array lengths, memory clearing and a few declaration patterns. It produces line edits which are checked against a limited set of safe substitutions. Rejected edits and unsupported calls are reported by location. Original files are never rewritten during preview. Limits are 80 source files, 96 KiB total and 128 distinct candidate lines. The scanner is conservative around strings, complex macros and comments. It is not a full C++ parser. Check the actual semantics before using a change.

For reviewed builds, select the native profile and matching original ZIP, then disable source-only preview. The manager checks the source snapshot, ZIP and game identity again before building. Any unresolved item prevents the creation of a buildable local draft. A successful build still needs independent behavior testing. The model does not infer a missing DLL implementation.

## Training and measurements

The 4-bit Qwen2.5-Coder-1.5B-Instruct weights stay frozen. A separate rank-8 QLoRA adapter updates query and value projections on the last eight layers. We trained 311,296 parameters for 180 steps using 600 project-authored examples, with 60 additional validation examples. The full training environment is excluded from the app and source archive. [Licenses](../licenses/LOCAL_AI.md)

The held-out test in [evaluate.py](../training/evaluate.py) contains 25 synthetic single-line prompts with no exact input overlap with the training or validation splits. The tuned model matched 23 expected strings exactly. The base model matched 0 under this strict format criterion, often adding Markdown or extra lines. The two misses were a renamed function and an unnecessary refusal. These are narrow format and transformation tests sharing patterns with the training data. They cannot estimate real project compatibility or whole-mod success rates.

## Reproduce locally

Use an Apple Silicon Mac with Metal, the macOS SDK and Homebrew Python 3.14. The commands below keep the environment within this checkout. Follow the [build prerequisites](RELEASE.md) first, including the RED4ext archive and NIGHTCITY_FRAMEWORK_ZIPS setting. Network access is needed to provision dependencies and weights. Inference and training use local files.

```sh
/opt/homebrew/bin/python3.14 -m venv .local-ai/venv
.local-ai/venv/bin/python -m pip install --only-binary=:all: -r training/requirements.txt
.local-ai/venv/bin/python training/prepare_base.py
.local-ai/venv/bin/python training/make_examples.py
HF_HUB_OFFLINE=1 .local-ai/venv/bin/python -m mlx_lm.lora --config training/lora.yaml
.local-ai/venv/bin/python training/evaluate.py
NIGHTCITY_INCLUDE_WEIGHTS=1 bash app/build.sh
.local-ai/venv/bin/python scripts/check_local_ai.py "dist/Night City Mod Manager Preview.app"
```

Training writes new checkpoints under `.local-ai/training/adapters/`. Evaluation uses the frozen shipped adapter by default. To evaluate a new run, pass the candidate adapter as the first argument to `training/evaluate.py`. Training does not replace the shipped adapter or alter its expected checksum. The app verifies both model files and the selected release adapter before inference.

The small build uses `NIGHTCITY_INCLUDE_WEIGHTS=0 bash app/build.sh` with [runtime dependencies](../training/runtime-requirements.txt) and the same RED4ext inputs. Both build options include the MLX native runtime, tokenizer and both adapters. The full build additionally includes the model and tokenizer data. No Python installation, LM Studio server or API key is required to use the full app.

## Experimental statement ranking

Build 39 uses the frozen local model for comparisons. No new adapter is bundled. The optional developer scripts require the locally prepared, checksummed compiler-line corpus. The repository contains neither the paired code nor third-party plugin binaries. Both development projects use the MIT license. The comparison uses TweakXL v1.13.1 for training and internal validation and reserves ArchiveXL for a project-level transfer check. Input Loader, Lunar Phases and Red Data are excluded throughout.

The preparation step verifies local asset, source, license and alignment digests, removes repeated source statements and normalized instruction shapes across splits, and pairs each correct statement with a distractor from the same split. Both label orders are evaluated. An instruction span can correspond to several source operations after optimization, so these are weak compiler associations.

~~~sh
.local-ai/venv/bin/python3 -B training/statement_pairs.py
.local-ai/venv/bin/python3 -B -m mlx_lm lora --config training/statement-lora.yaml
.local-ai/venv/bin/python3 -B training/measure_statements.py
~~~

The adapter is a separate experiment. It ranked 81 of 165 examples correctly on ArchiveXL. The frozen model ranked 80 correctly. There were 40 gains and 39 losses. Ties count as misses. Neither result establishes useful transfer to unseen plugins. Both produced the same verified XML behavior on the development holdout. This experiment gives no basis for replacing the frozen model.
