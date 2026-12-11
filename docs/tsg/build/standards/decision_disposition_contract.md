# 회의 결정의 대상별 처분 계약

DecisionDisposition는 회의 결정이 특정 기고문을 어떻게 처리했는지 원문 근거와 함께 표현합니다. Resolution의 REFERENCES는 기존 참조 의미를 유지하며, 문서의 전역 status와 개별 회의 결정의 처분은 각각의 사실로 사용합니다. 이 계약은 core 7.0.0에서 도입한 EvidenceAssertion 모델로 대상별 처분과 그 근거를 저장합니다.

이 문서에서 assertion은 대상별 판정 항목, entry는 회의록의 문서별 항목을 뜻합니다. header는 해당 항목의 첫머리에 적힌 문서번호·제목·유형이며, Word 파일의 머리글을 설명할 때는 따로 구분합니다. accepted 본문은 문서의 변경 이력을 반영해 판독에 사용하는 본문입니다. 아래 필드명과 판정 코드는 실제 저장 이름을 그대로 씁니다.

## 식별자와 처분 판정

각 assertion의 식별자는 `WG:resolutionId:targetTdocNumber`입니다. dispositionOf는 해당 Resolution, dispositionTarget은 원문의 Tdoc IRI, targetTdocNumber는 원문의 표기를 보존합니다. Phase 1에 대상 Tdoc이 아직 없을 때도 assertion과 근거는 보존하며, live DISPOSITION_TARGET 간선은 실제 대상이 존재할 때 연결합니다. 이 차이는 적재 결과의 missingTargets에 집계합니다.

dispositionCode는 agreed, withdrawn, rejected, noted, postponed, revised, endorsed, not_pursued, partially_agreed, conditionally_agreed, not_agreed, not_treated, merged, not_concluded, replied_to, ambiguous를 구분합니다. `agreed`는 대상 문서에 직접 결속된 명시적 승인 술어입니다. 구판→신판 전환에서는 각 revision을 따로 판독합니다. 번호가 지정된 TP, 절, 부록, 일부 변경의 수용은 partially_agreed, 수정 조건을 붙인 수용은 conditionally_agreed로 보존합니다. 과거 문서의 인용, 승인 여부 질문, 미래 계획은 현재 결정의 무조건 승인으로 승격하지 않습니다.

evidenceStatus의 source_verified는 accepted DOCX 원문·SHA·body block span과 명시적 로컬 문장 규칙의 일치를 뜻합니다. 전문가 검증 완료를 뜻하지 않습니다. 대상별 처분이 명시되지 않거나 복수 처분의 문맥이 해소되지 않은 경우 ambiguous/pending으로 보존합니다. 철회 또는 거절이라는 원문 처분도 근거가 일치하면 source_verified입니다. 공통 evidenceStatus의 rejected는 근거 검증 상태이므로 dispositionCode의 rejected와 구분합니다.

evidencePath, evidenceSha256, evidenceLocator, evidenceQuote와 assessmentMethod를 함께 저장합니다. assessmentMethod에는 원래 결정의 body_blocks, subject attribution, 적용한 규칙을 기록합니다. RAN5의 subject_tdoc은 원문 제목과 구조 경계를 독립 대조합니다. 적재 직전에 현재 원문 SHA, 정확한 인용문, 해당 Resolution의 원래 span, 원래 대상 목록과 판독 결과를 재검사합니다.

assessmentMethod의 scope는 whole_target, subdocument, undetermined를 구분합니다. 수신 LS에 대한 답변의 승인, 다른 회의에서의 과거 승인, intent·offline consensus·표의 수용, rapporteur CR에 편입하기로 한 합의와 쟁점 수정 합의는 대상 문서 전체의 무조건 승인과 각각 구분합니다. checked subject의 proposal/list 채택도 subdocument로 보존합니다.

## 원문·대상 신원과 검사 범위

