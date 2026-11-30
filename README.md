# Frequency-coded online SSVEP

Run `frequency_online_experiment.py` from this directory. The shared EEG recorder,
stimulator, timing diagnostics and three decoding methods are included here so
the original `ssvep_online` program is not changed.

## Configuration

- FS = 2000 Hz, raw EEG window = 200 samples = 100 ms, unchanged 10 filter bands.
- M2 uses 10/11 Hz; M4 uses 9/10/11/12 Hz. Initial stimulus phases are all zero.
- Targets use independent 50% duty square waves, generated from the displayed
  frame number. Each training run and test run restarts at frame zero; cue changes
  do not reset the stimulus.
- All target rising edges may trigger a prediction. A single complete EEG window
  is compared with all classes using the frozen model indexed by the observed
  onset frame within the one-second cycle. Multiple targets rising on the same
  displayed frame form one event, one training epoch and one prediction. The
  observed target set is preserved in `trigger_targets`; the legacy `edge` field
  is only its first target, not the model selector.
- Each phase condition must contain at least `min_samples` windows from each cue
  class before fitting. The original ten training blocks and up to two extra
  blocks remain in place. Actual counts are in `training.json`.
- LDA, TRCA and eTRCA use all decimated samples (1000 Hz). LDA's
  `lda_time_stride` now defaults to 1; the previous setting of 4 used 250 Hz
  features to reduce fitting cost. With six channels, LDA now has 600 rather
  than 150 features per band. Retrain models for the new feature grid.
  The filter bands and raw 100 ms window duration are unchanged.

## Commands

Phase keys now use `display_frame_v2`; previous frozen models must be retrained.
M2 has 20 groups at 120/600 Hz. M4 has 35 groups at 120 Hz and 36 at 600 Hz.
Each group contains all cue classes. A displayed event is identified by
`(stimulus_id, edge_frame)`; different frames mapped to the same EEG sample are
not merged. `phase_mapping_diagnostics.json` reports merged rises, repeated
frames, and different-frame/same-sample collisions. No minimum decode interval
has been added.

From PowerShell in this folder:

```powershell
uv sync --locked
uv run python .\frequency_online_experiment.py --config .\frequency_config_120hz.json
uv run python .\frequency_online_experiment.py --config .\frequency_config_600hz.json
uv run python .\frequency_online_experiment.py --task-m 2
```

The display refresh rate must match the configuration. The program waits for
fresh amplifier data before showing the initial SPACE prompt and before each
test. Train, freeze, and the three randomized test methods follow the existing
online program. The `--simulate --headless` mode checks program flow; its
accuracy is not evidence of human EEG decoding performance.

Example short software check:

```powershell
uv run python .\frequency_online_experiment.py --simulate --headless --task-m 2 --training-blocks 1 --train-cue-seconds 2 2 --skip-seconds 0.2 --min-samples 2 --online-seconds 1 --test-warmup-seconds 0.1
```

Run results are stored under `online_results/`. Check `phase_conditions.json`,
`phase_mapping_diagnostics.json`, `training.json`, `predictions.json`, frame
intervals and the three test summaries. The mapping uses software-presented
frames and batched EEG state snapshots, so it does not measure physical light
onset. A recorded rising edge with ambiguous frame mapping is skipped. As with
the existing online program, uncued runs produce predictions without an
accuracy value. Existing phase-coded MAT files cannot validate this new
frequency-coded decoder.

## Stimulus presentation and timing records

The same `timing_diagnostics.py` and `render_trace.py` probes used by
`ssvep_online` are included. `timing_diagnostics` defaults to `true`.

| File | Presentation and timing fields |
|---|---|
| `frames.csv` | Global `frame`, `stimulus_id`, local `stimulus_frame`, `swap_before`, `swap_after`, `interval`, `stage`, `segment`, `cue`, `test_id`, `method`, target `intensity`, `displayed_prediction`, `decoder_backlog_samples` |
| `events.json` | Stage/cue transitions at `time`, plus segment, cue, stimulus/frame, test/method and `sample_write` |
| `frame_timing.csv` | Loop/schedule, prediction read, clear/target/cue/feedback drawing, flush/swap, event polling, state publication and log boundaries; drawing thread CPU time |
| `timing_diagnostics_summary.json` | Long frame intervals above 1.5 nominal periods, component durations and nearby GC/window events |
| `gc_events.json`, `window_events.json` | Main-process GC and window focus/minimize/refresh/resize events |
| `render_trace_context.json` | Drawing/worker process IDs, thread ID, display/GL context and perf_counter/QPC/UTC/ETW anchors |
| `batches.csv`, `decoder_batches.csv` | EEG receive/state-snapshot/publication timing, consumed sample ranges and decoder backlog |
| `predictions.json` | `edge_frame`, `edge_sample`, `phase_key`, trigger targets, EEG window bounds, `publication_time`, lag and publication status |

Inspect `frames.csv` by `stimulus_id` and `stimulus_frame`; join frame timing
by the global `frame` column. Display-frame identities and EEG sample indices
are separate coordinates. State values in `recording.npz` are batched host
snapshots, not physical light or ADC timestamps. Likewise, a decoder publication
can precede the later frame that displays its feedback.

`--no-timing-diagnostics` disables the detailed timing/context probes; basic
frame/event/prediction/acquisition records remain. ETW anchors do not start a
Windows system trace automatically. This repository includes the runtime
probes; the separate WPR capture/analysis scripts remain in `ssvep_online`.

`usb_acquisition_benchmark.py` provides the SDK connection and bounded-call
helpers used by real acquisition. Results, models, diagnostic traces, local
environments and smoke-test directories are excluded from Git.

