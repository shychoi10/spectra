#!/usr/bin/env python3
"""
Ontology Verification Script for SPECTRA project.

This script performs comprehensive validation of the TDoc ontology:
1. Syntax validation (TTL parsing, element counts)
2. Version synchronization (TTL vs documentation)
3. Structural integrity (inverse properties, domain/range)
4. Documentation consistency (specs vs TTL)

Usage:
    python validate_ontology.py                    # Run all checks
    python validate_ontology.py --check syntax     # Run specific check
    python validate_ontology.py --verbose          # Detailed output
    python validate_ontology.py --json             # JSON output
"""
import argparse
import json
import io
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

# Setup paths
_script_dir = Path(__file__).resolve().parent
_checkers_dir = _script_dir / 'checkers'
# scripts/common/validation/ontology_verification -> project_root (4 levels up)
project_root = _script_dir.parent.parent.parent.parent

sys.path.insert(0, str(project_root / "scripts" / "common"))
from common.atomic_io import write_text_atomic

if __package__:
    from .checkers import check_syntax, check_version_sync, check_structure, check_doc_consistency, check_instances
else:
    from checkers import check_syntax, check_version_sync, check_structure, check_doc_consistency, check_instances


def run_all_checks(ttl_path: Path, proj_root: Path, verbose: bool = False,
                   *, data_path: Path | None = None, shapes_path: Path | None = None,
                   required_classes: tuple[str, ...] = ()) -> Dict[str, Any]:
    """Run all ontology verification checks."""
    results = {
        'timestamp': datetime.now().isoformat(),
        'ttl_path': str(ttl_path),
        'project_root': str(proj_root),
        'checks': {},
        'summary': {
            'total': 0,
            'passed': 0,
            'failed': 0,
            'warnings': 0
        }
    }

    checks = [
        ('syntax', lambda: check_syntax(ttl_path)),
        ('version_sync', lambda: check_version_sync(ttl_path, proj_root)),
        ('structure', lambda: check_structure(ttl_path)),
        ('doc_consistency', lambda: check_doc_consistency(ttl_path, proj_root)),
    ]
    if data_path is not None:
        checks.append(('shacl', lambda: check_instances(
            data_path, ttl_path, shapes_path or _default_shapes(ttl_path),
            required_classes=required_classes)))

    for check_name, check_fn in checks:
        if verbose:
            print(f"\n{'='*60}")
            print(f"Running: {check_name}")
            print('='*60)

        result = check_fn()
        results['checks'][check_name] = _result_to_dict(result)
        results['summary']['total'] += 1

        if result.passed:
            results['summary']['passed'] += 1
            status = '✅ PASS'
        else:
            results['summary']['failed'] += 1
            status = '❌ FAIL'

        # Count warnings if available
        if hasattr(result, 'warnings') and result.warnings:
            results['summary']['warnings'] += len(result.warnings)

        if verbose:
            print(f"Status: {status}")
            print(f"Message: {result.message}")

            if hasattr(result, 'issues') and result.issues:
                print("\nIssues:")
                for issue in result.issues:
                    print(f"  ❌ {issue}")

            if hasattr(result, 'warnings') and result.warnings:
                print("\nWarnings:")
                for warning in result.warnings:
                    print(f"  ⚠️ {warning}")

            if hasattr(result, 'mismatches') and result.mismatches:
                print("\nMismatches:")
                for mismatch in result.mismatches:
                    print(f"  📌 {mismatch}")

    return results


def _default_shapes(ttl_path: Path) -> Path:
    return ttl_path.with_name(f"{ttl_path.stem}-shapes.ttl")


def run_single_check(check_name: str, ttl_path: Path, proj_root: Path,
                     *, data_path: Path | None = None, shapes_path: Path | None = None,
                     required_classes: tuple[str, ...] = ()) -> Dict[str, Any]:
    """Run a single verification check."""
    check_map = {
        'syntax': lambda: check_syntax(ttl_path),
        'version_sync': lambda: check_version_sync(ttl_path, proj_root),
        'structure': lambda: check_structure(ttl_path),
        'doc_consistency': lambda: check_doc_consistency(ttl_path, proj_root),
        'shacl': lambda: check_instances(
            data_path, ttl_path, shapes_path or _default_shapes(ttl_path),
            required_classes=required_classes),
    }

    if check_name not in check_map:
        print(f"Unknown check: {check_name}")
        print(f"Available checks: {', '.join(check_map.keys())}")
        sys.exit(1)

    result = check_map[check_name]()
    return {
        'check': check_name,
        'ttl_path': str(ttl_path),
        'result': _result_to_dict(result)
    }


