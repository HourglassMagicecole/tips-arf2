# 설계 — M1 축별 확정 풀을 M2 데이터셋으로 바로 보내기

2026-09-07. 사용자 질문: "시나리오 축별로 확정된 걸 바로 M2로 전달할 수 있을까? 지금은 CSV로 내려받아 올리도록만 되어 있는데." `PLAN_m1-m2-link.md` §10이 미뤄 둔 "M1이 M2 업로드 API를 직접 부르는 것은 나중에 버튼 하나"를 그 버튼 하나로 만든다.

## 왜
- 통합 테스트 절차(`HANDOFF_integration-test-m1-m2-m3.md` §1·§2)가 축마다 "내려받기 → M2 화면에서 축 고르고 올리기"를 5번 반복한다. 파일을 거칠 이유가 없다.
- M1 CSV 9열이 M2 파서 필수 3열을 포함하고 열 이름이 1:1 같다. 접점은 이미 CSV 규약으로 맞춰져 있다.

## 결정 (사용자와 하나씩 정함)
1. **축 하나씩 보낸다.** PoolPanel에서 고른 축이 대상. 5축 일괄은 안 한다(부분 성공 처리만 늘어난다).
2. **이름·버전은 입력 두 칸.** 기본값 `<템플릿 agent_type>-<축>` / `v1`, 사용자가 고칠 수 있다. 겹치면 M2 오류 문구(`KOLAS_DATASET_DUPLICATE`)를 그대로 보인다. M2 등록 화면과 같은 규칙.
3. **초안(draft)까지만.** 확정·측정은 M2 화면의 "측정 시작"이 지금처럼 한다.
4. **건수 규칙은 내려받기와 같다.** 10건 미만이어도 보낸다. PASS 합계 0이면 버튼 비활성.
5. **백엔드는 손대지 않는다.** 화면이 기존 두 API를 이어 부른다: `GET /m1/templates/{id}/pool/download?axis=&fmt=csv` → 받은 글자를 `File`로 싸서 `POST /kolas/datasets`(form: name, version, file, category=축). 파서·축 대조·중복 검사·오류 문구를 M2 것 그대로 쓴다.
   - 버린 안: `POST /m1/.../pool/transfer` 서버 경로. 한 번에 끝나지만 M1 API가 M2 서비스를 import하고 라우트·스키마·pytest가 새로 생긴다.

## 화면 (PoolPanel)
- "CSV · MD" 링크 옆에 `이름` `버전` 입력과 **M2로 보내기** 버튼. 템플릿 이름은 RoundPanel이 가진 목록에서 `agent_type`을 prop(`templateName`)으로 내려준다.
- 보내는 중엔 버튼 비활성. 결과는 버튼 아래 한 줄:
  - 성공: `M2 데이터셋 <이름> <버전> 등록 (<n>건, 초안)` — n은 M2 응답 `scenario_count`.
  - 실패: `ApiError.message` 그대로.
- 성공 뒤 `["kolas-datasets"]` 쿼리를 무효화해 M2 화면이 새로 읽게 한다(M2 목록 쿼리 키를 그대로 쓴다. 다르면 그 키로).

## 검사
- `web/__tests__/components/PoolPanel.test.tsx`에 케이스 1개: `fetch`(CSV)와 `importDataset`을 흉내 내고, 버튼을 누르면 `importDataset(name, version, File, 축)`이 기본 이름·버전·고른 축으로 불리는지, 성공 문구가 뜨는지.
- 실행: `docker compose exec -T web npx vitest run __tests__/components/PoolPanel.test.tsx`, `npx eslint web/components/m1/PoolPanel.tsx`. prettier는 쓰지 않는다(인계 메모).

## 안 하는 것
- M1 `source_document`/`source_locator` 300자 vs M2 200자 — 지금 CSV 업로드와 같은 조건. 실제로 잘리는 값이 나오면 그때 M2 열을 늘린다.
- M2 데이터셋에 `template_id`·회차 참조 칸을 두는 것. 증적은 지금처럼 M1 회차 화면·CSV로 남는다.
