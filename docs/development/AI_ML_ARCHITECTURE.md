# AI/ML Architecture

## Principles
Start with descriptive statistics and transparent baselines. Train only after validating labels, licences and splits. Split by match/person/source where appropriate to prevent leakage. Track code, data, configuration and model versions.

## Candidate tasks
| Task | Initial approach | Evaluation |
|---|---|---|
| Player profiles | Descriptive features | Metric checks and sample coverage |
| Matchups | Conditional rates and uncertainty | Small-sample review |
| Match/innings prediction | Logistic or tree baseline | Chronological holdout, calibration |
| Scenario simulation | Transparent probabilistic baseline | Backtesting |
| Shot recognition | Video classifier if labels support it | Match/source-separated test |
| Object detection | YOLO-family model if labels/licence permit | mAP and error review |
| Bowling action | Pose/action model only if annotations support it | Subject/match-separated evaluation |
| Coaching | Rules and curated knowledge first | Human review |

```mermaid
flowchart LR
 A[Validated dataset manifest] --> B[Versioned preprocessing]
 B --> C[Leakage-safe split]
 C --> D[Baseline]
 D --> E[Training]
 E --> F[Evaluation]
 F --> G{Acceptance met?}
 G -- No --> D
 G -- Yes --> H[Register model]
 H --> I[Inference service]
```

Report sample size, uncertainty, limitations and provenance. Use precision/recall/F1, mAP, MAE/RMSE or probability calibration metrics according to the task. Do not claim model accuracy before evaluation.
