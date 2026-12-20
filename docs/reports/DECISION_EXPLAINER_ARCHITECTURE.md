# CricIntel AI — Module 6: AI Cricket Decision Explainer
## Technical Architecture & Phased Implementation Blueprint

**Date:** 2026-12-18  
**Target Hardware:** Windows 11, 8 GB RAM, Intel i3-1215U (CPU-only, zero paid external APIs/LLMs/scraping)  
**Design Principle:** Reuse validated **Modules 2–5** single-scan caches and closed-form **Phase 5** linear/logistic/softmax weights — zero duplicated Parquet scans, zero fake causal claims, and 100% backward compatibility on existing `POST /api/v1/explainer/{player,matchup,team,venue,strategy}` contracts used by Home Dashboard's `RecentInsightsCard`.

---

## 1. End-to-End Layered System Architecture

```text
  React UI (Decision Explainer & AI Predictions Workspace)
    ├── Tab A: Prediction Driver Waterfall (Why Score / Win Prob Moved + Baseline vs Counterfactual)
    ├── Tab B: Player Performance Diagnosis (Cricket DNA Drivers: Boundaries vs Rotation, Pressure, Phases)
    ├── Tab C: Match & Tactical Decision Brief (Bat vs Bowl First, Bowling Change Proxy, Lineup Matchup)
    ├── Tab D: Team / Strategy Plan Explainer (Module 3 Confidence-Scored Weaknesses + H2H + Venue)
    └── Tab E: Historical Decision Review (Checkpoint Replay + Model Drivers + Alternative Comparison)
            │  HTTP JSON + Bounded LRU Cache (max 32 entries)
            ▼
  FastAPI Router (`src/api/routers/explainer.py`)
    ├── [Preserved Phase 4/B.C.] POST /explainer/player, /matchup, /team, /venue, /strategy
    ├── [New H.2/H.3] POST /explainer/prediction         (Closed-Form Feature + Counterfactual Attributions)
    ├── [New H.2/H.3] POST /explainer/match-decision     (Toss/Venue + Lineup/Bowling/Batting Decision Brief)
    └── [New H.2/H.3] POST /explainer/historical-review  (Zero-Leakage Checkpoint Replay & Attribution)
            │
            ▼
  Module 6 Decision Explanation Engine (`src/services/explainer.py` + `src/analytics/model_explainer.py`)
    ├── 1. Model Contribution Layer (`model_explainer.py`)
    │      Reads cached `StandardizedRidge`, `CalibratedLogistic`, `MultinomialSoftmax` weights (`data/models/*.json`)
    │      Computes exact additive contributions φ_j = w_j * z_j and counterfactual Δφ_j = w_j * (z'_j - z_j)
    ├── 2. Multi-Module Evidence Retrieval Layer (Reuses Existing Single-Scan Contexts)
    │      ├── Module 2 (`dna_profiles.py`): Batting/Bowling DNA, Pressure DNA, Consistency, Career Evolution
    │      ├── Module 3 (`exploitation.py`, `exploitation_rules.py`): Z-Score Cohort Deltas & 50/30/20 Confidence
    │      ├── Module 4 (`matchup_finder.py`, `matchup_rules.py`): Duel Attribution, Validated EB Shrinkage, Alternatives
    │      └── Module 5 (`simulator.py`, `simulation_scenarios.py`): Ball-Safe Math, Causal Priors, Presets
    ├── 3. Confidence, Sample Gate & Fallback Packaging Layer
    │      Separates observed stats vs statistical estimates vs heuristic proxies vs `unsupported_gaps`
    └── 4. Deterministic Narrative Synthesizer
           Plain-English cricket summaries grounded strictly in formatted statistical evidence & model signs
```

---

## 2. Exact Mathematical Design of Model Contribution Layer (`src/analytics/model_explainer.py`)

Every active Phase 5 model transforms input vector $x \in \mathbb{R}^p$ (possibly with `np.nan` for omitted runtime fields such as `wickets_last_5_overs`) using train-learned medians $m$, means $\mu$, and scales $\sigma$:
$$\tilde{x}_j = \begin{cases} m_j & \text{if } x_j \text{ is NaN (flagged } \texttt{is\_imputed=true}\text{)} \\ x_j & \text{otherwise} \end{cases}, \qquad z_j = \frac{\tilde{x}_j - \mu_j}{\sigma_j}$$

### 2.1 Ridge Score Projection (`StandardizedRidgeRegressor`, 5 models)
- **Baseline attribution (runs vs. cohort mean $\mu_y$):** $\phi_j(x) = w_j z_j$, satisfying $\mu_y + \sum_{j=1}^p \phi_j(x) = \hat{y}_{\text{rem}}(x)$.
- **Counterfactual attribution ($x \to x'$):** $\Delta \phi_j = w_j (z'_j - z_j)$, satisfying $\sum_{j=1}^p \Delta \phi_j = \hat{y}(x') - \hat{y}(x)$.

### 2.2 Binary Win Probability (`CalibratedLogisticClassifier`, 8 models)
- **Calibrated log-odds:** $\eta(x) = \text{platt\_shift} + \text{platt\_scale} \cdot \left(b + \sum_{j=1}^p w_j z_j\right)$, with $\hat{p}(x) = \sigma(\eta(x))$.
- **Baseline log-odds contribution per feature:** $\phi_j^{\text{logit}}(x) = \text{platt\_scale} \cdot w_j \cdot z_j$.
- **Counterfactual delta attribution:** $\Delta \phi_j^{\text{logit}} = \text{platt\_scale} \cdot w_j \cdot (z'_j - z_j)$, plus exact probability delta magnitude $\Delta \hat{p} = \hat{p}(x') - \hat{p}(x)$ decomposed proportionally across changed features ($\Delta p_j = \Delta \hat{p} \cdot \frac{\Delta \phi_j^{\text{logit}}}{\sum_k \Delta \phi_k^{\text{logit}}}$ when $\sum_k \Delta \phi_k^{\text{logit}} \neq 0$) for human-readable percentage-point waterfalls without black-box sampling noise.

### 2.3 Test 3-Class Outcome (`MultinomialSoftmaxClassifier`, `test_fc_male_outcome_3class_v1`)
- **Scaled class logits:** $\eta_c(x) = \frac{b_c + \sum_{j=1}^p W_{j,c} z_j}{T}$ for $c \in \{\text{team1\_win}, \text{team2\_win}, \text{draw}\}$.
- **Attribution for selected target outcome $c$ (default: batting team win or Draw):** $\phi_{j,c}(x) = \frac{W_{j,c} z_j}{T}$ (and counterfactual shift $\Delta \phi_{j,c} = \frac{W_{j,c} (z'_j - z_j)}{T}$).

### 2.4 Feature Grouping & Domain Labels
To avoid overwhelming analysts with `19–24` raw variables, features map cleanly into grouped cricket concepts (`Score & Wickets State`, `Run-Rate & Tempo Pressure`, `Historical Venue & Team Priors`, `Format & Competition Context`) while preserving per-feature attribution inspection.

---

## 3. Evidence Retrieval Upgrades (Reusing Modules 2–5)

1. **`explain_player` Upgrade (Backward Compatible `DecisionExplanation` + Rich Evidence):**
   - Route universal requests through `build_player_dna_bundle` / `build_batting_dna_profile` / `build_bowling_dna_profile` (single-scan `PlayerDNAContext` LRU cache) instead of 4 redundant Parquet passes.
   - Surface boundary-vs-rotation balance, format-aware phases (`new_ball`/`middle_overs`/`late_innings` vs `powerplay`/`middle`/`death`), consistency (`30+/50+/100+`, `3W/4W/5W`), and Pressure DNA inside `statistical_evidence` while preserving existing keys (`batting`, `bowling`, `is_low_sample`, etc.) for `test_api_explainer.py`.
2. **`explain_matchup` Upgrade:**
   - Pull Module 4 `build_duel_intelligence` (exact legal-ball & bowler-credited wicket attribution, Hundred `5`-ball overs, `T20`/`Test_FC` EB shrunk SR clearly labelled `is_estimate: true`, confidence level, and `alternatives` preview).
3. **`explain_strategy` Universal Venue Fix:**
   - Include `UNIVERSAL_TABLES["venues"]` in `known_venues` when `use_uni=True` so non-IPL Strategy Lab plans retrieve universal venue benchmarks cleanly.
4. **New Decision Endpoints (`/api/v1/explainer/*`):**
   - **`POST /api/v1/explainer/prediction`:** Accepts `WhatIfSimulationRequest` (+ optional `scenario: WhatIfScenarioOverrides`), returns baseline prediction + exact top positive/negative feature drivers + optional counterfactual attribution waterfall, `models_used` with held-out metrics, `feature_fallbacks`, `methodology: "exact_linear_additive"` (explicitly NOT SHAP/LIME), and `unsupported_gaps`. Blocked cleanly with `400 UNSUPPORTED_MODEL_COHORT` for `Test_FC / female`.
   - **`POST /api/v1/explainer/match-decision`:** Evaluates a strategic decision across 3 supported modes:
     - `"toss_venue_choice"` (Bat vs Field: Module 3 Team Chasing-vs-Setting split + Opponent Chasing-vs-Setting + Venue `bat_first_win_pct`/`chase_win_pct` + Inn 1 baseline simulation context)
     - `"bowling_selection"` (Bowler vs Lineup/Team: Module 4 `build_lineup_intelligence` + `build_alternative_matchups` + Module 5 `tactical-impact` proxy explicitly tagged `is_heuristic_proxy: true`)
     - `"batting_order_shift"` (Promoted vs Replaced Batter: Module 2 Batting DNA comparison + Pressure DNA + Module 5 `tactical-impact` proxy explicitly tagged `is_heuristic_proxy: true`)
   - **`POST /api/v1/explainer/historical-review`:** Given `{ match_id, innings_number?, overs_checkpoint?, counterfactual?: WhatIfScenarioOverrides }`, loads `load_match_simulation_preset` (zero-leakage `< match_date` priors & `<= checkpoint_balls`), evaluates historical state drivers + optional alternative counterfactual comparison + actual observed match outcome context (`matches.parquet`), explicitly stating historical alternatives are **statistical counterfactuals, not certain outcomes**.

---

## 4. Confidence, Sample Gating & Provenance Schema

Every new Module 6 response extends clear epistemic labeling:
- `methodology`: `"exact_linear_additive"` | `"hybrid_evidence_heuristic_proxy"` | `"historical_rule_synthesis"`
- `confidence`: Score (`0–100`) & tier (`strong` | `moderate` | `directional` | `insufficient`) reused cleanly from Module 3 (`50%` sample / `30%` Z-magnitude / `20%` recency) and Module 4 format ball thresholds.
- `distinctions`: Explicit booleans (`is_estimate`, `is_heuristic_proxy`, `uses_native_player_ml: false`, `proves_causation: false`).
- `unsupported_gaps`: Structured list highlighting absent `pace_vs_spin_splits`, `handedness_and_bowling_arm_splits`, `field_placements`, and `pitch_weather_conditions`.

---

## 5. Frontend Architecture & Navigation Plan (Phase H.4)

- **Route Alignment:** Upgrade `/ai-predictions` in `App.tsx` (or expose **Decision Explainer & AI Insights** cleanly under `/ai-predictions` — matching `QuickToolsCard` badge & `navigation.ts` description — OR keep `/ai-predictions` + alias `/decision-explainer` sharing `DecisionExplainerPage.tsx` without disrupting `NAV_ROUTES` tests in `dashboard.test.tsx`!).
  - *Critical Regression Note:* `dashboard.test.tsx` asserts all 12 `NAV_ROUTES` links exist in the sidebar! Keeping `NAV_ROUTES` count = `12` by upgrading `id: 'ai-predictions'` (route `/ai-predictions`, titled `AI Decision Explainer & Predictions`, matching `/AI Predictions/i` regex in tests!) preserves `dashboard.test.tsx` 100% cleanly!
- **Components (`frontend/src/components/explainer/`):**
  - `PredictionAttributionPanel.tsx` (Recharts diverging horizontal bar chart of $\phi_j$ / $\Delta \phi_j$ drivers + `feature_fallbacks` imputation tags + uncertainty intervals)
  - `PlayerDiagnosisPanel.tsx` (Batter/Bowler "Why performing well/poorly" cards powered by Cricket DNA splits)
  - `MatchDecisionPanel.tsx` (Toss Bat-vs-Field brief, Bowling Allocation / Batting Order proxy with `Heuristic Proxy` badge)
  - `HistoricalDecisionReviewPanel.tsx` (Historical match checkpoint replay + counterfactual "what if?" driver comparison with strict non-certainty disclaimer)
  - Reuse `ModelEvidenceSection` / `simulationApi.ts` catalog & model registry helpers cleanly.

---

## 6. Proposed Phased Implementation Roadmap (Phases H.1–H.5)

| Phase | Scope | Exit Criteria |
|---|---|---|
| **Phase H.1: Audit & Architecture** | *(This deliverable)* Read-only audit (`DECISION_EXPLAINER_AUDIT.md`) & architecture (`DECISION_EXPLAINER_ARCHITECTURE.md`). | Complete gap inventory, exact math spec, and no false claims. |
| **Phase H.2: Core Contribution & Evidence Engine** | Implement `src/analytics/model_explainer.py` (exact additive attributions for Ridge, Platt Logistic, Softmax) + upgrade `src/services/explainer.py` to reuse Modules 2–5 single-scan contexts + fix universal venue resolution in `explain_strategy`. | Unit tests verifying $\sum \phi_j + \text{bias/intercept} == \text{raw prediction}$ to `1e-6`, zero-leakage priors, and existing `test_api_explainer.py` backward compatibility. |
| **Phase H.3: Explainer APIs & Historical Review** | Expose `/api/v1/explainer/prediction`, `/match-decision`, `/historical-review` in `src/api/routers/explainer.py` with full universal cohort coverage & `UNSUPPORTED_MODEL_COHORT` block for `Test_FC female`. | Full API contract, error code (`400`/`404`/`422`), `< 50 ms` model attribution latency, and full `pytest` regression pass. |
| **Phase H.4: AI Decision Explainer React UI** | Create `frontend/src/api/explainerApi.ts`, `DecisionExplainerPage.tsx` (wired on `/ai-predictions` & `/decision-explainer`), diverging waterfall charts, Vitest tests, and live `1440×900` & `390×844` browser E2E. | `tsc`, Vite build, complete Vitest, and 0-console-error browser pass. |
| **Phase H.5: Final Module 6 Integration & Validation** | Independent reconciliation of feature attributions against `data/models/*.json` weights, raw Parquet evidence parity across all 7 formats & Men's/Women's cohorts, cross-module regression, and final sign-off report. | Full **PASS** verification across backend, frontend, and documentation. |
