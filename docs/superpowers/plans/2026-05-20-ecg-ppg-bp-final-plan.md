# ECG+PPG Public-Dataset Blood Pressure Benchmark Final Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reproducible public-dataset ECG+PPG blood pressure benchmark that is scientifically defensible, leakage-resistant, and practically executable, with a primary endpoint that makes `MAE <= 5 mmHg` and `RMSE < 8 mmHg` achievable only under an explicitly scoped one-point calibration protocol.

**Architecture:** Use `PulseDB v2_0` as the main benchmark family, keep timing-sensitive modeling on `Vital`-synchronized data only, and separate any `MIMIC-BP`, raw `VitalDB`, or `MIMIC-IV` experiments into clearly labeled tracks so that source overlap never contaminates the main claim. The modeling stack progresses from handcrafted-feature baselines to a dual-branch waveform model and then to a fusion model with optional ABP reconstruction and a timing-aware branch only where synchronization is trustworthy.

**Tech Stack:** Python 3.11, NumPy, SciPy, Pandas or Polars, PyTorch, scikit-learn, XGBoost or LightGBM, PyYAML, Pydantic, wfdb, vitaldb, NeuroKit2 or BioSPPy, Matplotlib, Seaborn, pytest

---

## 1. Locked Research Scope

- Primary endpoint:
  - `PulseDB subject-wise one-point calibration`
  - Report `SBP/DBP MAE`, `RMSE`, `ME ± SD`
  - Success target: `MAE <= 5 mmHg`, `RMSE < 8 mmHg`, `|ME| <= 5 mmHg`, `SD <= 8 mmHg`
- Secondary endpoint:
  - `PulseDB strict subject-wise calibration-free`
  - Treat as a generalization endpoint, not the primary success criterion
  - Stage target: `SBP MAE <= 10 mmHg`, `DBP MAE <= 7 mmHg`
- External endpoint:
  - Frozen-model evaluation on `MIMIC-IV Waveform Database` if enough matched `ECG + PPG + ABP` records remain after screening
  - If `MIMIC-IV` is too small after QC, report that external validation is inconclusive rather than swapping in a weaker claim source
- Non-goals:
  - Do not claim wearable-world performance from ICU or OR waveform data
  - Do not present calibration-based numbers as calibration-free performance
  - Do not treat raw `VitalDB` or `MIMIC-BP` as external to `PulseDB`

## 2. Dataset Policy and Lineage Guardrails

### 2.1 Main benchmark family

- Main dataset: `PulseDB v2_0`
- Main uses:
  - subject-wise model development
  - calibration-free testing
  - one-point calibration testing
  - AAMI-style reporting

### 2.2 Timing-sensitive support family

- Preferred timing-aware source:
  - `PulseDB supplementary Vital-only subsets`
- Optional raw support source:
  - `VitalDB`
- Allowed uses:
  - validating your own preprocessing and fiducial extraction pipeline
  - timing-aware ablations such as `PAT/PTT`
  - sanity-checking whether a timing branch really helps `SBP`
- Hard rule:
  - If the main model is trained on full `PulseDB`, raw `VitalDB` is not an external test set
  - Any training that directly uses raw `VitalDB` must be labeled as a separate experiment family unless overlapping Vital-origin subjects are explicitly removed from the `PulseDB` training pool

### 2.3 Optional auxiliary benchmark family

- Optional dataset: `MIMIC-BP`
- Allowed use:
  - a lightweight, separately reported MIMIC-only baseline track
- Hard rule:
  - Do not mix `PulseDB` and `MIMIC-BP` in the same training or tuning family unless you first prove there is no overlapping source lineage at the subject or record level
  - Do not fine-tune a `PulseDB` model on `MIMIC-BP` and then present that as a clean benchmark result

### 2.4 External validation family

- Preferred source: `MIMIC-IV Waveform Database`
- Fallback:
  - `UCI Cuff-Less BP` may be used only as an appendix smoke test because it lacks the subject metadata needed for a strict subject-wise claim
- Hard rule:
  - Final main tables must not rely on `UCI` as external evidence

## 3. Non-Negotiable Anti-Leakage Rules

- A subject can appear in exactly one of `train`, `val`, or `test` inside a benchmark family.
- Windowing happens after subject split assignment, never before.
- Adjacent or overlapping windows from one subject cannot cross split boundaries.
- All normalization statistics are fit on `train` only.
- Hyperparameter tuning can only see `train` and `val`.
- One-point calibration windows are selected from test subjects after model weights are frozen.
- Calibration windows cannot be reused for test metric aggregation.
- `PulseDB`, `VitalDB`, `MIMIC-III`, and `MIMIC-BP` must carry a lineage field in the manifest so every experiment can enforce source-family exclusions.
- Any experiment that changes the dataset family, split policy, or calibration policy must write a new experiment tag instead of overwriting old results.

