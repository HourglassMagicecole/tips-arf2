# 7단계 — 축별 100건 확정·내려받기 (설계 + 구현 계획)

2026-09-04. §13 7단계. 풀에서 축별 100건 CSV·MD를 내려받는다. 사용자 결정: **풀 = 지금 프로필 해시 4종과 같은 회차의 전문가 PASS 항목**(옵션 1).

## 결정
- 풀 기준은 회차 `profile_hashes` == 템플릿 현재 해시(4종 모두). 파일을 고치면 풀이 비고 다시 쌓인다. **다음 회차 배분(`prepare`)도 같은 기준**으로 PASS를 센다. 중복 질의·쓴 조문 검사는 지금처럼 모든 회차를 본다.
- 부족해도 내려받을 수 있다(7단계 목적: M2에 올려 같은 경로로 측정되는지 미리 확인). 화면에 `N/100`, 다 차면 "확정 가능".
- 뽑는 규칙: 단위마다 목표 건수까지, 회차 만든 순 → seq 순. 같은 풀이면 같은 파일.
- 시나리오 번호는 `S-<축코드>-001`부터 다시 붙인다(축코드 = 회차 ID와 같은 `_axis_code`). 원 회차 번호는 CSV에 안 남긴다.
- CSV 열·MD 파생은 회차 내려받기와 같은 코드. 파일명 `scenarios_<축>100.csv|md`.
- 서버에 저장하지 않는다. 어느 파일로 M2를 돌렸는지는 M2 업로드의 파일 해시로 남는다.

## 백엔드
- `RoundService._passed_and_queries(template_id, axis, current_hashes: dict | None)` — `current_hashes`를 주면 PASS는 해시가 같은 회차만 센다. `prepare`가 `files`의 해시를 넘긴다.
- `RoundService.pool_status(template_id, axis) -> PoolStatus` — `{axis, targets, passed, units:[{unit,target,passed}], total_passed, total_target, complete}`.
- `RoundService.pool_rows(template_id, axis) -> list[dict]` — 위 규칙으로 뽑아 `CSV_FIELDS` 행(scenario_id 재부여, assertions는 JSON 문자열).
- API `GET /templates/{id}/pool?axis=` → `APIResponse[PoolStatus]`, `GET /templates/{id}/pool/download?axis=&fmt=csv|md` → 파일.
- 스키마 `PoolUnit`, `PoolStatus` (modules/m1/schemas.py).

## 화면
- `web/components/m1/PoolPanel.tsx` — props `{templateId, axes}`. 축 select, 단위별 표(단위·목표·PASS, 부족은 붉게), 합계 `N/100`, "확정 가능" 배지, CSV·MD 링크. `RoundPanel` CardContent 맨 아래에 붙인다.
- api: `getPool(templateId, axis)`, `poolDownloadUrl(templateId, axis, fmt)`. types: `PoolStatus`.

## 테스트
- 서비스: 해시가 다른 회차의 PASS는 풀·배분에서 빠진다; `pool_rows`가 단위별 목표까지만, 번호 재부여, 오래된 회차 먼저.
- API: pool 상태·다운로드(csv 헤더·md) 200, 모르는 축 400.
- 화면: 표·합계·링크 렌더, 부족 단위 표시.

## 순서
1. 서비스 + 스키마 + 테스트 → 커밋
2. API + 테스트 → 커밋
3. 화면 + 테스트 → 커밋
4. 실측(브라우저는 사용자), 인계 갱신