def _result_to_dict(result) -> Dict[str, Any]:
    """Convert a result dataclass to a dictionary."""
    d = {}
    for key, value in vars(result).items():
        if isinstance(value, set):
            d[key] = sorted(list(value))
        elif isinstance(value, Path):
            d[key] = str(value)
        else:
            d[key] = value
    return d


def print_summary(results: Dict[str, Any]):
    """Print a formatted summary of results."""
    print("\n" + "="*60)
    print("ONTOLOGY VERIFICATION SUMMARY")
    print("="*60)

    summary = results['summary']
    print(f"\nTimestamp: {results['timestamp']}")
    print(f"TTL File: {results['ttl_path']}")
    print("\nResults:")
    print(f"  Total Checks: {summary['total']}")
    print(f"  ✅ Passed: {summary['passed']}")
    print(f"  ❌ Failed: {summary['failed']}")
    print(f"  ⚠️  Warnings: {summary['warnings']}")

    print("\nCheck Details:")
    for check_name, check_result in results['checks'].items():
        status = '✅' if check_result['passed'] else '❌'
        print(f"  {status} {check_name}: {check_result['message']}")

    # Overall status
    print("\n" + "-"*60)
    if summary['failed'] == 0:
        print("🎉 OVERALL: ALL CHECKS PASSED")
        if summary['warnings'] > 0:
            print(f"   (with {summary['warnings']} warning(s) - review recommended)")
    else:
        print(f"⚠️  OVERALL: {summary['failed']} CHECK(S) FAILED")

    print("="*60)