원문이 명시한 문서 번호와 실제 문서 신원이 충돌한 사례는 각 WG 입력의 `decision_disposition_identity_reviews.json`에 기록합니다. 이 신원 검토 기록은 회의록의 path/SHA/span과 실제 TDoc_List XLSX의 path/SHA/sheet/행·선택 필드를 함께 저장하여 원문과 대상 신원을 연결합니다. 생성기와 적재 검증기는 현재 원본 행을 독립 대조하고, 해당 assertion을 ambiguous/pending으로 유지합니다. 원문 자체의 처분은 assessmentMethod.sourceDispositionCode로 보존하며, 원래 REFERENCES와 문서 번호를 추측으로 교체하지 않습니다. 검토 기록의 원본이 변경되면 재검토를 요구하며 적재를 중단합니다. TS 표기만 오기이고 TDOC/CR/Release가 일치하는 사례는 이 신원 충돌과 구분하여 기록합니다.

대상 분모는 현행 parsed reports의 Agreement·Conclusion·WorkingAssumption에 기록된 referenced_tdocs 및 확인된 subject_tdoc의 전체 고유 `(결정, 대상)`과, accepted Final Report의 별도 문서 entry에서 복구한 처분 사건입니다. 대상이 없는 기술 결정은 coverage의 decisions에 포함하고, 복구된 문서 결정과 report별 checked-entry·CR·Decision 분모는 documentSourceCensus에 별도 기록합니다. 자동 판독 coverage와 사람이 직접 원문을 대조한 사례 coverage를 구분합니다.

## 문서별 결정과 부록 표 처리

`document_decision_source.py`는 checked Tdoc header, 명시 Type 또는 구양식 Source/CR descriptor와 해당 entry의 Decision 필드를 결속합니다. 제목의 continuation, 다른 WG·plenary의 checked header, 의제 heading을 경계로 사용합니다. discussion 안의 문서 인용은 새 entry 경계가 아닙니다.

Type·Source 메타데이터가 없는 줄은 두 조건을 모두 만족할 때 entry header로 받습니다. 줄 머리의 문서번호가 그 회의의 Phase 1 TDoc 목록에 있고, 줄의 제목이 목록에 등록된 그 문서의 제목으로 시작해야 합니다. 이 header의 유형 근거는 `listed_document_line`으로 기록하며, 목록의 CR 번호·규격은 `listedCR`에 함께 남깁니다. 이렇게 받은 entry는 다음 후보 header에서 끝나므로, Decision 문단은 가장 가까운 앞 header의 문서에 결속됩니다. Type·Source 메타데이터를 가진 entry가 자기 Decision 문단이나 다음 heading에 닿기 전에 나온 목록 줄은 그 entry가 인용한 본문(예: Abstract 안의 CR 목록)이며 새 entry를 시작하지 않습니다.

Decision 문장이 CR을 이름으로 가리키는 경우(`Final CR is agreed in R1-N (38.202, CR 0017)`)에는 문장의 CR 번호·규격을 header 문서의 `listedCR`과 대조합니다. 일치하면 `explicit_own_CR_descriptor_agreement`로 그 문서의 처분을 확정하고, 다르면 `named_CR_differs_from_header_document`로 판단을 보류합니다.

목록 줄로 받은 entry에서는 `Decision:` 표지가 없는 상태 줄도 그 문서의 처분 문단으로 읽습니다. 상태 줄은 처분어(`Agreed`·`Approved`·`Endorsed`·`Noted`·`Revised`·`Merged`·`Withdrawn`·`Postponed`·`Not agreed`·`Not pursued`·`Not treated` 등)로 시작하는 줄이며, 줄 머리에 `=>` 표지나 전자회의 토의 번호 `[NNN]`가 올 수 있고 `The CR is`·`The document is` 주어가 처분어 앞에 올 수 있습니다. 이 줄은 `Decision: The document was …` 문장과 같은 분류 규칙을 거치고, 근거 인용에는 원문 줄을 그대로 싣습니다. 어떤 문서에 해당하는 처분인지는 다음 조건으로 정합니다.

