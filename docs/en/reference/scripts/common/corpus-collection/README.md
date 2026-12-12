# 3GPP NR collection project

**English** · [한국어](../../../../../../scripts/common/corpus-collection/README.md)

This standalone project collects and manages records of 3GPP NR (5G) standardization from Rel-15 onward, organized by WG. It lives inside SPECTRA and has its own directory structure and [collection rules](COLLECTION_RULES.md). The repository root rules govern in case of a conflict.

## Getting started

From the SPECTRA repository root, activate a Python 3.10 or later virtual environment before running the commands. The separate [Phase 0 guide](../../../../tsg/build/phase-0/step_1_meetings.md) covers the SPECTRA build's meeting downloads.

```bash
cd scripts/common/corpus-collection

# Prepare the environment
python -m pip install -e .  # or uv sync

# Project structure and management rules
cat docs/directory-structure.md

# How to verify a collection
cat docs/cleanup-guide.md
```

## Data

Each collection PC creates its own `data/` and `logs/`. To check local collection status, run the validators for the selected WGs and document types.

The project collects four kinds of material by WG: emails, meetings, change requests, and specifications. Keep counts and validation results on the PC alongside their WG, document scope, and execution time.

## Working groups

- **TSG RAN**: RAN1, RAN2, RAN3, RAN4, RAN5
- **Plenary**: TSG_RAN

## Directory structure

```
data/data_raw/{cat}/{tsg_group}/{WG}/...   # Original files
data/data_processed/{same structure}/... # Pipeline outputs. Keep these files.
logs/{cat}/{tsg_group}/{WG}/...
src/scripts/{cat}/...                     # emails/meetings/change-requests/specs/audit/survey/extract/cron
docs/{tsg_ran,plenary}/...                 # TSG-specific collection guides
docs/specs/...                             # Specification collection guide
```

The collection PC creates `data/` and `logs/` under this project. The SPECTRA repository carries the code and guides. See [Directory structure](docs/directory-structure.md) for the layout and management rules.

## Collection rules

1. **Start at NR Rel-15.** The project collects from Rel-15 onward.
2. **Verify a complete selected scope.** Before recording the scope as complete, compare the entire scoped inventory with the FTP and Portal originals. Small functional checks report their actual input scope separately.
3. **Keep the final specification version per release.** Keep one final version per specification per release, starting at Rel-15.
4. **Keep Docs/ and the final Report/ for meetings.** Retain the TDocs and final meeting report from each meeting.

See [COLLECTION_RULES.md](COLLECTION_RULES.md) for the full rules.

## Documentation

- [Documentation index](docs/README.md)
- [Project structure and management rules](docs/directory-structure.md)
- [Operations guide](docs/cleanup-guide.md), including rules, validation, cron, and extraction
- [Email collection guide](docs/emails.md)

## License

This is an internal project. 3GPP material is subject to 3GPP and ETSI policies.
