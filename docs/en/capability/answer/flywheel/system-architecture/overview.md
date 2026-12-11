# How question answering works and improves

**English** · [한국어](../../../../../capability/answer/flywheel/system-architecture/overview.md)

SPECTRA builds a local knowledge graph (KG) and vector database (VDB) from official materials. It retrieves evidence, an approved agent writes the answer, and checks and independent review verify the result. This guide shows what each component does and where to act on feedback.

To install SPECTRA and ask your first question, read the [getting started guide](../../../../common/process/internal_agent_workflow.md) and [user manual](../../../../common/process/internal_user_manual.md). For the improvement cycle itself, see the [cycle guide](../README.md).

## What each part does in the current release

| Component | Role | Where to read more |
|---|---|---|
| Collection and build | Each PC downloads and parses the selected official materials and builds its own KG and VDB | [Installation guide](../../../../common/process/internal_install_guide.md) |
| Ontology and configuration | Define classes, properties, relationships, the Feature catalog, and retrieval vocabulary | [Ontology guide](../../../../common/process/internal_ontology_guide.md) |
| Retrieval and answering | Scripts collect evidence and identifiers. Approved Claude Code or Codex reads the source text and writes the answer | [Question-answering guide](../../README.md) and [agent connection](../../../../common/process/internal_agent_guide.md) |
| Verification and improvement | Compare retrieval records, citations, and answer hashes. Use independent review feedback to update rules, code, and checks | [Improvement process](../process/flywheel-process.md) |

