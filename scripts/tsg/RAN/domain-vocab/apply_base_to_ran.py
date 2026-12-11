#!/usr/bin/env python3
"""
apply_base_to_ran.py — BASE 사전의 핵심 그룹 11개를 RAN1-5 사전에 일괄 적용.

BASE 의 codebook_typeII / codebook_typeI / tci_state / tci_unified /
tci_pdcch_candidate / control_resource_set / bfd_bfr / bfd_bfr_scell /
bfd_bfr_multi_set / ltm / ltm_nrdc 11 group 을 RAN1-5 domain_synonyms.json 에
추가한다 (이미 있는 그룹은 보존).

retrieve.load_domain_synonyms() 가 RAN 별 JSON 만 읽으므로, 시스템이 활용하려면
각 RAN 사전에 등재되어야 한다.

사용:
  python3 scripts/tsg/RAN/domain-vocab/apply_base_to_ran.py --dry-run
  python3 scripts/tsg/RAN/domain-vocab/apply_base_to_ran.py --apply

기본값은 dry-run이고 --dry-run과 --apply는 함께 사용할 수 없다.
대상 WG 파일이 없으면 보고한 뒤 exit 1이다. 다른 WG의 저장은 되돌리지 않는다.
전체 BASE 동기화가 아니라 NEW_GROUPS에 있는 그룹만 추가하며 기존 값은 보존한다.
"""

import argparse
import json
import sys
from pathlib import Path
from copy import deepcopy
from datetime import date

PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from curated_vocabulary import write_json  # noqa: E402

BASE_PATH = PROJECT_ROOT / "ontology/config/domain_synonyms_base.json"

NEW_GROUPS = [
    "codebook_typeII", "codebook_typeI", "tci_state", "tci_unified",
    "tci_pdcch_candidate", "control_resource_set",
    "bfd_bfr", "bfd_bfr_scell", "bfd_bfr_multi_set",
    "ltm", "ltm_nrdc",
]


def apply_to_ran(ran: int, dry_run: bool) -> dict:
    base = json.loads(BASE_PATH.read_text())
    new_groups_data = {g: base["synonyms"][g] for g in NEW_GROUPS if g in base["synonyms"]}

    ran_path = axis.tree_path("ontology_config", wg=f"RAN{ran}") / "domain_synonyms.json"
    if not ran_path.exists():
        return {"ran": ran, "status": f"file not found: {ran_path}"}

    d = json.loads(ran_path.read_text())
    synonyms = d.setdefault("synonyms", {})

    added = []
    existing = []
    for g, data in new_groups_data.items():
        if g in synonyms:
            existing.append(g)
        else:
            synonyms[g] = deepcopy(data)
            added.append(g)

    # 추가할 그룹이 없는 --apply 재실행도 반환값의 version 을 읽으므로 분기 밖에서 잡는다.
    meta = d.setdefault("metadata", {})
    if not dry_run and added:
        # Metadata version bump
        old_ver = meta.get("version", "2.0.0")
        # Bump minor (2.0.0 → 2.1.0)
        try:
            major, minor, patch = old_ver.split(".")
            new_ver = f"{major}.{int(minor)+1}.0"
        except ValueError:
            new_ver = "2.1.0"
        meta["version"] = new_ver
        today = date.today().isoformat()
        meta["updated"] = today
        log = meta.setdefault("enhancement_log", [])
        log.append({
            "version": new_ver,
            "date": today,
            "what": f"BASE critical group {len(added)}건 추가 (apply_base_to_ran.py)",
            "added_groups": added,
        })
        write_json(ran_path, d)

    return {
        "ran": ran,
        "added": added,
        "existing": existing,
        "total_groups_after": len(synonyms),
        "version": meta.get("version") if not dry_run else "(dry-run)",
    }


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    print("=" * 78)
    print("BASE 핵심 그룹 11개 → RAN1-5 일괄 적용")
    print("=" * 78)

    results = []
    for ran in [1, 2, 3, 4, 5]:
        r = apply_to_ran(ran, dry_run=not args.apply)
        results.append(r)
        if "status" in r:
            print(f"\n[RAN{ran}] {r['status']}")
            continue
        added_str = ", ".join(r["added"]) if r["added"] else "(no new groups)"
        existing_str = ", ".join(r["existing"]) if r["existing"] else "(none)"
        print(f"\n[RAN{ran}]")
        print(f"  Added groups ({len(r['added'])}): {added_str}")
        print(f"  Already existing ({len(r['existing'])}): {existing_str}")
        print(f"  Total groups after: {r['total_groups_after']}")
        print(f"  Version: {r['version']}")

    if not args.apply:
        print("\n[DRY RUN] --apply 미사용. 실제 저장 안 함.")

    sys.exit(1 if any("status" in r for r in results) else 0)


if __name__ == "__main__":
    main()
