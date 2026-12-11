#!/usr/bin/env python3
"""test_web_intake.py — 웹 근거 수납과 study 근거의 해석 경계를 확인한다.

Spec: docs/capability/feature-planning/steps/step_4_study_and_web.md 입력·산출물.
Ontology: corpus와 외부 웹 근거를 구분하는 출처 경계.
Cycle: 승인 에이전트의 직접 회수 주체 보존과 기존 수납 검증 회귀.
배경: Codex가 회수한 근거를 Claude로 바꾸어 기록하지 않도록 한다.
사용: python3 -B -m unittest discover -s scripts/capability/feature-planning -p test_web_intake.py
LLM 호출: 0건. 합성 문자열만 사용한다.
네트워크·DB·실제 케이스·파일 쓰기를 사용하지 않는다.
모듈 import 동안만 합성 자격증명을 제공하고 기존 환경은 즉시 복구한다.

## Changelog
- 1.0.1: 두 승인 에이전트의 실제 회수 주체 보존과 수납 경계 7개 회귀 시험.
  import 시 합성 자격증명을 한정하고 기존 환경을 복구한다.
- 1.1.0: WG별 시계열 비교와 TS 후보 회수·내용 대조 구분을 검사한다.
"""
__version__ = "1.1.0"

import copy
import contextlib
import io
import hashlib
import json
import os
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch

# planning_common의 import 시 자격증명 확인에만 합성 환경을 제공한다.
with patch.dict(os.environ, {"NEO4J_USER": "synthetic-web-intake",
                             "NEO4J_PASSWORD": "synthetic-web-intake-only"}):
    from study_web import (_element, _payload_index, _stems, agreement_crosscheck, emit_gaps, intake_web, main, related_axes,
                           study_to_wi, sweep_study, term_selection)


