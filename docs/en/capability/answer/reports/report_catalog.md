# SPECTRA report catalog

**English** · [한국어](../../../../capability/answer/reports/report_catalog.md)

These report types use SPECTRA's knowledge graph (KG) and vector database (VDB).

Seven generation scripts support nine report types. By default, the agent in the current conversation reads the evidence from the original prompt and writes the narrative or BW/SCS and modulation position JSON. The generator applies the existing evidence checks, calculations, and rendering. A separate CLI is available for automated delegation. `--no-llm` produces an incomplete data draft. The meeting analysis report is the representative measured workflow. To confirm a particular report is complete, examine the actual data scope, checks on the finished report, and independent review. See the [distribution readiness guide](../../../common/process/internal_deployment_readiness.md) for setup checks and completion criteria. Verify results on the PC that ran the new installation.

## Prerequisites for meeting reports

Use a work checkout with the meeting's KG and the VDB required by the report type. `--smoke` verifies build, retrieval, and update connections on small representative samples of TS, meetings, TDoc, CR, TR, and email. Use those samples to practice a question or a PUSCH feature plan. To write a meeting report, build the scope for the meetings you intend to analyze separately. When preparing meeting materials, follow the [work scope, planning, execution, and handoff procedure in the installation guide](../../../common/process/internal_install_guide.md#52-select-the-data-for-your-work).

<a id="승인-cli-설정과-실행-모드"></a>

## Write and resume task packs in the current conversation

