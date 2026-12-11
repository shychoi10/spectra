#!/usr/bin/env python3
"""
범주별 파일 형식·크기와 목록 정합성을 검사한다.

각 범주의 파일을 순회하며 아래 항목을 검사한다. ZIP 내용의 CRC 검사는 별도로 수행한다.
검사 항목:
  1. CR ZIPs: magic byte(PK), zero-byte, error-page, portal_data 정합
  2. Meeting ZIPs: magic byte, zero-byte
  3. Spec ZIPs: magic byte, zero-byte, master_list 정합
  4. Email messages: JSON 파싱 가능, msg_id 매칭
  5. Email attachments: zero-byte, error-signature
  6. Index 파일 정합성

Output: logs/audit/audit_full_{timestamp}.json
"""
import json, csv, re, sys
from pathlib import Path
from datetime import datetime
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / 'scripts/common/common'))
from atomic_io import write_json_atomic  # noqa: E402

BASE = Path(__file__).resolve().parents[3]

_REL_RE = re.compile(r'^Rel-(\d+)$')

def is_nr_release(rel):
    """Rel-15 이후 전부 NR 대상 (절대 규칙 1). 상한 하드코딩 금지 — Rel-21+ 자동 포함."""
    m = _REL_RE.match(rel or '')
    return bool(m) and int(m.group(1)) >= 15
TSG_OF = {
    "RAN1":"tsg_ran","RAN2":"tsg_ran","RAN3":"tsg_ran","RAN4":"tsg_ran","RAN5":"tsg_ran",
    "CT1":"tsg_ct","CT3":"tsg_ct","CT4":"tsg_ct","CT6":"tsg_ct",
    "TSG_RAN":"plenary","TSG_CT":"plenary",
}
ALL_WGS = list(TSG_OF.keys())

ERROR_SIGNATURES = [
    b'<html', b'<HTML', b'<!DOCTYPE', b'<?xml', b'404 Not Found', b'403 Forbidden',
]

# 이메일 part 정상 패턴 — HTML/XML 시그너처지만 에러가 아닌 정상 메일 본문 part
# (text_calendar=iCalendar, multipart_*=multipart 메일 part, ATT*.htm=Outlook 첨부, sharing_metadata.xml=Outlook share 메타)
EMAIL_META_FILENAMES = {
    'text_calendar', 'text_enriched', 'text_html', 'text_plain',
    'multipart_mixed', 'multipart_alternative', 'multipart_related',
    'multipart_signed', 'multipart_report', 'multipart_appledouble',
    'plchdr.htm', 'sharing_metadata.xml', 'winmail.dat',
}
EMAIL_META_NAME_PREFIXES = ('ATT', 'Mime', 'smime.', 'message_rfc822')
EMAIL_META_EXTS = {'.htm', '.html', '.xml', '.p7s', '.p7m', '.eml'}


def is_email_meta_part(path: Path) -> bool:
    name = path.name
    if name in EMAIL_META_FILENAMES:
        return True
    if any(name.startswith(p) for p in EMAIL_META_NAME_PREFIXES):
        return True
    if path.suffix.lower() in EMAIL_META_EXTS:
        return True
    return False


def classify_zip(path: Path):
    """ZIP 파일 분류: ok | zero | error_page | bad_magic_variant | bad_magic

    처음 16바이트와 파일 크기로 ZIP·오류 페이지·기타 파일 형식을 구분한다.
    PK 접두사는 'ok', 7z/RAR/OLE 서명은 'bad_magic_variant'로 반환한다.
    ZIP 내부 항목이나 CRC는 검사하지 않는다.
    """
    try:
        sz = path.stat().st_size
    except OSError:
        return ('missing', 0)
    if sz == 0:
        return ('zero', 0)
    try:
        with open(path, 'rb') as f:
            head = f.read(16)
    except OSError:
        return ('unreadable', sz)
    if head[:2] == b'PK':
        return ('ok', sz)
    # 작은 HTML/에러 페이지 검출 (16 bytes 확장 → '<!DOCTYPE' 9 bytes도 매칭)
    if sz < 16384 and any(sig in head for sig in ERROR_SIGNATURES):
        return ('error_page', sz)
    # 정상 변종 (7z/RAR/OLE Compound) 분리
    if head[:6] == b'7z\xbc\xaf\x27\x1c':  # 7z
        return ('bad_magic_variant', sz)
    if head[:4] == b'Rar!':  # RAR
        return ('bad_magic_variant', sz)
    if head[:4] == b'\xd0\xcf\x11\xe0':  # OLE Compound (docx/xls 직접)
        return ('bad_magic_variant', sz)
    return ('bad_magic', sz)