- 콜론으로 끝나는 줄(`Withdrawn contributions:`)은 뒤따르는 줄들의 제목이므로 처분 문단으로 받지 않습니다.
- `The CR is …`는 header 문서가 TDoc 목록에 CR로 등록되어 `listedCR`을 가진 경우에 그 문서를 가리킵니다. 그렇지 않은 header에서는 `CR_subject_on_header_not_listed_as_CR`로 판단을 보류합니다.
- 표지·주어가 없는 처분어 한 줄은 header 줄 바로 뒤(사이에 다른 처분 문단만 있는 경우 포함)에 있거나 header 문서가 CR일 때 그 문서의 처분입니다. CR이 아닌 문서의 토의 본문 뒤에 놓인 처분어 한 줄은 토의 속 제안을 닫는 문장일 수 있으므로 `bare_status_line_after_discussion_in_non_CR_entry`로 판단을 보류합니다.
- 표지·주어가 없는 처분어 한 줄과 header 사이에 빈 문단이 있으면 그 줄은 위에 나열된 문서 묶음 전체에 붙은 줄이며 어느 문서도 이름으로 가리키지 않으므로 `bare_status_line_detached_by_empty_paragraph`로 판단을 보류합니다. `=>`·`[NNN]` 표지나 주어가 있는 줄은 빈 문단 뒤에서도 가장 가까운 앞 header의 처분으로 읽습니다.

Type·Source 메타데이터를 가진 entry는 `Decision:` 표지가 있는 문단만 처분 문단으로 읽습니다.

`The document was agreed.`와 같은 문서 처분은 source-defined `DOC-회의번호-대상-b원문블록` Resolution으로 보존하며 resolutionScope는 document_disposition입니다. 같은 문서의 여러 회의 처분은 서로 다른 사건입니다. content에는 제목·유형·원문 논의·Decision을 포함한 accepted entry 전체를 저장합니다. 원래 기술 AGR/CON/WA 사건은 그대로 유지합니다.

RAN1과 RAN2의 명시적 CR 부록 표는 `annex_cr_table_row` 유형의 근거로 처리합니다. 열 이름은 WG별로 `document_decision_source.ANNEX_COLUMN_NAMES`가 정합니다. RAN1은 표제(`List of CRs agreed at RAN1 #N`, `List of draft CRs endorsed at RAN1 #N`)가 표의 처분을 정하고, 표 사이에 놓인 안내 문단(`Endorsed … CRs`, `The following CRs are endorsed.`)이 있으면 그 문단이 바로 다음 표의 처분을 정합니다. 처분을 정할 수 없는 안내 문단 아래의 표와, 문서번호 칸이 해당 WG의 문서번호 형식으로 적히지 않은 행은 처분을 만들지 않습니다. 사건 키는 회의·표 블록·accepted 행·해당 WG 문서번호에 결속합니다. 문서번호 열은 표 헤더로 정하며, 다른 열의 참조 번호를 대상에 포함하지 않습니다. evidenceLocator는 `word/document.xml accepted table block N row R; governing body blocks [S,E)`이고, evidenceQuote/content에는 실제 표 헤더·정확한 해당 행·표를 통제하는 표제와 문단을 함께 저장합니다. 다른 문서의 행은 이 assertion의 인용에서 제외합니다. 생성·적재 검증은 원문 SHA, accepted XML 표의 헤더와 행, 통제 문맥 및 대상 열을 다시 읽어 확인합니다.

단일 합의 목록의 표제와 footer는 함께 판독합니다. 원칙적 합의는 명시적 최종 승인과 구별하여 pending으로 보존합니다. WG/TSG 상태가 함께 있는 표는 해당 WG 상태 셀을 사용하고 후속 TSG 상태를 WG 처분으로 옮기지 않습니다. 기고문의 제목·규격·CR 번호·revision·release는 각 헤더에 결속된 셀에서 읽습니다. 이 descriptor와 실제 Phase1 대상 판본의 충돌에는 같은 신원·판본 gate를 적용합니다. 명시 문서번호가 없는 행은 미결속 분모로 남기며 실제 문서 노드를 추정하여 만들지 않습니다.

`approved as 다른번호`는 원래 header 문서의 revision 전환과 명시된 output의 승인을 각각 기록합니다. `X is revised in Y`(`in`·`to`·`into`·`as`)에서 Y는 개정의 산출 문서입니다. revised 처분은 주어 X에 결속하고, Y의 처분은 Y에 직접 걸린 술어에서 읽습니다. 그런 술어가 문장에 없으면 Y는 그 문장에서 ambiguous로 남습니다. 문서가 자기 번호로 개정됐다고 적은 entry(`The document was revised to <자기 번호>`)는 주어 자리의 결속으로 revised를 유지합니다. 미래·조건·다른 회의 문맥은 그대로 평가합니다. 한 entry의 technical Decision과 정식 document Decision도 구분합니다. actual source가 agreed를 지지하는 event에 Agreement label을 부여하고, 나머지 event는 Resolution으로 표현합니다. Approval CQ는 event label과 함께 대상별 disposition도 사용합니다.