class WebIntakeTests(unittest.TestCase):
    def setUp(self):
        self.gaps = [{"gap_id": "example.background", "axis_id": "example",
                      "condition": "②", "status": "open"}]
        self.record = {
            "gap": "Synthetic background gap",
            "url": "https://example.org/synthetic-source",
            "verbatim": "Synthetic source evidence for the intake boundary.",
            "retrieved_by": "codex-direct",
            "condition": "②",
            "gap_id": "example.background",
            "axis_id": "example",
        }

    def test_actual_retriever_is_preserved_for_both_agents(self):
        for agent in ("claude-direct", "codex-direct"):
            with self.subTest(agent=agent):
                record = {**self.record, "retrieved_by": agent}
                before = copy.deepcopy(record)
                accepted, rejected = intake_web([record], self.gaps)
                self.assertEqual(rejected, [])
                self.assertEqual(accepted, [record])
                self.assertEqual(record, before)

    def test_unknown_or_missing_retriever_is_rejected(self):
        for agent in ("", "web_search", "automatic-llm", "other-direct"):
            with self.subTest(agent=agent):
                accepted, rejected = intake_web(
                    [{**self.record, "retrieved_by": agent}], self.gaps)
                self.assertEqual(accepted, [])
                self.assertTrue(any("retrieved_by" in e for e in rejected[0]["errors"]))

    def test_required_evidence_fields_remain_required(self):
        for field in ("gap", "url", "verbatim"):
            with self.subTest(field=field):
                accepted, rejected = intake_web([{**self.record, field: ""}], self.gaps)
                self.assertEqual(accepted, [])
                self.assertEqual(len(rejected), 1)

    def test_condition_must_still_identify_permitted_gap_kind(self):
        accepted, rejected = intake_web([{**self.record, "condition": "③"}], self.gaps)
        self.assertEqual(accepted, [])
        self.assertTrue(any("condition" in e for e in rejected[0]["errors"]))

    def test_unknown_gap_id_is_still_rejected(self):
        accepted, rejected = intake_web([{**self.record, "gap_id": "other"}], self.gaps)
        self.assertEqual(accepted, [])
        self.assertTrue(any("gap_id" in e for e in rejected[0]["errors"]))

    def test_corpus_chunk_ids_remain_excluded_from_web_evidence(self):
        for field in ("gap", "verbatim"):
            for chunk_id in ("38.214-17.0.0-001", "R1-123456-001"):
                for agent in ("claude-direct", "codex-direct"):
                    with self.subTest(field=field, chunk_id=chunk_id, agent=agent):
                        accepted, rejected = intake_web(
                            [{**self.record, field: chunk_id, "retrieved_by": agent}], self.gaps)
                        self.assertEqual(accepted, [])
                        self.assertTrue(any("chunkId" in e for e in rejected[0]["errors"]))

    def test_rejected_record_does_not_relabel_valid_record(self):
        invalid = {**self.record, "retrieved_by": "web_search"}
        accepted, rejected = intake_web([self.record, invalid], self.gaps)
        self.assertEqual(accepted, [self.record])
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["record"], invalid)

    def test_binding_requires_exported_gap_condition_and_axis(self):
        for fields in ({"gap_id": None}, {"gap_id": ""}, {"condition": "①"},
                       {"axis_id": "different-axis"}, {"axis_id": ""}):
            with self.subTest(fields=fields):
                accepted, rejected = intake_web([{**self.record, **fields}], self.gaps)
                self.assertEqual(accepted, [])
                self.assertEqual(len(rejected), 1)

    def test_generated_background_requires_recorded_condition_review(self):
        gaps = [{**self.gaps[0], "requires_gap_review": True}]
        for rationale in (None, "", "   ", [], True):
            with self.subTest(rationale=rationale):
                accepted, rejected = intake_web(
                    [{**self.record, "condition_justification": rationale}], gaps)
                self.assertEqual(accepted, [])
                self.assertTrue(any("condition_justification" in e for e in rejected[0]["errors"]))
        record = {**self.record, "condition_justification": "Synthetic result requires decision context."}
        self.assertEqual(intake_web([record], gaps), ([record], []))

    def test_step_one_return_gap_cannot_authorize_web_reinforcement(self):
        gaps = [{**self.gaps[0], "condition": None, "status": "return_to_step1"}]
        accepted, rejected = intake_web([self.record], gaps)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)

    def test_malformed_fields_are_rejected_without_dropping_valid_records(self):
        invalid = [None, 1, [], {**self.record, "gap": []}, {**self.record, "url": {}},
                   {**self.record, "verbatim": 3}, {**self.record, "gap_id": ["example.background"]}]
        accepted, rejected = intake_web(invalid + [self.record], self.gaps)
        self.assertEqual(accepted, [self.record])
        self.assertEqual(len(rejected), len(invalid))

    def test_source_url_requires_an_http_host(self):
        for url in ("not a URL", "file:///tmp/source", "https:///missing-host",
                    "javascript:alert(1)", "https://[invalid", "https://exa mple.org"):
            with self.subTest(url=url):
                accepted, rejected = intake_web([{**self.record, "url": url}], self.gaps)
                self.assertEqual(accepted, [])
                self.assertTrue(any("url" in error for error in rejected[0]["errors"]))

    def test_malformed_containers_and_duplicate_exported_ids_fail_explicitly(self):
        for records, gaps in (({}, self.gaps), ([self.record], {}),
                              ([self.record], [None]), ([self.record], self.gaps * 2)):
            with self.subTest(records=records, gaps=gaps), self.assertRaises(ValueError):
                intake_web(records, gaps)

    def test_spec_attribution_uses_whole_number_including_part_suffix(self):
        axes = {"base": ["38.211"], "part": ["38.523-1"]}
        for body in ("TS 38.2110", "TS 138.211", "TS 38.211-1", "TS 38.523-10"):
            with self.subTest(body=body):
                self.assertEqual(related_axes(body, axes)[0], [])
        self.assertEqual([row["axis_id"] for row in related_axes("TS 38.211.", axes)[0]], ["base"])
        self.assertEqual([row["axis_id"] for row in related_axes("TS 38.523-1 § 7", axes)[0]], ["part"])