def classify_attachment(path: Path):
    try:
        sz = path.stat().st_size
    except OSError:
        return ('missing', 0)
    if sz == 0:
        return ('zero', 0)
    if sz < 4096:
        try:
            with open(path, 'rb') as f:
                head = f.read(512)
        except OSError:
            return ('unreadable', sz)
        for sig in ERROR_SIGNATURES:
            if sig in head:
                # 이메일 part 정상 패턴이면 false positive로 처리
                if is_email_meta_part(path):
                    return ('email_meta', sz)
                return ('error_page', sz)
    return ('ok', sz)


def audit_cr(wg):
    """CR ZIP 무결성 + portal_data 정합"""
    d = BASE / f'data/data_raw/change-requests/{TSG_OF[wg]}/{wg}'
    if not d.exists():
        return {'wg': wg, 'status': 'no_disk'}
    cnt = Counter()
    sz_sum = 0
    nr_in_path_zip_set = set()  # (release, kind, tdoc)
    legacy_flat_count = 0
    for z in d.rglob('*.zip'):
        cat, sz = classify_zip(z)
        cnt[cat] += 1
        sz_sum += sz
        parts = z.relative_to(d).parts
        if '_legacy_flat' in parts:
            legacy_flat_count += 1
            continue
        if len(parts) >= 3 and is_nr_release(parts[0]):
            kind = 'wg' if parts[1] == 'wg_docs' else ('tsg' if parts[1] == 'TSG' else None)
            if kind:
                nr_in_path_zip_set.add((parts[0], kind, z.stem))

    # truth set (portal_data 직접 — cr_list 등 파생물 truth 금지, 검증 패턴 20)
    truth = set()
    if wg.startswith('RAN'):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'classify02', BASE / 'src/scripts/change-requests/02_classify_and_distribute_ran.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with open(BASE / 'data/data_raw/change-requests/portal_data_all_ran.json') as f:
            ran_data = json.load(f)
        for rel, items in ran_data.items():
            if not is_nr_release(rel): continue
            for it in items:
                if mod.resolve_ran(it) != wg: continue
                wt, tt = (it.get('wg_tdoc') or '').strip(), (it.get('tsg_tdoc') or '').strip()
                if wt and wt != '-': truth.add((rel,'wg',wt))
                if tt and tt != '-': truth.add((rel,'tsg',tt))
    else:
        tag = 'ct' if wg.startswith('CT') else None
        if tag:
            with open(BASE/f'data/data_raw/change-requests/portal_data_all_{tag}.json') as f:
                data = json.load(f)
            for it in data.get(wg, []):
                rel = it.get('target_release')
                if not is_nr_release(rel): continue
                wt, tt = it.get('wg_tdoc','').strip(), it.get('tsg_tdoc','').strip()
                if wt and wt != '-': truth.add((rel,'wg',wt))
                if tt and tt != '-': truth.add((rel,'tsg',tt))

    missing = truth - nr_in_path_zip_set
    extra = nr_in_path_zip_set - truth

    return {
        'wg': wg,
        'zip_total': sum(cnt.values()),
        'zip_ok': cnt['ok'],
        'zip_zero': cnt['zero'],
        'zip_error_page': cnt['error_page'],
        'zip_bad_magic': cnt['bad_magic'],
        'zip_bad_magic_variant': cnt['bad_magic_variant'],
        'zip_missing': cnt['missing'],
        'zip_unreadable': cnt['unreadable'],
        'size_mb': round(sz_sum/1e6, 1),
        'legacy_flat': legacy_flat_count,
        'truth_count': len(truth),
        'disk_in_nr_paths': len(nr_in_path_zip_set),
        'missing_release_kind_tdoc': len(missing),
        'extra_release_kind_tdoc': len(extra),
    }