출력 번호를 지정한 승인(`agreed in Y`, `approved as Y`)은 승인 동사와 번호 사이의 수식어와 번호 뒤의 수식어를 같은 규칙으로 읽습니다. 수식어는 원칙적 승인, `unseen`, output이 만들어진 변경을 기술하는 변경 문구(`with the change above`, `without change #2`), output 자신의 CR descriptor와 revision 표기(`as CR0223 to 36.212`, `r1`, `CR rev 2`, `36213CR0948r1`, `(TS36.213, Rel-15, CR1190)`)입니다. 변경 문구는 header가 output으로 바뀐 과정을 기술하고 output은 그 변경을 이미 담고 있으므로, 어느 쪽에 놓이든 output은 agreed이고 header는 revised입니다. 원칙적 승인은 승인 자체를 한정하므로 어느 위치에 있어도 output은 conditionally_agreed입니다. 문서 entry의 원칙적 승인(`agreed in principle in Y` 포함)은 conditionally_agreed이고, 단일 합의 목록 표의 원칙적 합의는 위 규칙대로 pending입니다. 두 판독은 서로 다른 원문 진술에서 나오므로 각각 보존합니다. 변경 문구는 변경을 명명하는 `with`·`without` 구이며, 조건(`assuming the following update`)과 다른 문서와의 관계(`with shadow CRs in Y2`)는 적힌 대로 판독합니다. 출력 번호 없이 자기 문서에 변경을 붙인 승인(`Agreed with this change.`)은 수정 조건을 붙인 수용이므로 conditionally_agreed이며, 관사·지시어·형용사(`this`, `these`, `the above`, `editorial`)는 판독을 바꾸지 않습니다. `with no changes`와 `without changes`는 무조건 승인입니다.

긴 Decision 필드 안의 한 승인 절이 output을 지정하면 그 절만으로 output을 판독합니다(`explicit_document_revision_output_clause_approval`). 절은 필드·문장·날짜가 적힌 전자결정 preamble·`and` 등위에서 시작하며, 쉼표 뒤에서는 자기 주어와 계사를 가져야 합니다. 절 안의 미래·조건 표현, 같은 output의 다른 언급, output의 재개정이 있으면 그 절은 output을 확정하지 않습니다. 승인의 목적어가 문서가 담은 TP인 경우(`Agreed TP and editor will reflect it`)는 문서의 일부를 수용한 것이므로 partially_agreed입니다(`document_TP_object_approval`). 승인 술어의 목적어가 header가 아닌 다른 번호이고 `in`·`as`나 merge 관계가 적혀 있지 않으면(`Agreed R2-1702219`) header의 처분은 ambiguous이고(`approval_of_another_number_without_relation`) 그 번호는 output이 아닙니다. 다른 문서(rapporteur·running CR, TR·TS, baseline, 다른 번호의 문서)에 내용을 편입하기로 한 합의는 대상 문서 전체의 무조건 승인과 구분하여 ambiguous로 보존하며(`incorporation_agreement_requires_adjudication`), 부정된 편입(`not to be merged`)은 편입을 진술하지 않습니다.

정식 document Decision의 not treated·merged·not concluded·replied to는 각각 명시된 처분으로 보존합니다. 이러한 처리 상태와 기술적 endorsement, 부분 승인은 전체 문서 승인과 별도로 조회합니다.

## 회의·판본 연결

