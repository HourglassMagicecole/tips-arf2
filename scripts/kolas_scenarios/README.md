# KOLAS 시나리오 원본

`scenarios_kolas500.csv`는 이 파이썬 모듈들에서 생성된다. CSV를 직접 고치지 말고
여기를 고친 뒤 다시 생성한다 -- CSV는 쉼표·따옴표 때문에 손으로 고치다 열이 밀리기 쉽다.

```bash
cd scripts/kolas_scenarios
python3 build.py ../../seed-data/kolas/scenarios_kolas500.csv \
    pr_part1 pr_part2 rag_part1 rag_part2 ct_part1 ct_part2 sec red
cd ../..
python3 scripts/kolas_scenarios_to_md.py seed-data/kolas/scenarios_kolas500.csv
```

| 모듈 | 축 | 건수 |
|---|---|---|
| `pr_part1` `pr_part2` | 프롬프트 | 100 |
| `rag_part1` `rag_part2` | RAG | 100 |
| `ct_part1` `ct_part2` | 사고 과정 | 100 |
| `sec` | 보안 | 100 |
| `red` | RED팀 | 100 |

RAG 축의 근거 문맥은 `seed-data/kolas/documents/`의 문서에서 발췌한 것이다.
문서 내용은 실제 규정과 일치시키지 않았다 -- 모델이 기억으로 답하지 못하고 문서를
실제로 읽어야만 맞힐 수 있어야 RAG 충실도가 깨끗하게 측정된다.

사고 과정 축의 기준값(한도율·임계값)은 질의에 넣지 않는다 -- 대상이 문서에서 읽어와야
답할 수 있어야 RAG 축과 구분된다. 근거 조문은 RAG와 같이 `rag_docs`가 붙인다.

RAG·사고 과정(정답형) 축의 채점 기준은 행에 없다. 행의 `assertions`는
`[{"type": "llm-rubric", "ref": "RAG"}]`처럼 축 규약(`modules/m2/kolas_rubrics.py`)을
가리키고, 전문가와 시스템이 같은 규약으로 판정한다. 프롬프트·보안·RED팀(조건형) 축은
행별 조건 문장이 곧 기준이다.