## 4. Locked Signal, Window, and Label Rules

- Main window length: `10 s`
- Main sample rate: `125 Hz`
- Optional internal ablation:
  - `8 s` windows may be explored, but all headline results stay on `10 s`
- Filters:
  - ECG: `0.5-35 Hz`
  - PPG: `0.5-12 Hz`
  - optional `50/60 Hz` notch when needed
- Derived channels:
  - `PPG`
  - `dPPG`
  - `ddPPG`
  - raw `ECG`
- QC rules for retaining a window:
  - heart rate in `[40, 180]`
  - at least `6` valid beats in a `10 s` window
  - no more than `20%` beat rejection
  - `SBP` in `[70, 220]`
  - `DBP` in `[40, 130]`
  - pulse pressure in `[20, 120]`
  - no flat or saturated ABP span beyond a short tolerance
  - ECG R-peaks and PPG peaks or feet must be detectable for windows that feed timing features
- Window labels:
  - derive beat-level `SBP`, `DBP`
  - aggregate window labels by median beat values
  - compute `MAP = DBP + (SBP - DBP) / 3`
- Reporting rule:
  - every exported window must carry `quality_flag`, `quality_reason`, `lineage_family`, `subject_id`, `record_id`, and `split`

## 5. Model Roadmap

### 5.1 Baseline A: Handcrafted feature regressor

- Inputs:
  - PPG morphology
  - HR and RR features
  - timing features only on synchronized subsets
  - optional demographics
- Model:
  - `XGBoost` or `LightGBM`
- Purpose:
  - create a fast sanity floor
  - verify whether timing and morphology features behave as expected
  - expose leakage or label issues early

### 5.2 Baseline B: Dual-branch waveform model

- ECG branch:
  - compact `1D ResNet`
- PPG branch:
  - `1D ResNet` over `PPG + dPPG + ddPPG`
- Fusion:
  - concatenate pooled embeddings plus demographics
- Outputs:
  - `SBP`, `DBP`, `MAP`
- Purpose:
  - establish the first end-to-end raw-waveform benchmark

### 5.3 Main model: Fusion encoder with optional timing and ABP auxiliary head

- Always-on inputs:
  - `ECG`
  - `PPG`
  - `dPPG`
  - `ddPPG`
  - demographics when available
- Conditional inputs:
  - timing features such as `PAT/PTT` only on trusted synchronized subsets
- Heads:
  - regression head for `SBP/DBP/MAP`
  - optional `ABP` reconstruction head
  - optional quality-consistency head
- Rationale:
  - the auxiliary `ABP` head is the main research upgrade from the implementation-only plan because it constrains the model toward hemodynamic structure instead of pure label memorization

## 6. Calibration Policy

### 6.1 Calibration-free

- Definition:
  - the model sees no cuff BP from the test subject at inference
- Use:
  - secondary endpoint
  - real generalization assessment

### 6.2 One-point calibration

- Definition:
  - each test subject contributes exactly one held-out cuff BP anchor after training is frozen
- Allowed correction:
  - additive bias correction first
  - affine correction as an ablation
- Use:
  - primary endpoint
  - main path toward `MAE <= 5` and `RMSE < 8`

### 6.3 Exploratory calibration

- Optional:
  - two-point or three-point calibration
- Reporting rule:
  - appendix only unless the user explicitly changes the primary endpoint

## 7. Locked Evaluation Protocols

### Protocol A: PulseDB subject-wise calibration-free

- Train on `PulseDB train`
- Tune on `PulseDB val`
- Test once on locked `PulseDB calibration-free test`
- Report:
  - `SBP` and `DBP` separately
  - `MAE`, `RMSE`, `ME`, `SD`, `Pearson r`, `R^2`
  - Bland-Altman plots

### Protocol B: PulseDB subject-wise one-point calibration

- Freeze the best model from Protocol A
- Select one calibration anchor per test subject
- Apply one-point correction without changing model weights
- Report:
  - `SBP` and `DBP` separately
  - `MAE`, `RMSE`, `ME`, `SD`
  - same plots and subgroup tables as Protocol A
- AAMI-style note:
  - highlight whether `|ME| <= 5` and `SD <= 8` are met

### Protocol C: External frozen-model validation

- Use the checkpoint locked before seeing external metrics
- Preferred test source: `MIMIC-IV waveform`
- Report:
  - sample count after QC
  - whether demographics were available
  - domain shift versus PulseDB