전자회의는 canonicalMeetingNumber의 명시 alias를 Phase1의 유일한 실제 Meeting IRI로 해소합니다. 의제도 실제 Phase1 AgendaItem IRI를 사용합니다. 실제 Tdoc이 없는 source target과 assertion IRI는 보존하고 missing target으로 계수합니다. 원문 Type:CR 및 명시 spec/CR번호/release와 Phase1 target 속성이 충돌하면 원래 처분을 보존한 pending으로 분류합니다. 독립적으로 대조한 actual CR cover가 같은 문서임을 입증한 metadata discrepancy는 document_decision_identity_reviews.json의 report/cover SHA·정확한 span·quote를 검증한 뒤 해당 source disposition을 유지합니다. 실제로 title/CR 신원이 다른 사례는 identity_conflict로 구분합니다. 원문 문서번호 오기가 실제 DOCX·ZIP·원본 TDoc_List 행으로 해소되면 document_decision_target_aliases.json의 exact source entry에 한해 canonical endpoint를 사용합니다. dispositionId와 targetTdocNumber 및 content는 원문 표기를 유지하고 dispositionTarget·aboutTdoc·references만 확인된 실제 문서를 가리킵니다. 다른 entry나 회의로 alias를 전파하지 않습니다.

CR release는 제목의 기술 주제에 포함된 Rel 표기가 아니라 확인된 CR descriptor의 뒤 문맥에서 읽습니다. draftCR/pCR는 기존 Phase1의 CR 계열이며 CR번호 0000은 알려진 정식 번호와 구분하는 placeholder 값입니다. 실제 원문이 discussion/text proposal인 draftCR는 원래 Tdoc 분류를 유지합니다. 같은 문서의 metadata 차이를 해소하는 판정과 실제 Tdoc의 class·메타데이터를 수정하는 작업도 별개입니다.

CR descriptor에 revision이 명시되면 assessmentMethod.targetIdentity.sourceCrRevision에 보존하고 실제 대상의 crRevision과 대조합니다. 서로 다르거나 대상 revision이 미배정인 경우에는 sourceDispositionCode를 보존한 ambiguous/pending으로 분류합니다. 이 조건은 Type:other에도 적용하며 같은 문서번호·제목을 확인한 metadata discrepancy 검토 기록으로 우회하지 않습니다. 보고서가 가리킨 정확한 개정본 원문을 추가 확보하면 그 판본의 SHA와 인용을 연결한 원본 자료 교정으로 해소합니다. 다른 개정본의 유효한 원문을 보고서 숫자에 맞춰 수정하지 않습니다. 확보한 판본들은 retainedSourceVariants로 보존하고, 보고서가 처분한 판본의 부재와 구분합니다.

원문 문서가 확보되지 않은 신원 검토는 `identityStatus=unresolved_source_document`, 빈 actualDocumentEvidence와 명시 inventoryReason으로 기록합니다. 이 상태와 확인된 identity_conflict는 descriptor 비교 규칙이 바뀌어도 pending으로 유지합니다. 동일 문서 신원 검토 기록은 실제 원문을 요구합니다. DOCX의 accepted block quote 또는 원본 ZIP의 정확한 PPTX member SHA와 slide XML drawing text를 검증합니다. 파일명 부분문자열이나 오래된 Document history의 인용만으로 own-ID를 확정하지 않습니다.

Annex의 새 문서별 처분은 원문 행과 등록 metadata가 일치하더라도 실제 대상 원문을 대조한 identity review를 요구합니다. 정상 일치는 `same_document_source_verified`, 동일 문서의 출처별 metadata 차이는 `same_document_metadata_discrepancy`로 구별합니다. review는 실제 row locator·quote와 own-source SHA·인용을 함께 결속하며, 검토 기록을 아직 확보하지 않은 행은 원래 source disposition을 보존한 pending으로 생성합니다. 표지 대조 기록은 `build_annex_identity_reviews.py`가 실제 문서의 자기 문서번호 블록·CR 양식 머리줄·Title/Release 칸을 읽어 기계 대조로 만들며, 표지를 읽지 못한 행은 기록을 만들지 않습니다.

정상 Annex review는 실제 own-ID와 CR form의 명세·CR 번호, 원문 행에 지정된 revision·release를 직접 대조합니다. release의 `Release 15`, `<Release> Rel-16`, `R17`, 숫자형 표기는 정확한 Release 셀 안에서 정규화합니다. 제목이나 본문의 다른 release 언급을 가져오지 않습니다. 실제 표지 번호 오기는 원본 ZIP/member SHA, 정확한 master 물리행과 후속 coversheet correction 문구, native 변환의 원본·보존본 SHA 및 accepted body hash를 함께 검증합니다.