def audit_meeting(wg):
    d = BASE / f'data/data_raw/meetings/{TSG_OF[wg]}/{wg}'
    if not d.exists():
        return {'wg': wg, 'status': 'no_disk'}
    meetings = [p for p in d.iterdir() if p.is_dir()]
    cnt = Counter()
    sz_sum = 0
    for z in d.rglob('*.zip'):
        cat, sz = classify_zip(z)
        cnt[cat] += 1
        sz_sum += sz
    return {
        'wg': wg,
        'meeting_dirs': len(meetings),
        'zip_total': sum(cnt.values()),
        'zip_ok': cnt['ok'],
        'zip_zero': cnt['zero'],
        'zip_error_page': cnt['error_page'],
        'zip_bad_magic': cnt['bad_magic'],
        'zip_bad_magic_variant': cnt['bad_magic_variant'],
        'zip_missing': cnt['missing'],
        'zip_unreadable': cnt['unreadable'],
        'size_mb': round(sz_sum/1e6, 1),
    }


def audit_spec(wg):
    d = BASE / f'data/data_raw/specs/{TSG_OF[wg]}/{wg}'
    if not d.exists():
        return {'wg': wg, 'status': 'no_disk'}
    cnt = Counter()
    sz_sum = 0
    disk_specs = set()
    for z in d.rglob('*.zip'):
        cat, sz = classify_zip(z)
        cnt[cat] += 1
        sz_sum += sz
        # path: <wg>/<spec_number>/<file>
        parts = z.relative_to(d).parts
        if len(parts) >= 2:
            disk_specs.add(parts[0])

    # master_list NR active for this wg
    master_nr = set()
    with open(BASE/'data'/'data_raw'/'specs'/'spec_master_list.csv') as f:
        for row in csv.DictReader(f):
            if row['responsible_wg'].strip() == wg and row['nr_active'].strip() == 'Yes':
                master_nr.add(row['spec_number'].strip())
    miss = master_nr - disk_specs
    extra = disk_specs - master_nr

    return {
        'wg': wg,
        'zip_total': sum(cnt.values()),
        'zip_ok': cnt['ok'],
        'zip_zero': cnt['zero'],
        'zip_error_page': cnt['error_page'],
        'zip_bad_magic': cnt['bad_magic'],
        'zip_bad_magic_variant': cnt['bad_magic_variant'],
        'zip_missing': cnt['missing'],
        'zip_unreadable': cnt['unreadable'],
        'size_mb': round(sz_sum/1e6, 1),
        'master_nr_specs': len(master_nr),
        'disk_spec_dirs': len(disk_specs),
        'missing_specs': sorted(miss)[:20],
        'extra_specs_count': len(extra),
    }