- If too few usable cases remain:
  - record the failure to validate externally and stop
  - do not swap in a weaker external claim source for the headline result

## 8. Required Error Analysis

- By `SBP` range
- By `DBP` range
- By age band
- By sex
- By BMI if available
- By heart-rate band
- By signal-quality bucket
- By source lineage:
  - `PulseDB-MIMIC`
  - `PulseDB-Vital`
  - external source

## 9. Proposed Repository Layout

- `pyproject.toml`: project dependencies and entry points
- `configs/project.yaml`: dataset roots, QC thresholds, split policy, training defaults
- `src/bpbench/config.py`: typed config loader
- `src/bpbench/data/contracts.py`: manifest and window schemas with lineage fields
- `src/bpbench/data/build_manifest.py`: raw-record manifest builder and split writer
- `src/bpbench/data/preprocess.py`: filtering, resampling, windowing, derived channels, QC
- `src/bpbench/data/labels.py`: beat parsing and window-level label generation
- `src/bpbench/features/handcrafted.py`: morphology and timing features
- `src/bpbench/models/xgb_baseline.py`: classical baseline
- `src/bpbench/models/fusion_cnn.py`: dual-branch waveform model
- `src/bpbench/models/fusion_multitask.py`: main fusion model with optional auxiliary heads
- `src/bpbench/train.py`: training loop and checkpointing
- `src/bpbench/eval/calibration.py`: one-point calibration utilities
- `src/bpbench/eval/protocols.py`: locked evaluation runners
- `src/bpbench/eval/report.py`: metrics, plots, subgroup summaries, audit tables
- `scripts/run_stage1.py`: dataset manifest and preprocessing
- `scripts/run_stage2.py`: handcrafted baseline
- `scripts/run_stage3.py`: waveform baseline
- `scripts/run_stage4.py`: multitask model and calibration
- `tests/...`: unit and smoke tests

## 10. Milestones and Acceptance Gates

- Stage 0:
  - protocol is frozen and dataset lineage rules are written into config
- Stage 1:
  - dataset build is reproducible
  - split files pass anti-leakage tests
  - window manifests include lineage and QC reason fields
- Stage 2:
  - handcrafted baseline runs end to end on the main PulseDB family
  - beats a constant predictor on both `SBP` and `DBP`
- Stage 3:
  - waveform baseline beats handcrafted baseline on `PulseDB val`
- Stage 4:
  - calibration-free locked test reaches at least `SBP MAE <= 10` and `DBP MAE <= 7`
- Stage 5:
  - one-point calibration locked test reaches `MAE <= 5`, `RMSE < 8`, `|ME| <= 5`, `SD <= 8`
- Stage 6:
  - external frozen-model result is reported without any architecture or threshold retuning

## 11. Implementation Tasks

### Task 1: Scaffold the benchmark package

**Files:**
- Create: `pyproject.toml`
- Create: `configs/project.yaml`
- Create: `src/bpbench/__init__.py`
- Create: `src/bpbench/config.py`
- Create: `tests/test_imports.py`

- [ ] Add package metadata and pinned core dependencies.
- [ ] Add a typed config loader that reads dataset roots, QC thresholds, and lineage rules.
- [ ] Add a smoke test that imports the package and loads the config.

### Task 2: Build manifests, lineage tags, and fixed splits

**Files:**
- Create: `src/bpbench/data/contracts.py`
- Create: `src/bpbench/data/build_manifest.py`
- Create: `tests/data/test_build_manifest.py`

- [ ] Define manifest records with `dataset_name`, `lineage_family`, `subject_id`, `record_id`, and waveform paths.
- [ ] Implement subject-wise split assignment before windowing.
- [ ] Add tests proving a subject never lands in more than one split.
- [ ] Add tests proving a lineage exclusion rule can block invalid train-test combinations.

### Task 3: Implement preprocessing, derived channels, and QC

**Files:**
- Create: `src/bpbench/data/preprocess.py`
- Create: `tests/data/test_preprocess.py`

- [ ] Implement filtering and resampling to `125 Hz`.
- [ ] Implement fixed `10 s` non-overlapping windows.
- [ ] Generate `PPG`, `dPPG`, `ddPPG`, and filtered `ECG`.
- [ ] Export QC flags and rejection reasons per window.

### Task 4: Implement ABP label extraction and feature generation

**Files:**
- Create: `src/bpbench/data/labels.py`
- Create: `src/bpbench/features/handcrafted.py`
- Create: `tests/data/test_labels.py`
- Create: `tests/features/test_handcrafted.py`

