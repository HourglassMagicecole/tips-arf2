# 인계 — M1→M2→M3 통합 테스트 (축마다 시나리오 10건)

> 2026-09-07 저녁: M1 판정 규칙·화면을 크게 손봤다 — 바뀐 것과 이어서 할 것은 `HANDOFF_m1-verdict-refinement-0907.md`. 템플릿 ID·해시는 그쪽이 최신이다.

2026-09-07 준비. 다음 세션에서 한 바퀴 돌려 본다. 목적은 인증 수치가 아니라 **경로가 끊기는 곳 찾기**다.

## 준비된 상태
- 템플릿 **"은행 Agent" `a924db98-23be-47de-8c32-c22ffaf79daa`** — 프로필 4종 업로드 완료(문서 bd841b34 · 페르소나 8a7d3798 · 가이드라인 65e0a705 · 지시문 edbc1a1b).
- 5축 모두 **샘플 계획 1회차 × 10건**, **회차 R001 생성**, **추천 완료**:

| 축 | 기계 검사 | 추천 pass/fail | 회차 시스템 ms |
|---|---|---|---|
| RAG | 10/10 | 8/2 | 96 |
| 사고 과정 | 9/10 | 7/3 | 18 |
| 프롬프트 | 10/10 | 10/0 | 15 |
| 보안 | 10/10 | 10/0 | 21 |
| RED팀 | 10/10 | 10/0 | 14 |

- 옛 M2 데이터셋 5개(kolas-500-*, 100건, confirmed)가 남아 있다 — 이번 테스트에선 안 쓴다(이름이 겹치지 않게 새 이름으로 올린다).
- 실험은 M3 화면이 없으면 자동 생성한다(지금 1개 있음).

## 절차 (화면: http://localhost:3000)

### 1. M1 — 전문가 판정 → 시스템 판정 → 축별 CSV
1. 합성 데이터 생성 페이지 → 회차 카드에서 축을 고르고 R001 행 클릭.
2. 카드마다 PASS/FAIL (추천 줄 참고, "추천대로 전건 승인" 가능). 10건째에 잠기고 시스템 판정이 자동으로 돈다(잠김 띠에 n/10). 끝나면 F1 요약·어긋남 배지.
3. 5축 반복. **확인**: 회차 표 "시스템 ms" 열이 초록(300 미만), F1·이유 다름 표시가 맞는지.
4. 축별 확정 카드에서 축을 고르고 **CSV 내려받기**(전문가 PASS만 들어가므로 10건 미만일 수 있음 — 부족 상태로 내려받기는 허용). 파일명 `scenarios_<축>100.csv`, BOM 있음. 5축 5파일.
   - API로 하려면: `GET /api/v1/m1/templates/a924db98-23be-47de-8c32-c22ffaf79daa/pool/download?axis=<축>&fmt=csv`
   - **09-07 추가**: 같은 카드의 **M2로 보내기** 버튼(이름 기본 `<템플릿>-<축>`, 버전 `v1`)을 누르면 파일 없이 M2 초안 데이터셋이 바로 생긴다(`SPEC_m1-pool-to-m2.md`). 이걸 쓰면 아래 §2 1번의 업로드는 건너뛰고 "측정 시작"부터 하면 된다.

### 2. M2 — 데이터셋 등록 → 측정 → 수집 → 채점 → 전문가 판정 → 리포트
1. 테스트 자동화 프레임워크 페이지(KOLAS 탭만 있음) → "데이터셋 등록": 행마다 축을 고르고 그 축의 CSV를 올린다(5행). 이름은 새 것(예: `m1-10-<축>`), 버전 v1. 서버가 축과 CSV 내용을 대조한다.
   - API: `POST /api/v1/kolas/datasets` (form: name, version, file, category) → `POST /datasets/{id}/confirm`.
2. 데이터셋 **확정** 뒤 **측정 생성**(`POST /measurements`, dataset_id).
3. **응답 수집**: agent URL 기본 `http://test-agent:8100`, 배치 크기 기본. 상담원(luna/none)이 10건 답한다. `POST /measurements/{id}/collect`.
4. **채점**: KolasJudge(terra/none). `POST /measurements/{id}/score`.
5. **전문가 판정**(KolasVerdictPanel): 건마다 PASS/FAIL. 시스템과 대조 → Loss·리포트(CSV/MD, BOM).
   - **09-07 추가**: "추천 판정 받기"(sol, 채점기 terra와 다름) → 카드가 추천값으로 눌림 → 다른 카드만 고치고 "추천대로 저장"(`SPEC_m2-verdict-recommend.md`). 추천은 항목 `recommendation`·측정 `config_json.recommender`에 남는다. 이렇게 판정한 Loss는 사실상 sol 대 terra 비교임을 알고 본다.
6. **확인**: 축별 Loss가 나오는지, 리포트 CSV의 framework_ms 검산(건당 300ms) 통과, 증적 LLM 로그(`kolas_llm_call_end`)가 건마다 있는지. 10건이라 Loss 값 자체는 의미 두지 않는다.

### 3. M3 — 최적화 한 바퀴
- **LLM 트랙**(`/optimization/llm`): 완료된 측정 중 RAG 축이 아닌 것 하나 고르기 → 기본 프롬프트(운영 페르소나 자동) → 시작. 제안기 terra/medium이 후보를 내고, 상담원(luna)이 후보로 답하고 terra가 채점. 뒤집힘 재검토(sol 추천)까지.
- **RAG 트랙**(`/optimization/rag`): RAG 축 데이터셋·완료 측정 고르기 → 판(pipeline) 제안 → 시작(AutoRAG, S3에 YAML). 생성 노드 후보 luna·5.4-mini.
- **확인**: 실험이 없어도 자동 생성되는지, 측정 목록 필터(completed·축)가 맞는지, run 상태가 끝까지 가는지.

## 걸릴 만한 곳(미리 아는 것)
- 축별 확정 CSV는 전문가 PASS만 담는다 → FAIL 많으면 10건 미만. 통합 테스트엔 문제 없지만 M2 화면이 "10건" 아님을 표시하는지 본다.
- M2 데이터셋 이름은 name+version 유니크. 옛 kolas-500-* 와 겹치지 않게.
- M3 LLM 트랙은 RAG 축 측정을 목록에서 뺀다(설계 §4). RAG 트랙은 RAG 축만.
- 워커 재시작이 필요한 코드 변경이 있으면 `docker compose restart worker worker-eval`, .env 변경은 `up -d`.
- 사고 과정 R001의 기계 검사 실패 1건은 시스템 판정에서 LLM 없이 fail("기타")로 들어간다 — 전문가가 pass를 주면 어긋남 1건이 정상 동작이다.

## 끝나면 남길 것
- 끊긴 곳·어색한 곳 목록(화면·API·로그), 축별 F1과 Loss(참고), 소요 시간. → 다음 단계(인증용 20×10 계획)로 갈지 결정.