원문 행의 명시 숫자 revision은 실제 표지의 숫자 revision과 대조합니다. 표지가 최초본의 revision 칸에 적는 `-`는 원문 행이 같은 최초본을 `0`으로 적은 경우에만 같은 값으로 읽습니다. 그 밖의 빈 칸·`-`·양식 placeholder는 미배정 상태로 보존합니다. 실제 CR form의 미배정 번호(`CRNum`, `xxxx`, `---` 등)는 원문 행도 번호를 지정하지 않고 표가 원칙적 합의(`in_principle`) 또는 endorsed 범위일 때 정상 draft 신원으로 표현할 수 있습니다. 이 경우 원칙적 합의의 ambiguous/pending은 그대로 유지합니다. 번호를 감싼 양식 꺾쇠(`<0761>`)와 번호 앞의 `CR` 접두는 표기로 보고 벗기며, Release 칸에 양식 안내문(`Use one of the following releases` 이하)이 함께 들어 있으면 안내문 앞의 값만 읽습니다.

등록 metadata에 revision이 없는 대상은 revision을 등록 정보로 결속할 수 없습니다. 이때 Annex 행의 `same_document_source_verified` 검토 기록이 있으면 대상 문서 자신의 표지가 revision을 결속하며(`targetIdentity.crRevisionBoundBy=own_cover_identity_review`), `same_document_metadata_discrepancy` 기록이나 검토 기록이 없는 행은 `source_CR_revision_not_bound_to_target`으로 pending에 남습니다.

문서번호가 Word header에 있는 양식은 전체 DOCX SHA와 `word/headerN.xml accepted paragraphs [S,E)`의 정확한 accepted 문단 인용을 검증합니다. `draftR2-…`, `_R2-…`, bare number 등 관찰된 표지 표기는 원래 문자열과 정확한 master 행·원본 ZIP member를 보존한 개별 metadata discrepancy로 판정합니다. 이 예외를 일반 문서번호 추출 정규식에 전파하지 않습니다.

표지에 다른 번호가 남아 있어도 해당 원문 행, 실제 CR의 명세·번호·지정 revision·release, 원본 own-document ZIP member와 master own 행이 함께 결속되는 경우에는 `own_cover_tdoc_label_discrepancy_bound_by_original_archive_master_and_exact_cr_identity` 검토 기록으로 문서 신원을 판정할 수 있습니다. 이 판정은 다른 표지 번호를 canonical alias로 바꾸는 작업과 구분합니다. 원래 번호·처분·인용은 보존합니다.

## 원문 변환과 근거 보존

native Word에서 별도의 accepted view를 만들면 `nativeAcceptedView`에 원본·산출물 SHA와 변환 검증 기록을 연결합니다. 이 기록은 실제 변경 수락, strict XML, export 후 다시 연 문서의 전체 rendered text 일치를 요구합니다. identity evidence의 DOCX SHA는 이 산출물과 같아야 합니다. 기존 derived view와의 차이는 별도로 보존하며, 새 변환본의 검증을 기존 view와의 전체 동일성 주장으로 대신하지 않습니다. 원래 DOC·ZIP과 변환 전 파생본은 복구 가능한 preimage 및 lineage로 유지합니다.

같은 Annex 행이 자기 표지의 판본 번호 오기를 명시적으로 설명한 경우에는 행에 한정된 `cover_revision_label_correction_explicit_in_same_annex_row` 검토 기록을 사용할 수 있습니다. 예를 들어 R2-162013의 원문은 올바른 rev4와 표지에 쓰인 rev3을 직접 구별합니다. 이 기록을 사용하는 단계에서는 다음 조건을 모두 검증해야 합니다.

- 해당 Annex 행의 정확한 오기 설명 문구
- 대상 문서 자체 번호가 적힌 표지의 rev3
- 원본 master 목록에서 대상 문서에 해당하는 행의 rev4
- 원본 ZIP·native DOC와 보존 DOCX의 SHA
- 독립 변환본과 보존본의 accepted body(변경 수락 후 본문) 일치

이 판정은 원문 바이트나 문서번호를 바꾸지 않으며 다른 행의 revision 차이에 적용되지 않습니다.

승인 CQ는 다음 경로를 사용합니다.

