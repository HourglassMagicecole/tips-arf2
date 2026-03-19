"use client";

import { useRef, useEffect, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { listTemplates, generateTestCases } from "@/lib/api/m1";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";

const DOMAIN_OPTIONS = ["", "금융", "의료", "교육", "기술", "심리", "기타"];

export function GenerationForm() {
  const mountedRef = useRef(true);
  const toast = useToast();

  const selectedExperimentId = useM1Store((s) => s.selectedExperimentId);
  const uploadedFiles = useM1Store((s) => s.uploadedFiles);
  const suiteName = useM1Store((s) => s.suiteName);
  const setSuiteName = useM1Store((s) => s.setSuiteName);
  const setGenerationResult = useM1Store((s) => s.setGenerationResult);
  const generationMetrics = useM1Store((s) => s.generationMetrics);

  // 폼 상태
  const [templateId, setTemplateId] = useState("");
  const [domainCategory, setDomainCategory] = useState("");
  const [domainDescription, setDomainDescription] = useState("");
  const [language, setLanguage] = useState("ko");
  const [seedDataPath, setSeedDataPath] = useState("");
  const [difficultyEasy, setDifficultyEasy] = useState(34);
  const [difficultyMedium, setDifficultyMedium] = useState(33);
  const [difficultyHard, setDifficultyHard] = useState(33);
  const [numQuestions, setNumQuestions] = useState(10);

  // React 18 batching 호환: 최신 값을 ref로 유지
  const formRef = useRef({
    templateId,
    domainCategory,
    domainDescription,
    language,
    seedDataPath,
    difficultyEasy,
    difficultyMedium,
    difficultyHard,
    numQuestions,
  });

  useEffect(() => {
    formRef.current = {
      templateId,
      domainCategory,
      domainDescription,
      language,
      seedDataPath,
      difficultyEasy,
      difficultyMedium,
      difficultyHard,
      numQuestions,
    };
  });

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const { data: templates } = useQuery({
    queryKey: ["templates"],
    queryFn: () => listTemplates(),
  });

  const generateMutation = useMutation({
    mutationFn: () => {
      const f = formRef.current;
      return generateTestCases({
        template_id: f.templateId,
        num_questions: f.numQuestions,
        seed_data_path: f.seedDataPath,
        domain: f.domainCategory || undefined,
        domain_description: f.domainDescription || undefined,
        language: f.language || undefined,
        difficulty_distribution: {
          easy: f.difficultyEasy / 100,
          medium: f.difficultyMedium / 100,
          hard: f.difficultyHard / 100,
        },
      });
    },
    onSuccess: (result) => {
      if (!mountedRef.current) return;
      setGenerationResult(result, seedDataPath);
      toast.success("테스트케이스가 생성되었습니다.");
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "테스트케이스 생성에 실패했습니다.");
    },
  });

  const difficultySum = difficultyEasy + difficultyMedium + difficultyHard;
  const isDifficultyValid = Math.abs(difficultySum / 100 - 1.0) < 0.01;

  const handleGenerate = () => {
    generateMutation.mutate();
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>데이터 생성</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* TestSuite 이름 */}
        <div>
          <label
            htmlFor="suite-name-input"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            TestSuite 이름
          </label>
          <Input
            id="suite-name-input"
            placeholder="TestSuite 이름 (필수)"
            value={suiteName}
            onChange={(e) => setSuiteName(e.target.value)}
            disabled={generateMutation.isPending}
          />
        </div>

        {/* Agent 유형 (템플릿) 선택 */}
        <div>
          <label
            htmlFor="template-select"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            Agent 유형
          </label>
          <select
            id="template-select"
            className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            value={templateId}
            onChange={(e) => setTemplateId(e.target.value)}
            disabled={generateMutation.isPending}
          >
            <option value="">템플릿을 선택하세요</option>
            {templates?.map((t) => (
              <option key={t.id} value={t.id}>
                {t.agent_type}
              </option>
            ))}
          </select>
        </div>

        {/* 도메인 카테고리 */}
        <div>
          <label
            htmlFor="domain-category-select"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            도메인 카테고리
          </label>
          <select
            id="domain-category-select"
            className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            value={domainCategory}
            onChange={(e) => setDomainCategory(e.target.value)}
            disabled={generateMutation.isPending}
          >
            {DOMAIN_OPTIONS.map((option) => (
              <option key={option || "empty"} value={option}>
                {option || "도메인 카테고리 선택 (선택)"}
              </option>
            ))}
          </select>
        </div>

        {/* 도메인 설명 */}
        <div>
          <label
            htmlFor="domain-description-input"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            도메인 설명
          </label>
          <textarea
            id="domain-description-input"
            className="min-h-24 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            placeholder="도메인에 대한 상세 설명을 입력하세요 (선택)"
            value={domainDescription}
            onChange={(e) => setDomainDescription(e.target.value)}
            disabled={generateMutation.isPending}
          />
        </div>

        {/* 언어 */}
        <div>
          <label
            htmlFor="language-input"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            언어
          </label>
          <Input
            id="language-input"
            placeholder="언어"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            disabled={generateMutation.isPending}
          />
        </div>

        {/* 시드 데이터 선택 */}
        <div>
          <label
            htmlFor="seed-data-select"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            시드 데이터
          </label>
          <select
            id="seed-data-select"
            className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            value={seedDataPath}
            onChange={(e) => setSeedDataPath(e.target.value)}
            disabled={generateMutation.isPending}
          >
            <option value="">시드 데이터를 선택하세요 (선택)</option>
            {uploadedFiles.map((f, idx) => (
              <option key={idx} value={f.s3_path}>
                {f.name}
              </option>
            ))}
          </select>
        </div>

        {/* 난이도 분포 슬라이더 */}
        <div>
          <p className="mb-2 text-sm font-medium text-gray-700">난이도 분포</p>
          <div className="space-y-2">
            <div className="flex items-center gap-3">
              <span className="w-16 text-sm">Easy</span>
              <input
                type="range"
                min={0}
                max={100}
                value={difficultyEasy}
                onChange={(e) => setDifficultyEasy(Number(e.target.value))}
                className="flex-1"
                disabled={generateMutation.isPending}
              />
              <span className="w-12 text-right text-sm">{difficultyEasy}%</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="w-16 text-sm">Medium</span>
              <input
                type="range"
                min={0}
                max={100}
                value={difficultyMedium}
                onChange={(e) => setDifficultyMedium(Number(e.target.value))}
                className="flex-1"
                disabled={generateMutation.isPending}
              />
              <span className="w-12 text-right text-sm">{difficultyMedium}%</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="w-16 text-sm">Hard</span>
              <input
                type="range"
                min={0}
                max={100}
                value={difficultyHard}
                onChange={(e) => setDifficultyHard(Number(e.target.value))}
                className="flex-1"
                disabled={generateMutation.isPending}
              />
              <span className="w-12 text-right text-sm">{difficultyHard}%</span>
            </div>
          </div>
          <p
            className={`mt-1 text-sm ${
              isDifficultyValid ? "text-green-600" : "text-red-600"
            }`}
          >
            합계: {difficultySum}%{" "}
            {!isDifficultyValid && "- 난이도 합계가 100%여야 합니다"}
          </p>
        </div>

        {/* 질문 수 */}
        <div>
          <label
            htmlFor="num-questions-input"
            className="mb-1 block text-sm font-medium text-gray-700"
          >
            질문 수
          </label>
          <Input
            id="num-questions-input"
            type="number"
            min={1}
            max={1000}
            placeholder="질문 수 (1~1000)"
            value={numQuestions}
            onChange={(e) => setNumQuestions(Number(e.target.value))}
            disabled={generateMutation.isPending}
          />
        </div>

        {/* 생성 버튼 */}
        <Button
          onClick={handleGenerate}
          disabled={!isDifficultyValid || generateMutation.isPending || !templateId || !suiteName.trim() || !seedDataPath}
          className="w-full"
        >
          {generateMutation.isPending ? (
            <>
              <LoadingSpinner size="sm" />
              <span className="ml-2">생성 중...</span>
            </>
          ) : (
            "생성"
          )}
        </Button>

        {/* 생성 성능 지표 */}
        {generationMetrics && (
          <div className="rounded-lg border border-gray-200 bg-gray-50 p-4">
            <h4 className="mb-3 text-sm font-medium text-gray-700">생성 결과</h4>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <span className="text-gray-500">생성 건수</span>
                <p className="font-medium">{generationMetrics.total_generated}건</p>
              </div>
              <div>
                <span className="text-gray-500">시스템 처리 시간</span>
                <p className="font-medium">{(generationMetrics.generation_time_seconds * 1000).toFixed(0)}ms</p>
              </div>
              {generationMetrics.llm_time_seconds != null && (
                <div>
                  <span className="text-gray-500">LLM 호출 시간</span>
                  <p className="font-medium">{(generationMetrics.llm_time_seconds * 1000).toFixed(0)}ms</p>
                </div>
              )}
              {generationMetrics.estimated_cost_usd != null && (
                <div>
                  <span className="text-gray-500">추정 비용</span>
                  <p className="font-medium">${generationMetrics.estimated_cost_usd.toFixed(4)}</p>
                </div>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