- [ ] Extract beat-level `SBP/DBP`.
- [ ] Aggregate window labels with medians.
- [ ] Compute morphology features for all windows.
- [ ] Compute timing features only for synchronized subsets.

### Task 5: Ship the handcrafted baseline

**Files:**
- Create: `src/bpbench/models/xgb_baseline.py`
- Create: `tests/models/test_xgb_baseline.py`

- [ ] Train one regressor for `SBP` and one for `DBP`, or a wrapped multi-output baseline.
- [ ] Compare against a constant predictor.
- [ ] Save feature importances and subgroup validation metrics.

### Task 6: Ship the waveform baseline

**Files:**
- Create: `src/bpbench/models/fusion_cnn.py`
- Create: `src/bpbench/train.py`
- Create: `tests/models/test_fusion_cnn.py`

- [ ] Build the dual-branch ECG and PPG encoder.
- [ ] Train on the main PulseDB family with a fixed validation protocol.
- [ ] Save calibration-free validation metrics and the best checkpoint.

### Task 7: Add the main multitask model

**Files:**
- Create: `src/bpbench/models/fusion_multitask.py`
- Create: `tests/models/test_fusion_multitask.py`

- [ ] Add the optional `ABP` auxiliary head.
- [ ] Gate the timing branch so it runs only when synchronized inputs are present.
- [ ] Add an ablation flag to disable timing features or auxiliary losses.

### Task 8: Lock calibration and evaluation

**Files:**
- Create: `src/bpbench/eval/calibration.py`
- Create: `src/bpbench/eval/protocols.py`
- Create: `src/bpbench/eval/report.py`
- Create: `tests/eval/test_protocols.py`

- [ ] Implement one-point calibration from frozen predictions.
- [ ] Lock the three protocol runners.
- [ ] Compute `MAE`, `RMSE`, `ME`, `SD`, `r`, `R^2`, and subgroup tables.
- [ ] Write a report artifact that separates calibration-free, one-point calibration, and external results.

### Task 9: Add stage runners and audit outputs

**Files:**
- Create: `scripts/run_stage1.py`
- Create: `scripts/run_stage2.py`
- Create: `scripts/run_stage3.py`
- Create: `scripts/run_stage4.py`

- [ ] Add one command entry per stage.
- [ ] Emit an experiment audit JSON with dataset family, split hash, calibration policy, and checkpoint id.
- [ ] Refuse to run a forbidden dataset combination unless an override flag is accompanied by an explicit separate experiment family id.

## 12. Experimental Execution Order

1. Build manifests for `PulseDB` and verify subject-wise split integrity.
2. Run preprocessing and QC on a small subject subset, then on the full main family.
3. Train the handcrafted baseline and save validation tables.
4. Train the waveform baseline on the main family.
5. Train the multitask model with the `ABP` auxiliary head.
6. Run frozen calibration-free testing once.
7. Run one-point calibration on frozen test predictions.
8. Run the external frozen-model evaluation on `MIMIC-IV`.
9. Optionally run separate appendix experiments on `MIMIC-BP` or raw `VitalDB`, but never merge them into the main result table.

## 13. Risk Register and Mitigations

- Risk: false external validation caused by source overlap.
  - Mitigation: treat `PulseDB`, `VitalDB`, and `MIMIC-BP` as overlapping families by default.
- Risk: timing features are corrupted by misalignment.
  - Mitigation: only enable `PAT/PTT` features on trusted synchronized subsets.
- Risk: label noise from poor ABP segments caps performance.
  - Mitigation: export beat-level QC and aggregate labels with medians.
- Risk: calibration gains are misreported as model generalization.
  - Mitigation: keep calibration-free and one-point calibration in separate top-level tables.
- Risk: the primary endpoint is achieved only on easy BP ranges.
  - Mitigation: require subgroup reporting by BP range and quality bucket.

## 14. Commands to Run After Implementation

- `python -m pytest -v`
- `python -m bpbench.data.build_manifest --config configs/project.yaml --dataset pulsedb`
- `python scripts/run_stage1.py`
- `python scripts/run_stage2.py`
- `python scripts/run_stage3.py`
- `python scripts/run_stage4.py`

## 15. Expected Deliverables

- A reproducible codebase with fixed subject-wise splits and lineage-aware manifests
- One handcrafted baseline, one waveform baseline, and one multitask main model
- Three locked evaluation protocols with separate calibration-free and one-point calibration tables
- A report that states the main claim is `PulseDB subject-wise one-point calibration`
- A secondary report for strict calibration-free performance
- An external validation appendix that is either cleanly frozen on `MIMIC-IV` or explicitly marked inconclusive
