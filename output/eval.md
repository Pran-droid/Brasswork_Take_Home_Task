# Drafting Evaluation Report

- Generated at: `2026-12-06 13:06:28Z`
- Dataset: `labelled_sample.jsonl` (30 samples, 3 runs each)
- Allowed tag vocabulary (8): `woodworking, electronics, 3d_printing, laser_cutting, textiles, metalwork, software, repair`

## Summary Comparison

| Mode / Label | Model | Tag Exact Match | Tag Micro-F1 | Tag Macro-F1 | `needs_review` Acc | `needs_review` F1 | Run-to-Run Tag Exact | Mean Latency (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `offline-deterministic` | `(none)` | 93.3% | 0.977 | 0.982 | 100.0% | 1.000 | 100.0% | 0.0001 |
| `hosted-gemini` | `gemini-3.1-flash-lite` | 90.0% | 0.966 | 0.971 | 100.0% | 1.000 | 100.0% | 3.6918 |
| `local-llamacpp` | `bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M` | 82.2% | 0.927 | 0.941 | 100.0% | 1.000 | 96.7% | 3.0107 |

## Detailed Results: `offline-deterministic` (`(none)`)

### Tag & `needs_review` Metrics

- **Tag Exact Match:** 93.3%
- **Tag Micro Precision / Recall / F1:** 0.955 / 1.000 / 0.977
- **Tag Macro-F1 / Mean Jaccard:** 0.982 / 0.972
- **`needs_review` Accuracy / Precision / Recall / F1:** 100.0% / 1.000 / 1.000 / 1.000
- **`needs_review` Confusion Matrix (Run 1):** `TP=4`, `FP=0`, `TN=26`, `FN=0`

### Run-to-Run Consistency (3 runs)

- **Identical Tag Set Across All Runs:** 100.0%
- **Mean Pairwise Tag Jaccard Across Runs:** 1.000
- **Identical `needs_review` Across All Runs:** 100.0%
- **Flaky Sample IDs:** `None`

### Latency

- **Mean / Median (p50) / p95:** 0.0001s / 0.0001s / 0.0002s
- **Min / Max / Total Wall Time:** 0.0000s / 0.0003s / 0.01s

### Error Cases (Run 1: 2 mismatched out of 30)

| Sample | Expected Tags | Predicted Tags | Exp Review | Got Review | Snippet |
| --- | --- | --- | --- | --- | --- |
| `S06` | `['software']` | `['electronics', 'software']` | `False` | `False` | I write Python scripts at work. / A sensor dashboard for my building's water tank. |
| `S12` | `['electronics', 'metalwork']` | `['electronics', 'metalwork', 'repair']` | `False` | `False` | I repair old radios as a hobby. I worked in a fabrication shop years ago. / A weather s... |

## Detailed Results: `hosted-gemini` (`gemini-3.1-flash-lite`)

### Tag & `needs_review` Metrics

- **Tag Exact Match:** 90.0%
- **Tag Micro Precision / Recall / F1:** 0.933 / 1.000 / 0.966
- **Tag Macro-F1 / Mean Jaccard:** 0.971 / 0.956
- **`needs_review` Accuracy / Precision / Recall / F1:** 100.0% / 1.000 / 1.000 / 1.000
- **`needs_review` Confusion Matrix (Run 1):** `TP=4`, `FP=0`, `TN=26`, `FN=0`

### Run-to-Run Consistency (3 runs)

- **Identical Tag Set Across All Runs:** 100.0%
- **Mean Pairwise Tag Jaccard Across Runs:** 1.000
- **Identical `needs_review` Across All Runs:** 100.0%
- **Flaky Sample IDs:** `None`

### Latency

- **Mean / Median (p50) / p95:** 3.6918s / 1.4869s / 15.0573s
- **Min / Max / Total Wall Time:** 1.0222s / 49.0237s / 332.89s

### Error Cases (Run 1: 3 mismatched out of 30)

| Sample | Expected Tags | Predicted Tags | Exp Review | Got Review | Snippet |
| --- | --- | --- | --- | --- | --- |
| `S05` | `['software']` | `['software', 'electronics']` | `False` | `False` | I write Python scripts at work. / Code for a small home-automation hub. |
| `S06` | `['software']` | `['software', 'electronics']` | `False` | `False` | I write Python scripts at work. / A sensor dashboard for my building's water tank. |
| `S12` | `['electronics', 'metalwork']` | `['electronics', 'repair', 'metalwork']` | `False` | `False` | I repair old radios as a hobby. I worked in a fabrication shop years ago. / A weather s... |

## Detailed Results: `local-llamacpp` (`bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M`)

### Tag & `needs_review` Metrics

- **Tag Exact Match:** 82.2%
- **Tag Micro Precision / Recall / F1:** 0.902 / 0.952 / 0.927
- **Tag Macro-F1 / Mean Jaccard:** 0.941 / 0.913
- **`needs_review` Accuracy / Precision / Recall / F1:** 100.0% / 1.000 / 1.000 / 1.000
- **`needs_review` Confusion Matrix (Run 1):** `TP=4`, `FP=0`, `TN=26`, `FN=0`

### Run-to-Run Consistency (3 runs)

- **Identical Tag Set Across All Runs:** 96.7%
- **Mean Pairwise Tag Jaccard Across Runs:** 0.993
- **Identical `needs_review` Across All Runs:** 100.0%
- **Flaky Sample IDs:** `S14`

### Latency

- **Mean / Median (p50) / p95:** 3.0107s / 2.8841s / 4.3330s
- **Min / Max / Total Wall Time:** 2.1120s / 10.7557s / 271.12s

### Error Cases (Run 1: 6 mismatched out of 30)

| Sample | Expected Tags | Predicted Tags | Exp Review | Got Review | Snippet |
| --- | --- | --- | --- | --- | --- |
| `S02` | `['3d_printing', 'software']` | `['software']` | `False` | `False` | I own a small printer but want to use bigger ones. I write Python scripts at work. / Br... |
| `S07` | `['textiles']` | `['textiles', '3d_printing']` | `False` | `False` | I knit and want to try a proper sewing machine. / A quilt made from old T-shirts. |
| `S10` | `['3d_printing']` | `['3d_printing', 'metalwork']` | `False` | `False` | I design parts in CAD and print them at a friend's place. / Replacement parts for my bi... |
| `S12` | `['electronics', 'metalwork']` | `['electronics', 'metalwork', 'repair']` | `False` | `False` | I repair old radios as a hobby. I worked in a fabrication shop years ago. / A weather s... |
| `S14` | `['software', 'textiles']` | `['electronics', 'software', 'textiles']` | `False` | `False` | I'm a programmer and want to pair my code with hardware. I do embroidery and want to le... |
| `S19` | `['metalwork', 'repair']` | `['repair', 'electronics']` | `False` | `False` | I worked in a fabrication shop years ago. I fix friends' broken gadgets. / A small barb... |