def generate_report(results: Dict[str, Any], output_path: Path):
    """Generate a markdown report."""
    if 'summary' not in results:
        check = results['result']
        results = {
            'timestamp': datetime.now().isoformat(),
            'ttl_path': results['ttl_path'],
            'checks': {results['check']: check},
            'summary': {'total': 1, 'passed': int(check['passed']),
                        'failed': int(not check['passed']),
                        'warnings': len(check.get('warnings', []))},
        }
    with io.StringIO() as f:
        f.write("# Ontology Verification Report\n\n")
        f.write(f"Generated: {results['timestamp']}\n\n")
        f.write(f"TTL File: `{results['ttl_path']}`\n\n")

        f.write("---\n\n")
        f.write("## Summary\n\n")

        summary = results['summary']
        f.write("| Metric | Count |\n")
        f.write("|:-------|:------|\n")
        f.write(f"| Total Checks | {summary['total']} |\n")
        f.write(f"| ✅ Passed | {summary['passed']} |\n")
        f.write(f"| ❌ Failed | {summary['failed']} |\n")
        f.write(f"| ⚠️ Warnings | {summary['warnings']} |\n")

        f.write("\n---\n\n")
        f.write("## Check Results\n\n")

        for check_name, check_result in results['checks'].items():
            status = '✅ PASS' if check_result['passed'] else '❌ FAIL'
            f.write(f"### {check_name.replace('_', ' ').title()}\n\n")
            f.write(f"**Status**: {status}\n\n")
            f.write(f"**Message**: {check_result['message']}\n\n")

            if 'issues' in check_result and check_result['issues']:
                f.write("**Issues**:\n")
                for issue in check_result['issues']:
                    f.write(f"- ❌ {issue}\n")
                f.write("\n")

            if 'warnings' in check_result and check_result['warnings']:
                f.write("**Warnings**:\n")
                for warning in check_result['warnings']:
                    f.write(f"- ⚠️ {warning}\n")
                f.write("\n")

            if 'mismatches' in check_result and check_result['mismatches']:
                f.write("**Mismatches**:\n")
                for mismatch in check_result['mismatches']:
                    f.write(f"- 📌 {mismatch}\n")
                f.write("\n")

        # Detailed stats for structure check
        if 'structure' in results['checks']:
            struct = results['checks']['structure']
            if 'classes' in struct:
                f.write("---\n\n")
                f.write("## Ontology Statistics\n\n")
                f.write(f"- **Classes**: {len(struct.get('classes', []))}\n")
                f.write(f"- **Object Properties**: {len(struct.get('object_properties', []))}\n")
                f.write(f"- **Data Properties**: {len(struct.get('data_properties', []))}\n")

        report = f.getvalue()
    write_text_atomic(output_path, report)
    print(f"\n보고서 저장: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description='Ontology Verification for SPECTRA project',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python validate_ontology.py                    # Run all checks
  python validate_ontology.py --check syntax     # Run syntax check only
  python validate_ontology.py --verbose          # Detailed output
  python validate_ontology.py --json             # JSON output
  python validate_ontology.py --report           # Generate markdown report

Available checks:
  syntax          - TTL syntax validation and element counting
  version_sync    - Version consistency between TTL and docs
  structure       - Structural integrity (inverse props, domain/range)
  doc_consistency - Documentation vs TTL consistency
        """
    )

    parser.add_argument(
        '--ttl',
        type=Path,
        default=project_root / 'ontology' / 'schema' / 'tdoc-ontology.ttl',
        help='Path to TTL file (default: ontology/schema/tdoc-ontology.ttl)'
    )
    parser.add_argument(
        '--check',
        type=str,
        choices=['syntax', 'version_sync', 'structure', 'doc_consistency', 'shacl'],
        help='Run specific check only'
    )
    parser.add_argument('--data', type=Path,
                        help='RDF instance file to validate with local SHACL and RDFS inference')
    parser.add_argument('--shapes', type=Path,
                        help='SHACL file (default: the selected ontology\'s sibling *-shapes.ttl)')
    parser.add_argument('--required-class', action='append', default=[], metavar='IRI',
                        help='Require a typed input instance and targetClass shape for this IRI; repeatable')
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Verbose output'
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='Output as JSON'
    )
    parser.add_argument(
        '--report',
        action='store_true',
        help='Generate markdown report'
    )
    parser.add_argument(
        '--output', '-o',
        type=Path,
        help='Output file for report/JSON'
    )

    args = parser.parse_args()
    if args.check == 'shacl' and args.data is None:
        parser.error('--check shacl requires --data')
    if (args.shapes or args.required_class) and args.data is None:
        parser.error('--shapes and --required-class require --data')
    if args.data is not None and args.check not in (None, 'shacl'):
        parser.error('--data runs SHACL; combine it with --check shacl or the full check suite')

    # Validate TTL path
    if not args.ttl.exists():
        print(f"Error: TTL file not found: {args.ttl}")
        sys.exit(1)

    # Run checks
    if args.check:
        results = run_single_check(args.check, args.ttl, project_root,
                                   data_path=args.data, shapes_path=args.shapes,
                                   required_classes=tuple(args.required_class))
    else:
        results = run_all_checks(args.ttl, project_root, verbose=args.verbose and not (args.json or args.report),
                                data_path=args.data, shapes_path=args.shapes,
                                required_classes=tuple(args.required_class))

    # Output
    if args.json:
        output = json.dumps(results, indent=2, ensure_ascii=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(args.output, output)
            print(f"JSON output written to: {args.output}")
        else:
            print(output)
    elif args.report:
        output_path = args.output or (project_root / 'logs' / 'common' / 'validation' / 'ontology_verification_report.md')
        output_path.parent.mkdir(parents=True, exist_ok=True)
        generate_report(results, output_path)
    else:
        if 'summary' not in results:
            result = results['result']
            print(f"{results['check']}: {'PASS' if result['passed'] else 'FAIL'} — {result['message']}")
        elif not args.verbose:
            print_summary(results)

    # Exit code
    if 'summary' in results:
        sys.exit(0 if results['summary']['failed'] == 0 else 1)
    else:
        sys.exit(0 if results['result']['passed'] else 1)


if __name__ == '__main__':
    main()
