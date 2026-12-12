# RAN 회의 자료 수집

RAN1~5에서 필요한 자료에 따라 구축 경로를 고릅니다.

- 새 설치에서 고정 대표 자료를 확인하려면 [소량 구축 검증](../../../../../docs/common/process/internal_install_guide.md#smoke-phase-coverage)을 진행합니다.
- 기고문을 조회하려면 [제한 TDoc 구축](../../../../../docs/common/process/internal_install_guide.md#bounded-tdocs)을 선택합니다. 실제 회의 폴더 또는 시작·끝 회의 번호를 지정합니다. 번호 범위에는 bis·전자회의도 포함될 수 있으니 미리보기로 정확한 폴더를 확인하고 자료를 받기 전에 다운로드 목록을 점검합니다.
- 최종 회의록에서 결정을 조회하려면 별도의 [제한 회의록 구축](../../../../../docs/common/process/internal_install_guide.md#bounded-reports)을 사용합니다.

단계별 수집과 파일 검증은 SPECTRA 저장소 루트에서 [Phase 0 안내](../../../../../docs/tsg/build/phase-0/step_1_meetings.md)에 따라 진행합니다. 수집기는 선택 범위에 맞게 준비한 회의 목록을 읽습니다. 정형 파이프라인은 회의 자료를 `data/corpus/tsg/RAN/formal/meetings/{WG}/source/`에 저장합니다. 수집 결과를 확인하거나 이어서 받으려면 이 안내의 다운로드 스크립트와 검증 기록을 사용합니다.

수집 도구가 별도로 관리하는 `data/data_raw/`의 기존 자료는 [디렉토리 구조](../directory-structure.md)와 [운영 안내](../cleanup-guide.md)를 따릅니다.