```cypher
MATCH (r:Resolution)-[:HAS_DISPOSITION]->
      (d:DecisionDisposition {dispositionCode:'agreed', evidenceStatus:'source_verified'})
      -[:DISPOSITION_TARGET]->(t:Tdoc)
RETURN r.resolutionId, t.tdocNumber, d.evidenceQuote, d.evidenceLocator
```

조건부·부분 수용과 pending은 별도 처분으로 조회합니다. `REFERENCES` 질의는 원문 참조를 계속 조회합니다. WG의 문서 승인과 발행 Spec의 실제 반영은 서로 다른 증거 단계이며, 후자는 실제 발행 본문 또는 명시적 반영 근거와 함께 해석합니다.

5 WG의 정규·증분 producer는 같은 공통 생성기를 호출합니다. 5 WG loader는 writable driver를 열기 전에 전체 원문 preflight를 수행하고, 공통 적재 함수도 독립적으로 재검증합니다. 재적재 대상에서 사라진 과거 assertion은 원문 기록을 유지하고 evidenceStatus를 pending으로 바꿉니다. 현재 원문 판독이 더 만들지 않는 DOC source event는 `--retire-absent-events`를 준 정합화에서만 은퇴시킵니다. 은퇴는 현행 세대 전체를 적재한 뒤에 수행하며, 대상 사건의 속성과 양방향 관계 전부를 `retired-event-preimage-*` 저널에 먼저 남깁니다. 대상 사건에 붙을 수 있는 것은 자신의 네 소유 관계, pending 상태의 과거 assertion, Resolution 채널의 후보 앵커뿐이고, 그 밖의 관계나 현행 assertion이 하나라도 있으면 transaction을 중단합니다. 은퇴 뒤에는 `common.resolution_vectors`의 벡터·후보 앵커 정합화를 이어서 실행합니다.

`reconcile_decision_dispositions.py --wg RANn --out PLAN.json`은 read-only transaction으로 Resolution, REFERENCES·ABOUT_TDOC 및 대상 존재 여부를 기록합니다. `--apply --plan PLAN.json --out RESULT.json`은 source/payload/preimage 해시를 재대조합니다. `--prepare-and-apply`는 현재 read-only plan을 먼저 영구 저장하고 같은 transaction fence를 거쳐 적용합니다. 복구 저널은 atomic replace와 fsync로 보존합니다. 새 DOC source event의 네 소유 관계(MADE_AT·RESOLUTION_BELONGS_TO·REFERENCES·ABOUT_TDOC)를 정확한 현행 source로 정합화한 뒤, 모든 qualified assertion의 속성·관계·역관계를 별도 transaction에서 적재하고 전체 readback을 대조합니다. 실제 endpoint 분모와 source/Phase1 SHA를 commit 전에 재검사하며 조건이 어긋나면 해당 transaction을 rollback합니다. 기존 기술 Resolution 내용·참조와 Tdoc status는 보존합니다. source event transaction 이후 qualified assertion transaction이 실패하면 저널의 awaiting_dispositions 상태와 재실행 복구 절차를 남깁니다.

판정 규칙의 회귀 검사에는 철회·승인, 구판 alias, 부분·조건부·미래형 표현과 문장 주어 혼동 반례가 포함됩니다. 실제 RAN1 #115·#124 등의 원문을 대조하는 검사는 해당 원문·파싱 결과·대상 목록과 CQ 입력을 로컬에 준비한 뒤 별도로 실행합니다. 소스 전용 배포의 `--release` 검사에는 이 원문 의존 검사가 포함되지 않습니다. 전체 CQ 실행 결과와 `cq_anchor_guard`의 식별자·스키마·집계 계약 검사 결과는 의미 검증 결과와 별도로 보고합니다.

coverage의 pendingCategories는 지원 문법의 관찰 결과입니다. `no_supported_disposition_predicate_in_decision_span`은 지원 술어가 없다는 뜻이고, `unresolved_explicit_looking_target_context`는 추가 판독이 필요한 명시형 문맥입니다. 둘을 처분이 실제로 없다는 동일 판정으로 합산하지 않습니다. 원문 인용 전체 검토, 대상 술어·주변 조건과 metadata 검토, 자동 전수 source 검증의 분모도 최종 검수 기록에서 각각 구분합니다.