class StudyEvidenceTests(unittest.TestCase):
    @staticmethod
    def _source_pair():
        payload = {"chunkId": "synthetic-tr-001", "trNumber": "38.901", "sectionNumber": "7.2",
                   "text": "It was agreed that synthetic evidence should be reviewed.", "release": "Rel19"}
        hit = {"chunkId": payload["chunkId"], "spec": payload["trNumber"],
               "sectionNumber": payload["sectionNumber"], "_body": payload["text"],
               "destinationKind": "clause", "destination": "7.2", "disposition": "used", "score": 0.8}
        return hit, payload

    def test_tr_sweep_recovers_source_metadata_as_well_as_body(self):
        hit, payload = self._source_pair()
        with patch("study_web.layer_sweep.identity_terms", return_value=["synthetic"]), \
             patch("study_web.collections_of", side_effect=lambda kind: {
                 "present": ["synthetic_tr_sections"] if kind == "tr_sections" else []}), \
             patch("study_web.probe_collection", return_value={"hits": [hit]}), \
             patch("study_web._payload_index", return_value={hit["chunkId"]: payload}) as lookup:
            elements, _, _ = sweep_study({}, {"selected": ["synthetic"]}, {"axes": []})
        lookup.assert_called_once_with("synthetic_tr_sections", [hit["chunkId"]])
        self.assertEqual((elements[0]["destinationKind"], elements[0]["destination"], elements[0]["release"]),
                         ("clause", "7.2", "Rel19"))

    def test_element_refuses_mixed_source_identity_body_or_position(self):
        hit, payload = self._source_pair()
        for change in ({"chunkId": "other-id"}, {"trNumber": "38.902"},
                       {"sectionNumber": "9.1"}, {"text": "Another source body"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                _element(hit, "synthetic_tr_sections", "tr_sections", "synthetic",
                         {**payload, **change}, {})

    def test_source_lookup_rejects_missing_or_malformed_chunk_identity(self):
        for chunk_id in (None, "", "   ", False, 1, []):
            with self.subTest(chunk_id=chunk_id), \
                 patch("study_web.qscroll_all") as query, self.assertRaises(ValueError):
                _payload_index("synthetic_tr_sections", [chunk_id])
            query.assert_not_called()

    def test_study_stems_exclude_release_tags_and_preserve_technical_terms(self):
        for suffix in ("Rel19", "r19", "Release19", "Rel-19"):
            with self.subTest(suffix=suffix):
                self.assertEqual(_stems(["NR_Synthetic_" + suffix]), ["synthetic"])
        self.assertEqual(_stems(["NR_relocation19_Rel19"]), ["relocation"])

    def test_payload_lookup_rejects_conflicting_source_identity(self):
        payloads = [{"chunkId": "same-id", "meetingId": meeting} for meeting in ("A", "B")]
        with patch("study_web.qscroll_all", return_value=payloads), \
             patch("study_web.planning_common.qpost", side_effect=AssertionError("network forbidden")):
            with self.assertRaisesRegex(ValueError, "같은 chunkId"):
                _payload_index("synthetic_tdoc_chunks", ["same-id"])

    def test_payload_lookup_batches_distinct_ids_and_accepts_identical_replicas(self):
        payload = {"chunkId": "same-id", "meetingId": "A"}
        with patch("study_web.qscroll_all", return_value=[payload, copy.deepcopy(payload)]) as scroll, \
             patch("study_web.planning_common.qpost", side_effect=AssertionError("network forbidden")):
            result = _payload_index("synthetic_tdoc_chunks", ["same-id", "same-id"])
        self.assertEqual(result, {"same-id": payload})
        self.assertEqual(scroll.call_count, 1)
        self.assertEqual(scroll.call_args.args[1][0]["match"]["any"], ["same-id"])

    def test_payload_lookup_rejects_missing_payload_instead_of_dropping_metadata(self):
        with patch("study_web.qscroll_all", return_value=[]), \
             patch("study_web.planning_common.qpost", side_effect=AssertionError("network forbidden")):
            with self.assertRaisesRegex(ValueError, "payload 미회수"):
                _payload_index("synthetic_tdoc_chunks", ["missing-id"])

    def test_payload_lookup_checks_identity_across_scroll_pages(self):
        pages = [
            {"result": {"points": [{"payload": {"chunkId": "same-id", "meetingId": "A"}}],
                        "next_page_offset": "synthetic-next-page"}},
            {"result": {"points": [{"payload": {"chunkId": "same-id", "meetingId": "B"}}],
                        "next_page_offset": None}},
        ]
        with patch("study_web.planning_common.qpost", side_effect=pages) as request:
            with self.assertRaisesRegex(ValueError, "같은 chunkId"):
                _payload_index("synthetic_tdoc_chunks", ["same-id"])
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[1].args[1]["offset"], "synthetic-next-page")

    def test_cli_exit_code_reflects_failed_checks(self):
        result = {
            "summary": {"elements": 0, "used": 0, "roles": {}, "axis_attributed": 0,
                        "attribution_by_via": {}, "gaps_open": 0},
            "term_selection": {"selected_by_kind": {"tr_sections": [], "tdoc_chunks": []},
                               "identity_terms": 0},
            "probes": [], "gaps": [], "web_reinforcement": [],
            "checks": {"anchor_attribution": {"feature_anchors": 0},
                       "web_intake_rejected": [], "verdict_invariance": {"invariant": True},
                       "isolation": {"isolated": True}},
        }
        failures = ({}, {"web_intake_rejected": [{"errors": ["synthetic rejection"]}]},
                    {"verdict_invariance": {"invariant": False}}, {"isolation": {"isolated": False}})
        for changes in failures:
            with self.subTest(changes=changes):
                record = copy.deepcopy(result)
                record["checks"].update(changes)
                with patch("study_web.sys.argv", ["study_web.py", "--case-id", "synthetic"]), \
                     patch("study_web.run", return_value=record), \
                     patch("study_web.log_dir", return_value=Path("synthetic-case")), \
                     patch("study_web.write_json") as writer, \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(), 1 if changes else 0)
                    self.assertEqual(writer.call_count, 2)

    def test_zero_tr_census_does_not_suppress_tdoc_vocabulary(self):
        vocab = {"acronym": ["SYN"], "expanded_or_descriptive": ["synthetic expanded term"]}
        idents = ["SYN", "synthetic expanded term"]
        with patch("study_web.layer_sweep.identity_terms", return_value=idents), \
             patch("study_web.planning_common.count_matched_total",
                   return_value={"matched": 0, "total": 2, "text_field": "text"}):
            selection = term_selection(vocab, ["synthetic_tr_sections"])
        self.assertEqual(selection["selected"], ["SYN"])
        with patch("study_web.layer_sweep.identity_terms", return_value=idents), \
             patch("study_web.collections_of", side_effect=lambda kind: {"present": ["synthetic_" + kind]}), \
             patch("study_web.probe_collection", return_value={"hits": []}) as probe, \
             patch("study_web._payload_index", return_value={}), \
             patch("study_web.text_field", return_value="synthetic-body"):
            sweep_study(vocab, selection, {"axes": []})
        self.assertEqual([(c.args[1], c.args[2]) for c in probe.call_args_list],
                         [("tr_sections", "SYN"), ("tdoc_chunks", "SYN"),
                          ("tdoc_chunks", "synthetic expanded term")])

    def test_background_gap_does_not_claim_normative_value_or_global_absence(self):
        import planning_common
        sweep = {"axes": [{"axis_id": "example", "verdict": planning_common.VERDICT_RECOVERED}]}
        selection = [{"axis_id": "example", "verdict": planning_common.VERDICT_RECOVERED}]
        with patch("study_web._role_surfaces", return_value={}):
            gap = emit_gaps(sweep, [], selection)[0]
        self.assertNotIn("규정된 값(결과)만 확인", gap["gap"])
        self.assertIn("이번", gap["gap"])
        self.assertTrue(gap["requires_gap_review"])

    def test_offline_gap_refresh_preserves_observations_and_refuses_verdict_drift(self):
        from study_web import refresh_gaps
        import planning_common
        sweep={'case_id':'synthetic','axes':[{'axis_id':'axis','verdict':planning_common.VERDICT_RECOVERED}]}
        record={'case_id':'synthetic','selection':copy.deepcopy(sweep['axes']),
                'study':{'trs':[]},'probes':[{'query':'keep','hits':[{'score':0.4}]}],
                'summary':{'gaps_open':0,'used':12},'gaps':[],
                'checks':{'verdict_invariance':{'invariant':True},'isolation':{'isolated':True}}}
        before=copy.deepcopy(record)
        with patch('study_web._role_surfaces',return_value={}): result=refresh_gaps(record,sweep)
        self.assertEqual(record,before)
        self.assertEqual(result['probes'],before['probes'])
        self.assertEqual(result['summary']['used'],12)
        self.assertEqual(result['summary']['gaps_open'],1)
        self.assertIn('이번',result['gaps'][0]['gap'])
        self.assertTrue(result['gaps'][0]['requires_gap_review'])
        self.assertNotIn('규정된 값(결과)만 확인',result['gaps'][0]['gap'])
        self.assertIn('기존 TS·CR 근거',result['gaps'][0]['what_to_confirm'])
        import study_web
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); target=d/'step4_study_web.json'
            target.write_text(json.dumps(record)); original=target.read_bytes()
            (d/'step1_layer_sweep.json').write_text(json.dumps(sweep))
            with patch('study_web.planning_common.log_dir_ro',return_value=d), \
                 patch('study_web.sys.argv',['study','--case-id','synthetic','--refresh-gaps',
                                             '--expected-sha256',hashlib.sha256(original).hexdigest()]), \
                 patch('study_web.run') as live, patch('study_web._role_surfaces',return_value={}), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(study_web.main(),0)
            live.assert_not_called()
            saved=json.loads(target.read_text())
            self.assertEqual(saved['probes'],record['probes'])
            self.assertEqual(json.loads((d/'step4_web_gaps.json').read_text()),saved['gaps'])
            self.assertEqual(saved['gap_derivation']['source_step4_sha256'],hashlib.sha256(original).hexdigest())
        record['selection'][0]['verdict']='different'
        with self.assertRaises(ValueError): refresh_gaps(record,sweep)

    def test_offline_cli_refuses_wrong_hash_without_retrieving(self):
        import study_web
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); target=d/'step4_study_web.json'; target.write_text('{}')
            (d/'step1_layer_sweep.json').write_text('{}')
            with patch('study_web.planning_common.log_dir_ro',return_value=d), \
                 patch('study_web.sys.argv',['study','--case-id','synthetic','--refresh-gaps',
                                             '--expected-sha256','0'*64]), \
                 patch('study_web.run') as live, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit): study_web.main()
            live.assert_not_called()
            self.assertEqual(target.read_text(),'{}')

    def test_study_order_compares_meetings_within_each_working_group(self):
        step0 = {"wi_binding": {"codes": ["NR_Synthetic"]}}
        activity = {"meetings": [
            {"wg": "RAN1", "meetingNumberInt": 100},
            {"wg": "RAN1", "meetingNumberInt": 105},
            {"wg": "RAN2", "meetingNumberInt": 20},
        ]}
        candidates = {
            "RAN1": [{"code": "FS_Synthetic", "first_meeting": 90}],
            "RAN2": [{"code": "FS_Synthetic", "first_meeting": 30}],
            "RAN3": [{"code": "FS_Synthetic", "first_meeting": 10}],
        }
        with patch("study_web.wg_labels", return_value=list(candidates)), \
             patch("study_web.run_cypher", side_effect=lambda wg, *_a, **_k: candidates[wg]):
            result = study_to_wi(step0, activity)
        self.assertEqual([c["precedes_bound_wi"] for c in result["candidates"]],
                         [True, False, None])
        self.assertEqual(result["bound_timeline"]["by_wg"]["RAN1"],
                         {"first_meeting": 100, "last_meeting": 105})
        self.assertIsNone(result["bound_timeline"]["first_meeting"])

    def test_missing_or_invalid_meeting_identity_does_not_imply_order(self):
        for meetings in ([], [{"meetingNumberInt": 100}],
                         [{"wg": "RAN1", "meetingNumberInt": True}],
                         [{"wg": "RAN1", "meetingNumberInt": "100"}]):
            with self.subTest(meetings=meetings), \
                 patch("study_web.wg_labels", return_value=["RAN1"]), \
                 patch("study_web.run_cypher", return_value=[
                     {"code": "FS_Synthetic", "first_meeting": 50}]):
                result = study_to_wi({"wi_binding": {"codes": ["NR_Synthetic"]}},
                                     {"meetings": meetings})
                self.assertIsNone(result["candidates"][0]["precedes_bound_wi"])

    def test_crosscheck_counts_ts_candidates_without_claiming_content_confirmation(self):
        elements = [{"chunkId": "synthetic-agreement", "role": "agreement",
                     "disposition": "used", "related_axes": [{"axis_id": "example"}]}]
        for kind, expected in (("cr_chunks", 0), ("tr_sections", 0), ("sections", 1)):
            with self.subTest(kind=kind):
                sweep = {"axes": [{"axis_id": "example", "probes": [
                    {"collection_kind": kind, "collection": "synthetic_" + kind,
                     "hits": [{"chunkId": "synthetic-candidate", "disposition": "used"}]}
                ]}]}
                result = agreement_crosscheck(elements, sweep)[0]
                self.assertEqual(result["ts_used_hits"], {"example": expected})
                self.assertEqual(result["ts_evidence_available"], bool(expected))
                self.assertIsNone(result["ts_corroborated"])
                self.assertTrue(result["requires_source_comparison"])

    def test_repeated_ts_probe_does_not_count_a_source_twice(self):
        elements = [{"chunkId": "synthetic-agreement", "role": "agreement",
                     "disposition": "used", "related_axes": [{"axis_id": "example"}]}]
        probe = {"collection_kind": "sections", "collection": "synthetic_ts_sections",
                 "hits": [{"chunkId": "same-source", "disposition": "used"},
                          {"chunkId": "dropped-source", "disposition": "dropped"}]}
        sweep = {"axes": [{"axis_id": "example", "probes": [probe, copy.deepcopy(probe)]}]}
        self.assertEqual(agreement_crosscheck(elements, sweep)[0]["ts_used_hits"],
                         {"example": 1})

    def test_single_group_timeline_preserves_zero_and_does_not_infer_equal_precedence(self):
        activity = {"meetings": [{"wg": "RAN1", "meetingNumberInt": 0}]}
        with patch("study_web.wg_labels", return_value=["RAN1"]), \
             patch("study_web.run_cypher", return_value=[
                 {"code": "FS_Synthetic", "first_meeting": 0},
                 {"code": "FS_Invalid", "first_meeting": True}]):
            result = study_to_wi({"wi_binding": {"codes": ["NR_Synthetic"]}}, activity)
        self.assertEqual(result["bound_timeline"]["first_meeting"], 0)
        self.assertEqual([c["precedes_bound_wi"] for c in result["candidates"]], [False, None])

    def test_missing_activity_or_query_failure_keeps_uncertainty(self):
        with patch("study_web.wg_labels", return_value=["RAN1", "RAN2"]), \
             patch("study_web.run_cypher", side_effect=[
                 RuntimeError("synthetic failure"),
                 [{"code": "FS_Synthetic", "first_meeting": 20}]]):
            result = study_to_wi({"wi_binding": {"codes": ["NR_Synthetic"]}}, None)
        self.assertIn("RAN1", result["errors"])
        self.assertIsNone(result["candidates"][0]["precedes_bound_wi"])

    def test_failed_study_query_is_not_reported_as_an_empty_dataset(self):
        with patch("study_web.wg_labels", return_value=["RAN1"]), \
             patch("study_web.run_cypher", side_effect=RuntimeError("synthetic failure")):
            result = study_to_wi({"wi_binding": {"codes": ["NR_Synthetic"]}}, None)
        self.assertIn("조회 오류", result["note"])
        self.assertNotIn("항목 0건", result["note"])

    def test_same_chunk_id_in_two_collections_remains_two_ts_candidates(self):
        elements = [{"chunkId": "synthetic-agreement", "role": "agreement",
                     "disposition": "used", "related_axes": [{"axis_id": "example"}]}]
        sweep = {"axes": [{"axis_id": "example", "probes": [
            {"collection_kind": "sections", "collection": collection,
             "hits": [{"chunkId": "same-id", "disposition": "used"}]}
            for collection in ("ran1_ts_sections", "ran2_ts_sections")]}]}
        before = copy.deepcopy((elements, sweep))
        result = agreement_crosscheck(elements, sweep)[0]
        self.assertEqual(result["ts_used_hits"], {"example": 2})
        self.assertEqual(result["ts_candidate_axes"], ["example"])
        self.assertEqual(result["corroborated_axes"], [])
        self.assertEqual((elements, sweep), before)

    def test_only_used_agreements_are_crosschecked(self):
        elements = [{"chunkId": "dropped", "role": "agreement", "disposition": "dropped"},
                    {"chunkId": "candidate", "role": "candidate", "disposition": "used"}]
        self.assertEqual(agreement_crosscheck(elements, {"axes": []}), [])


if __name__ == "__main__":
    unittest.main()