Set `PY` once to the absolute path of the release virtual environment Python as described in the [installation guide](../../../common/process/internal_install_guide.md#51-%EA%B3%B5%EC%8B%9D-ts-%ED%95%9C-%EA%B0%9C%EB%A1%9C-%EC%B2%98%EC%9D%8C-%EA%B2%80%EC%A6%9D%ED%95%9C%EB%8B%A4). Keep using that variable throughout the guides below. Work from the code checkout that has the needed meeting data and the `.env` for the correct databases. The smoke test's `source_only_work_root` is for practicing a question or a PUSCH feature plan on representative materials. Run meeting reports from a work checkout with the KG and VDB required by the chosen report type.

In default `session` mode, the agent in the current VS Code conversation makes the judgments. If you enabled automated delegation earlier, return to the default as follows.

```bash
: "${PY:?Keep the absolute PY path set in the installation guide}"
unset SPECTRA_REPORT_AGENT_MODE
```

1. Run the guide's generation command without `--no-llm`. When a judgment needs to be written, the generator reports exit code **4** and the task-pack path and waits.
2. Ask the current agent to read `prompt.txt` and `request.json` from that directory and verify the originals, writing rules, and data scope.
3. Copy the `response_template` object from `request.json`. Fill `agent` with the actual author identity and `text` with the response in the requested format, then save it as `response.json` in the same directory. Retain `schema`, `prompt_sha256`, and `requested_max_tokens`. For position JSON requests, put the original JSON object or array into the `text` string.
4. Rerun the same generation command with the same working directory, data scope, and arguments. The generator reuses accepted responses. If it emits another task pack, repeat the steps. The generator passes accepted responses to the existing checks and calculations and renders a report after it accepts all required judgments.

Task packs default to `logs/capability/answer/reports/agent-calls/session-{prompt SHA256}-{request limit}`. Identical prompts and request limits reuse the same directory. If you set `SPECTRA_REPORT_AGENT_LOG_DIR`, choose a path under `logs` in the active code checkout.

When it accepts a response, the generator saves `response.txt`. `receipt.json` links the SHA256 hashes of the original prompt, request, response JSON, body, and acceptance code. `returned` indicates acceptance of the response. In a session run, `report_validation` remains `pending`. An input validation error stops with exit code **2**. Preserve accepted responses and run records. To revise a response or after changing acceptance code, set a new `SPECTRA_REPORT_AGENT_LOG_DIR` and review again. The `requested_max_tokens` comparison is part of checking request identity.

### Optional automated delegation through an approved CLI

Automated delegation calls the existing approved JSON CLI **only if `SPECTRA_REPORT_AGENT_MODE=cli` is explicitly set**. This is an example for Codex with company authentication already configured. For Claude, choose `approved_agent_claude_json.json`.

```bash
export SPECTRA_REPORT_AGENT_MODE=cli
export SPECTRA_AGENT_RUNNER_CONFIG=scripts/common/bootstrap/config/approved_agent_codex_json.json
"$PY" -B scripts/common/bootstrap/doctor.py --agent-only --probe-agent
```

Run the same generation command afterward. Each CLI call saves `prompt.txt`, `response.txt`, and `receipt.json`. The generator uses the existing checks and rendering after receiving the response. To return to the current conversation as the default, run `unset SPECTRA_REPORT_AGENT_MODE`.

### Checks and completion

Apply these rules to run records and JSON.

- Use unique keys and finite numeric values in configuration and response JSON.
- Retain original required fields and schema for position JSON, as well as existing evidence and numerical checks. Review individual failures, warnings, and automated corrections, and verify completion against the originals and independent review.
- Timeouts, malformed JSON, and missing required claim fields fail. Resolve the issue and rerun. Use a new log location as described above when changing a response that was already accepted.

`--no-llm` generates an incomplete data draft without agent judgments. For BW/SCS and modulation in particular, company position extraction and judgments that depend on it remain incomplete. An empty draft result is not evidence that a company had no position. For meeting analysis, `--analysis-json` rerenders saved data and reviewed analysis with zero new DB lookups and zero new agent calls. It applies both the original checks and the final checks. To record completion, include the database scope, original sources and evidence IDs, applicable validator results, independent review, and the final file SHA.

---

## Meeting reports

### Technical meeting analysis
> Analyze activity across one RAN1 meeting. Report TDoc processing, all resolutions (agreements, conclusions, and working assumptions), technical synthesis by domain, company contributions, and an appendix indexing the originals. Show **what was decided and who contributed** at the meeting.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_meeting_report.py` |
| Guide | `docs/capability/answer/reports/meeting_report_guide.md` |
| Data sources | Neo4j KG |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

### Meeting briefing
> Summarize key decisions and the status of FFS (Further Study) across multiple meetings by domain. Help standards managers quickly see **what happened in recent meetings**.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_trend_report.py --persona manager` |
| Guide | `docs/capability/answer/reports/meeting_brief_guide.md` |
| Data sources | Neo4j KG and Qdrant VDB (`tdoc_chunks`, `cr_chunks`) |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

### Pre-meeting TDoc review
> Score risk across the TDocs submitted for an upcoming meeting. Analyze possible conflicts, specification impact, and positions by company to inform meeting preparation.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_premeeting_review.py` |
| Guide | `docs/capability/answer/reports/premeeting_review_guide.md` |
| Data sources | Neo4j KG and Qdrant VDB (`ts_sections`, `cr_chunks`, `tr_sections`) |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

---

## Technical analysis reports

### Standardization trend analysis
> Track time series for contribution growth by domain, FFS convergence, and competitor TDocs cited by agreements per 100 submissions. Use strategy, manager, or engineer views. The analysis helps strategy and planning teams understand technology direction and the competitive landscape.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_trend_report.py` |
| Guide | `docs/capability/answer/reports/trend_report_guide.md` |
| Data sources | Neo4j KG and Qdrant VDB (`tdoc_chunks`, `ts_sections`, `tr_sections` for the strategy view) |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

### Specification change impact
> Aggregate changes by specification using CRs and rate each change's implementation impact as high, medium, or low. Help PHY engineers see **what changed in the specifications and what they need to implement**.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_trend_report.py --persona engineer` |
| Guide | `docs/capability/answer/reports/spec_impact_guide.md` |
| Data sources | Neo4j KG and Qdrant VDB (`ts_sections`, `cr_chunks`, `tr_sections`) |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

---

## Technical decision reports

### Implementation direction analysis
> Track agreement history for a technology such as CSI Port over time. Record each issue in a matrix as settled, partially settled, direction agreed, or unresolved. Use the evidence to judge when implementation can start and to guide parameter selection.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_csi_port_report.py` |
| Guide | `docs/capability/answer/reports/csi_port_guide.md` |
| Data sources | Neo4j KG and four Qdrant VDB collections |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

### Design lock-in recommendation — BW/SCS
> Extract positions by company on 6G channel bandwidth and subcarrier spacing, assess convergence, and recommend when to commit to an early design while standardization is ongoing. Include the rationale and what has been checked against original material.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_feature_decision_report.py` |
| Guide | `docs/capability/answer/reports/feature_decision_guide.md` |
| Data sources | Neo4j KG and Qdrant VDB (`tdoc_chunks`, `ts_sections`, `cr_chunks`, `tr_sections`) |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

### Design lock-in recommendation — Modulation
> Compare 6G modulation approaches (PS, GS, Hybrid, and NR-baseline). Extract positions by company for each family, analyze convergence and performance claims, and recommend when to commit to a design.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_modulation_decision_report.py` |
| Guide | `docs/capability/answer/reports/modulation_decision_guide.md` |
| Data sources | Neo4j KG and four Qdrant VDB collections |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |

---

## Modem implementation analysis

### Modem block technical analysis
> Analyze standardization activity at a specific RAN1 meeting for each modem chip functional block (RX-A–F and TX-A–C). The workflow retrieves relevant agreements, CRs, and TRs automatically through keyword and semantic matching by block in the KG and VDB. The approved agent checks sources to write technical analysis, CR impacts, TR research implications, and implementation recommendations. It helps PHY block designers see **changes to their block, ongoing studies, and implementation preparations**.

| Item | Value |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_block_report.py` |
| Validator | `scripts/capability/answer/reports/validate_block_report.py` |
| Guide | `docs/capability/answer/reports/block_report_guide.md` |
| Configuration | `ontology/config/block_keyword_mapping.json` |
| Data sources | Neo4j KG (Phases 1–5) and four Qdrant VDB collections (Phases 6–9) |
| Writing mode | Current conversation (`session`) by default, optional CLI delegation, or incomplete data draft with `--no-llm` |
| Validation | L1 data consistency, L2 cross-validation, L3 prose quality, and L4 VDB tag checks. Confirm item counts and status in the actual run |

---

## Data-source mapping

| Report | KG | VDB (tdoc) | VDB (ts) | VDB (cr) | VDB (tr) | Approved agent narrative |
|--------|:--:|:----------:|:--------:|:--------:|:--------:|:---:|
| Technical meeting analysis | ● | | | | | ● |
| Meeting briefing | ● | ● | | ● | | ● |
| Pre-meeting TDoc review | ● | | ● | ● | ● | ● |
| Standardization trend analysis (strategy) | ● | ● | ● | | ● | ● |
| Specification change impact | ● | | ● | ● | ● | ● |
| Implementation direction (CSI Port) | ● | ● | ● | ● | ● | ● |
| Design lock-in (BW/SCS) | ● | ● | ● | ● | ● | ● |
| Design lock-in (Modulation) | ● | ● | ● | ● | ● | ● |
| Modem block technical analysis | ● | ● | ● | ● | ● | ● |

---

A ● in the narrative column marks output that still needs writing. Running a script alone does not complete the narrative.