def audit_email(wg):
    d = BASE / f'data/data_raw/emails/{TSG_OF[wg]}/{wg}'
    if not d.exists():
        return {'wg': wg, 'status': 'no_disk'}

    # archives.jsonl
    n_arch = 0
    if (d/'archives.jsonl').exists():
        with (d/'archives.jsonl').open(encoding='utf-8') as stream:
            n_arch = sum(1 for _ in stream)

    # message_index.jsonl
    mi = d/'message_index.jsonl'
    idx_ids = []
    idx_lines = 0
    idx_invalid = 0
    if mi.exists():
        with mi.open(encoding='utf-8') as f:
            for line in f:
                idx_lines += 1
                try:
                    r = json.loads(line)
                    identity = r.get('msg_id') if isinstance(r, dict) else None
                    if not isinstance(identity, str) or not identity.strip():
                        raise ValueError('message index requires a nonempty string msg_id')
                    idx_ids.append(identity)
                except (ValueError, TypeError):
                    idx_invalid += 1

    # message files
    msgs = d/'messages'
    file_ids = set()
    msg_total = 0
    msg_invalid = 0
    msg_zero = 0
    if msgs.exists():
        for p in msgs.rglob('*.json'):
            msg_total += 1
            try:
                sz = p.stat().st_size
            except OSError:
                msg_invalid += 1; continue
            if sz == 0:
                msg_zero += 1; continue
            file_ids.add(p.stem)
            # JSON 유효성: 파일 전체를 파싱한다. 앞 두 바이트만 보면 중간에 잘린 파일도
            # '{' 로 시작하므로 유효로 세어진다(03 은 indent=2 로 써서 모든 파일이 '{\n' 으로 시작한다).
            try:
                with open(p, encoding='utf-8') as f:
                    record = json.load(f)
                if not isinstance(record, dict) or str(record.get('msg_id', '')) != p.stem:
                    msg_invalid += 1
            except (OSError, ValueError, TypeError):
                msg_invalid += 1

    idx_unique = set(idx_ids)
    missing_files = idx_unique - file_ids
    extra_files = file_ids - idx_unique

    # attachments
    att = d/'attachments'
    att_total = 0
    att_zero = 0
    att_err = 0
    att_email_meta = 0
    att_unreadable = 0
    att_missing = 0
    att_size_sum = 0
    if att.exists():
        for p in att.rglob('*'):
            if not p.is_file(): continue
            cat, sz = classify_attachment(p)
            att_total += 1
            att_size_sum += sz
            if cat == 'zero': att_zero += 1
            elif cat == 'error_page': att_err += 1
            elif cat == 'email_meta': att_email_meta += 1
            elif cat == 'unreadable': att_unreadable += 1
            elif cat == 'missing': att_missing += 1

    return {
        'wg': wg,
        'archives_lines': n_arch,
        'msg_index_lines': len(idx_ids),
        'msg_index_physical_lines': idx_lines,
        'msg_index_invalid': idx_invalid,
        'msg_index_unique': len(idx_unique),
        'msg_index_dups': len(idx_ids) - len(idx_unique),
        'msg_files': msg_total,
        'msg_files_invalid': msg_invalid,
        'msg_files_zero': msg_zero,
        'missing_msg_files': len(missing_files),
        'extra_msg_files': len(extra_files),
        'att_total': att_total,
        'att_zero': att_zero,
        'att_error_page': att_err,
        'att_email_meta': att_email_meta,
        'att_unreadable': att_unreadable,
        'att_missing': att_missing,
        'att_size_mb': round(att_size_sum/1e6, 1),
    }


def run_audit_parallel(fn, wgs, workers=4):
    results = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn, wg): wg for wg in wgs}
        for f in as_completed(futs):
            wg = futs[f]
            try:
                r = f.result()
            except Exception as e:
                r = {'wg': wg, 'error': str(e)}
            mark = "✗" if 'error' in r else "✓"
            print(f"  {mark} {wg}: {fn.__name__} {'error' if 'error' in r else 'done'}")
            results.append(r)
    return sorted(results, key=lambda r: ALL_WGS.index(r['wg']) if r.get('wg') in ALL_WGS else 99)


def main():
    print(f"{'='*80}\nFULL AUDIT START at {datetime.now()}\n{'='*80}")

    out = {'started_at': datetime.now().isoformat()}

    # CR — 11 WG 중 plenary 2개는 CR 없음
    cr_wgs = [w for w in ALL_WGS if not w.startswith('TSG_')]
    print(f"\n[1/4] CR audit ({len(cr_wgs)} WGs)...")
    out['cr'] = run_audit_parallel(audit_cr, cr_wgs, workers=4)

    print("\n[2/4] Meeting audit (11 WGs)...")
    out['meeting'] = run_audit_parallel(audit_meeting, ALL_WGS, workers=4)

    print("\n[3/4] Spec audit (11 WGs)...")
    out['spec'] = run_audit_parallel(audit_spec, ALL_WGS, workers=4)

    print("\n[4/4] Email audit (11 WGs)...")
    out['email'] = run_audit_parallel(audit_email, ALL_WGS, workers=4)

    out['finished_at'] = datetime.now().isoformat()
    log_dir = BASE/'logs/audit'
    log_dir.mkdir(parents=True, exist_ok=True)
    out_path = log_dir / f'audit_full_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    write_json_atomic(out_path, out)
    print(f"\n✓ Saved: {out_path}")
    # 감사 함수 자체가 예외로 끝난 WG 가 있으면 보고서는 남기되 종료 코드로 알린다.
    errors = [(cat, r.get('wg')) for cat in ('cr', 'meeting', 'spec', 'email')
              for r in out[cat] if 'error' in r]
    if errors:
        print(f"✗ 감사 오류 {len(errors)}건: {errors}")
    print(f"DONE at {datetime.now()}")
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
