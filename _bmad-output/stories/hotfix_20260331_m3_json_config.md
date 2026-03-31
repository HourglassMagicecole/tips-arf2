# Hotfix: M3 파이프라인 노드 설정 JSON 파일 업로드

## 개요
M3 최적화 페이지에서 파이프라인 노드/모듈/파라미터 설정을 JSON 파일로 업로드할 수 있도록 한다.
M1 성능 평가의 JSON 설정 업로드 패턴(`web/components/m1/PerfEvaluationTab.tsx` lines 319-372)을 따른다.

## 변경 범위
- **Frontend only** (NextJS web app) — 백엔드 변경 없음
- JSON 파싱 후 Zustand store에 직접 반영 (기존 API 불필요)

## AC (Acceptance Criteria)

### AC-1: JSON 파일 업로드 버튼
- 파이프라인 노드 설정 섹션(`PipelineConfigForm` 위 또는 근처)에 "JSON 설정 업로드" 버튼 추가
- hidden file input (`accept=".json"`) + Button 클릭 트리거 (M1 패턴)
- 최적화 진행 중(`isOptimizing`)이면 버튼 비활성화

### AC-2: JSON 파싱 및 store 반영
- JSON 파일 구조:
```json
{
  "nodes": {
    "retrieval": {
      "modules": [
        {"module_type": "bm25", "parameters": {"top_k": "5, 10"}},
        {"module_type": "vectordb", "parameters": {"top_k": "5"}}
      ]
    },
    "prompt_maker": {
      "modules": [
        {"module_type": "fstring", "parameters": {}}
      ]
    }
  },
  "metrics": ["faithfulness", "answer_relevancy", "context_precision", "context_recall"],
  "objectiveMetrics": ["faithfulness"]
}
```
- `nodes`: `Record<string, { modules: ModuleSelection[] }>` 형태 → `store.setNodeSelections()`
- `metrics` (optional): string[] → `store.setSelectedMetrics()`
- `objectiveMetrics` (optional): string[] | null → `store.setObjectiveMetrics()`
- registry에 없는 node_type이나 module_type은 경고 표시 (console.warn)
- JSON 파싱 실패 시 alert 표시

### AC-3: 예시 JSON 파일
- `seed-data/m3-pipeline-config.json` 예시 파일 생성
- 기본 3노드(retrieval, prompt_maker, generator) 설정 포함

## 참조 파일
- M1 패턴: `web/components/m1/PerfEvaluationTab.tsx` (lines 319-372, 494-508)
- M3 페이지: `web/app/optimization/page.tsx`
- M3 store: `web/lib/store/m3Store.ts`
- M3 타입: `web/lib/types/m3.ts`
- M3 PipelineConfigForm: `web/components/m3/PipelineConfigForm.tsx`
- M3 registry: `modules/m3/pipeline_registry.py` (유효한 node/module 목록)

## Dev Agent Record

### Implementation Plan
- M1 PerfEvaluationTab.tsx의 JSON 업로드 패턴(useRef + hidden input + FileReader + JSON.parse)을 M3 optimization/page.tsx에 적용
- 파이프라인 노드 설정 섹션 헤더 옆에 "JSON 설정 업로드" 버튼 배치
- registry 데이터로 node_type/module_type 유효성 검증 (console.warn)
- seed-data/m3-pipeline-config.json 예시 파일 생성

### Completion Notes
- [x] AC-1: JSON 설정 업로드 버튼 추가 (PipelineConfigForm 위, hidden input + button click trigger, isOptimizing 시 disabled)
- [x] AC-2: JSON 파싱 → store.setNodeSelections / setSelectedMetrics / setObjectiveMetrics 반영, 유효하지 않은 node/module console.warn, 파싱 실패 시 alert
- [x] AC-3: seed-data/m3-pipeline-config.json 예시 파일 생성 (retrieval, prompt_maker, generator 3노드)
- TypeScript 타입 체크 통과 (에러 0건)
- ESLint 에러 0건 (기존 warning 4건은 이전 코드에서 유래)
- 기존 테스트 regression 없음 (fe-5.1: 변경 전후 동일하게 48 passed / 5 failed)

### Debug Log
없음

### File List
- `web/app/optimization/page.tsx` (수정) — useRef, handleJsonUpload 핸들러, JSON 업로드 버튼 + hidden input 추가
- `seed-data/m3-pipeline-config.json` (신규) — M3 파이프라인 설정 예시 JSON

### Change Log
- 2026-03-31: M3 최적화 페이지 JSON 설정 업로드 기능 추가 (Hotfix)

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-03-31 11:04
- Approved


### HOTFIX_IMPL — 2026-03-31 09:37
- 구현 완료. TS 타입체크 0 에러, ESLint 0 에러, 기존 테스트 regression 없음.


### BUG_TRIAGE — 2026-03-31 09:31
- P1 분류, Lightweight 경로 선택. M3 JSON config upload.