## Validate a recorded frequency run

Run the validator from this directory, using the original result directory:

```powershell
uv run python .\validate_frequency_run.py .\online_results\YOUR_RUN
```

The validator reads the saved configuration, including `lda_time_stride`.
Existing 250 Hz runs are checked at 250 Hz; new default runs use 1000 Hz.
It requires `display_frame_v2` frequency recordings and the original
`config.json`, `summary.json`, `recording.npz`, `training.json`,
`frozen_model.joblib`, `phase_conditions.json`, `events.json`,
`predictions.json`, and `decoder_batches.csv`. Keep `batches.csv` and
`phase_mapping_diagnostics.json` with the run as well. Load model files from
your own experiments: joblib deserialization executes Python objects.

Validation follows this sequence:

1. Check configuration, array lengths, sampling rate, finite values, label and
   intensity correspondence, sample validity, acquisition drops, and the
   displayed-frame square-wave formula. Mark simulated/incomplete runs.
2. Rebuild windows from the decoder's consumed recording prefix. Compare the
   complete ordered training index and the phase-by-class count table; check
   training stage, segment, cue label, validity and cue skip interval.
3. Recompute frozen predictions for every reconstructed test event, checking
   frame identity, phase key, trigger targets, window bounds, class scores and
   predicted labels. Verify that removing test cue labels leaves the event
   routing and EEG features unchanged. An independent linear/correlation
   calculation checks model scoring. A full-array causal filter reference
   checks the first training/test window in each observed phase group.
4. Check frozen-model configuration, training provenance and feature shapes.
   Independently average every TRCA/eTRCA template and construct its covariance
   matrices to check the saved weight is a top generalized eigenvector. Refit
   every first- and second-layer LDA using the recorded training windows and
   compare coefficients/intercepts. Refitting runs one group/band at a time.
5. Check publication status, test boundaries, prediction labels, ordering and
   lag. Independently integrate held published predictions against cues and
   compare both full and switch-excluded-600ms metrics with `summary.json`.
6. Export per-test switch curves, recovery events and time-weighted confusion
   tables. No fitting uses online test labels. Uncued runs skip cue-based
   performance metrics while retaining the computational checks.

Results go into `YOUR_RUN/validation_frequency/`:

| File | Contents |
|---|---|
| `validation_report.json`, `validation_report.txt` | Check status, failure counts/examples, software versions and scope |
| `training_counts.csv` | One row per phase condition and class |
| `prediction_replay.csv` | Saved/replayed labels and score error for each logged event |
| `metrics.json` | Recomputed time accuracy, masked accuracy and recovery summary |
| `switch_curve.csv` | Held-output accuracy at each offset, with the contributing switch count |
| `switch_events.csv` | Each switch, follow-up duration, recovery onset and confirmation time |
| `confusion_seconds.csv` | Seconds per cue/output pair; output 0 includes time before first prediction |

The default switch range is -0.3 to +2 seconds in 25 ms steps. Recovery is the
onset of the first continuously correct interval lasting 200 ms; confirmation
is 200 ms later. Unrecovered switches remain in the table, and the reported
median uses recovered switches only. Curves stop at adjacent switches and test
boundaries and report their varying denominators. These are descriptive
within-run results; overlapping windows are not independent subjects/trials.

```powershell
uv run python .\validate_frequency_run.py .\online_results\YOUR_RUN --before 0.3 --after 2 --step 0.025 --hold-seconds 0.2
uv run python .\validate_frequency_run.py .\online_results\YOUR_RUN --skip-refit --output .\online_results\YOUR_RUN\validation_quick
uv run python -m unittest test_frequency_online test_validate_frequency_run -v
```

Exit code 0 means the executed checks passed (possibly with warnings), 1 means
a failed check/error, and 2 means incomplete verification. `--skip-refit`
always reports incomplete verification. The full run verifies computational
consistency and describes performance; it does not certify physical onset
timing or that the participant followed every cue. The decoder's publication
time is the scoring clock, distinct from the later feedback display frame.
Refitting uses the original in-sample LDA stacking rule; agreement is not an
independent estimate of generalization. Use the original dependency versions
when investigating a numerical mismatch. Increasing LDA from 150 to 600
features per band increases fitting cost and covariance storage; measure
`fit_seconds` and prediction lag on the experiment computer.


## ??????????????

???? run ????????????? `pipeline_timing_summary.json` ?
`pipeline_timing_summary.txt`?????????????????????????
????????????????????????????????????

?????

- `batches.csv`?? 0 ??? `batch_id`?????? `stage/test_id/stimulus_id`?
- `decoder_batches.csv`?? 0 ??? `decoder_batch_id`?????/???
  `epochs_ready` ??????????????????????
- `predictions.json`?run ?? 1 ??? `prediction_id`?????????
  `decoder_batch_id`?`classification_start/end`????????????????
- `frames.csv`????????????? `read_prediction_id/read_prediction_time`?
  `prediction_read_end`?`feedback_enabled`??? 0 ????????????
  ??????????????????????????????
- `summary.json`?`pipeline_diagnostics_schema=1`?

????????? `perf_counter`????????????????/????????
??????????????????????????????????????????
???????? `lag_seconds`??????????????????????????
?????????????????????????????????????
`swap_after` ????????????????????????????

???????????????????????????
???????????????????????????????????????
????????????????????????????????????????
????????????? run ?????????????
????/???????????????????? EEG ?????????

???????? run ???????????????

```powershell
.\.venv\Scripts\python.exe pipeline_diagnostics.py .\online_results\RUN
```

????????????????????????????????????????
??? 100 ms ??????????????????????????????????
??????????????????600 Hz ?????????????????
