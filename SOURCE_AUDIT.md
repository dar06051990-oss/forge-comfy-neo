# Source and compatibility audit — v1.0.3 stable

> Historical audit of the original v1.0.3 tagged source. Version 1.1.0 and later contain source and runtime changes; the historical checksums and test results below do not describe those versions.

Source baseline: user-provided `comfymax-h3-neo-embedded-dev01.zip`, with the final
DEV33 patch applied (`forge_h3/ui.py` and `scripts/comfy_engine_tab.py` match
`Comfy-Engine-DEV33-LAZY-UNLOAD-ON-GENERATE.zip`).

The initial v1.0.0/v1.0.1 transition did not require rewriting Comfy's engine.
The shared changes were predominantly Comfy Engine → Comfy Neo branding,
the new Install/Update UI, ANIMA LoRA alias handling and the fix for Forge
sending the Hires-only `Use same scheduler` sentinel into Comfy's scheduler.
The v1.0.2 candidate added per-process worker logs, loopback port fallback,
and hidden-process launcher options.

The working archive includes ComfyUI v0.44.0 under `runtime/core`; the candidate
Git package uses the same pinned upstream commit
`bdb0816a292d221efeb6ec4ae41bcdff3f91fc86`, downloading that source at
first install. The earlier audit matched main.py, comfy/samplers.py,
comfy/model_management.py, comfyui_version.py and requirements.txt to that commit.

New in v1.0.3 RC1: when the **entire** `runtime/venv` folder is absent, an obsolete
`private_env_ready.json` marker is saved aside so the user can reinstall from the
pinned recipe using Install. A partly present private venv is **never** silently
replaced. Model files and Forge's Python environment are not changed.

## Validation summary for v1.0.3 Stable

- In this build environment: **147 offline unit tests**, **93 passed**, **54 skipped** (GPU/Forge dependencies unavailable). Python source compile checks passed.
- Separately, the user confirmed working v1.0.3 RC2 generation, no extra window, and cleanup of owned subprocesses on Windows; then confirmed a fresh installation of the full RC2 package and successful operation.
- These Windows observations were reported by the user, not independently reproduced inside this build environment. Concurrent operation of two Forge instances is **not** claimed tested.
- Stable v1.0.3 uses the same runtime/inference/process code as RC2. Only version labels, changelog, publishing and audit documentation changed.


## Exclusions from the Git package

The archive does not include `runtime/core`, `runtime/venv`, uv binaries,
models, user presets, locally generated data, `__pycache__`, caches or any
absolute runtime paths. See `.gitignore` and `SOURCE_SHA256.json`.

## Windows process lifecycle — v1.0.3 RC2

Replaced the default watcher subprocess with a kill-on-close Windows Job Object.
The Comfy worker is added to the job at launch, and after checking process
ancestry, the real Python listener is also enrolled to cover the Windows
virtual-environment redirector race. The websocket relay belongs to this job
as well. If job assignment is unavailable, the fallback watchdog now uses
`CREATE_NO_WINDOW` without `DETACHED_PROCESS`, as required by Windows.
This is source-level validation, not an observed Windows/GPU end-to-end test.

## Stable package provenance

Original source: `Forge-Comfy-Neo-v1.0.3-RC2-Git.zip`. All non-versioned runtime and generation Python files retain the original RC2 SHA-256 checksums; see `SOURCE_SHA256.json` for the stable archive.


## v1.2.0 compatibility validation (2026-12-14)

Source: Forge-Comfy-Neo-1.1.0-Compatibility-Preview-1.zip applied to main commit 520c72ecdfc615e9225133a00f9629b4834365af. The adapter blob is ad81ec235d099a3dc83c93f869a2c69f7c15ad83. Four existing Python sources were transformed using the archive's exact anchored replacement operations. All 14 standalone adapter tests passed again. No private runtime or dependency changes.

The project owner supplied successful Windows/RTX 4070 logs for Neo 2.33 (legacy API, torch 2.14.0+cu130) and Neo 2.34 (JSON API, torch 2.15.0+cu134). Neo 2.33 completed H3 Video (including Pika H3 Flex), H3 Image and ANIMA with/without LoRA; Neo 2.34 completed ANIMA and H3 Image. Invalid dimensions and a non-recognized custom ANIMA encoder were rejected as expected by existing validators. H3 Video on Neo 2.34 and other untested workflows are not certified. The historical v1.0.3 checksums remain unchanged.