Embeddings use the local encoder in the [active model profile](../../../../common/process/internal_embedding_guide.md). Use local build and run results to confirm the actual data scope, model, collections, and whether a capability completed. Feature planning and reports use the same foundation. Follow the [guide for extending the examples](../../../../common/process/internal_agent_workflow.md#7-develop-your-own-features-from-the-provided-examples) to add your own analysis or skill.

## Architecture and design record from development

The record below preserves the architecture, measurements, and execution paths at the **end of the first improvement cycle**. References to the current or next cycle inside it are relative to that point in time. For a new installation, use the guides above to check the current workflow, model, and data scope.

<details>
<summary>Cycle 1 architecture, data flow, measurements, and design candidates</summary>

# Autonomous Flywheel — System Architecture Overview

This snapshot describes SPECTRA's answer system and its improvement layers at the close of Cycle 1.

> **See [README.md](../README.md) for later snapshots.** These are Cycle 1 values (v2.0 and v2.1, 10 audit tools, 20 features, and 100 Feature nodes). By Cycle 3, development had reached Ontology v3.0, 12 audit tools, 22 features, and 110 Feature nodes. The layer model still describes the structure. The cumulative baseline in the README is the reference for those measurements.

---

## 1. Architecture layers

```
┌────────────────────────────────────────────────────────────────────────┐
│ Layer 6: External validation (standards engineer spot checks)         │ Cycle ⑧
├────────────────────────────────────────────────────────────────────────┤
│ Layer 5: Audit infrastructure (10 audit tools)                         │ Cycle ⑤, ⑦
├────────────────────────────────────────────────────────────────────────┤
│ Layer 4: Answer system (Claude session)                                │ Cycle ④
│   ├─ system_prompt                                                     │
│   ├─ generate_answer (Phase D pipeline)                                │
│   ├─ retrieve (vocabulary, Feature catalog, cross-WG)                 │
│   └─ catalog_helpers (IE, clause, and capability enumeration)         │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 3: Ontology and knowledge (v2.0 and v2.1)                         │ Cycle ③
│   ├─ tdoc-ontology.ttl (6 new classes)                                 │
│   ├─ tdoc-ontology-shapes.ttl (SHACL)                                   │
│   ├─ feature_catalog.yaml (20 verified features)                       │
│   ├─ domain_synonyms (BASE plus 5 RAN WGs, 216 capability_aliases)      │
│   └─ Q_CONFIG (Q1–Q4 cross-WG seed)                                    │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 2: Knowledge graph and vector store (5 RAN WGs)                  │
│   ├─ Qdrant (48,399 classified chunks)                                 │
│   └─ Neo4j, 5 RAN WGs (51,135 v2 labels and 100 :Feature nodes)         │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 1: Raw data (5 RAN WGs, Phase 0–11)                               │
│   └─ docs/tsg/RAN/formal/RAN1-5/                                        │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Answer system data flow

```
Question (e.g. "Rel-16 eType-II codebook")
  │
  ▼
┌─────────────────────────────────────────────────────────┐
│ generate_answer.build_v3_retrieval_log()                │
│   1. Load the v2 base retrieval log                    │
│   2. search_with_catalog_enum:                          │
│      - IE prefixes (Q_CONFIG.ie_prefixes)               │
│      - section_prefixes (cross-WG, Rule 23)              │
│      - capability_patterns                             │
│   3. infer_chapter_topic (spec_chapter_map)              │
│   4. build_vocab_snapshot:                              │
│      - identify_activated_groups (synonyms)              │
│      - expand_query_with_synonyms                        │
│      - identify_relevant_features (Feature catalog)     │
│      - Disclose vocab_gaps                              │
└─────────────────────────────────────────────────────────┘
  │
  ▼ v3_log + _domain_vocab + matched_features
┌─────────────────────────────────────────────────────────┐
│ system_prompt + v3_log                                  │
│   → Claude session (LLM role)                           │
│   → Markdown answer and audit trail                    │
└─────────────────────────────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────────────────────────────┐
│ Automated audit (audit_answer.py)                       │
│ Self-evaluation (six axes and defect coverage)          │
└─────────────────────────────────────────────────────────┘
  │
  ▼ docs/capability/answer/evaluation/answers/spectra_v{N}_{label}/
External validation (cycle ⑧)
```

---

## 3. How the system layers accumulated

This is the Cycle 1 record of how each observed defect category informed rules, audits, ontology, or other parts of the system.

| Cycle | System layers added | Cumulative effect |
|---|---|---|
| Pre-cycle (v1.0) | Basic answer system (Rules 1–12) | One layer |
| Cycle 1 (Q1–Q3) | v2.0 and v2.1 ontology, SHACL, dictionaries, Feature catalog, Rules 13–24, 10 audit tools | **Six layers added** |
| Cycle 2 (planned for Q4 onward) | The next cycle would decide which layers to add based on new defect types | Additional layers planned |

A repair carries forward when the rule, audit, or ontology change catches the same type of problem in a new answer. The next cycle starts with those changes in place.

---

## 4. What the cycle could do on its own

The Cycle 1 design assigned responsibilities and external dependencies as follows.

| Task | Who or what performs it |
|---|---|
| Generate answers (cycle ④) | **Claude Code session**, without an external LLM API, under AGENTS.md §1.2 |
| Diagnose defects (cycle ②) | The Claude session, following α, β, γ, δ, and ε |
| Fix the system (cycle ③) | The Claude session works on code, data, and ontology |
| Audit answers (cycle ⑤) | Ten automated, rule-based audit tools |
| Check consistency (cycle ⑦) | The automated `audit_docs_consistency.py` check |
| **External review remained separate** | **Standards engineer spot check (cycle ⑧)** to address limitations of the system evaluating itself |

Seven of the eight steps counted in this early snapshot could be performed by the system. Step ⑧ deliberately required external input to check for self-evaluation bias.

---

## 5. Controls for self-evaluation bias

Having Claude answer, evaluate, and revise its own work creates self-evaluation bias. Cycle 1 used these controls.

1. **Keep the self-evaluation label in the audit trail** (Rule 24 in `system_prompt`). `audit_answer.py` checks both the trail and the answer body, which should remain unlabelled.
2. **Apply audit logic outside Claude's judgement**, including rule scans, retrieval cross-checks, and regression checks against baselines.
3. **Cross-check 100% of Feature catalog entries with retrieval** using `validate_feature_catalog.py`. Use the actual Qdrant results to check the catalog curated by Claude.
4. **Use external review at step ⑧**. The early cycle treated the standards engineer's verdict as ground truth.
5. **Treat the six-axis self-score as a diagnostic**. It is not ground truth (development memory key `feedback_accuracy_denominator_inflation`).

---

## 6. Candidates for the next cycle at the time

| Area | Purpose |
|---|---|
| Hybrid BM25 indexing | Combine semantic and keyword retrieval to address defect D6 |
| More detailed aliases from the spec body per RAN WG | Expand F-2.1 beyond the 30 pilot groups |
| Enable the verifier loop | Have the Claude session cross-check the answer without external LLM calls (§1.2). Stage 2 |
| Add use cases from Q5 onward | Identify new categories of defects and add relevant system layers |

The next cycle would decide which candidates to act on at ②, based on standards engineer feedback or internal diagnosis.

</details>
