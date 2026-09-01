"use client";

/**
 * /optimization 하위 3개 화면의 공통 탭 바.
 * 페이지 자체는 각 경로에 그대로 두고 탭 이동만 담당한다.
 */

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { label: "기존 최적화 (RAGAS)", href: "/optimization" },
  { label: "LLM 트랙", href: "/optimization/llm" },
  { label: "RAG 트랙", href: "/optimization/rag" },
];

export default function OptimizationLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div>
      <nav className="flex gap-1 border-b border-gray-200 px-6 pt-4">
        {TABS.map((tab) => {
          const active = pathname === tab.href;
          return (
            <Link
              key={tab.href}
              href={tab.href}
              className={`rounded-t border border-b-0 px-4 py-2 text-sm ${
                active
                  ? "border-gray-200 bg-white font-medium text-blue-700"
                  : "border-transparent bg-gray-50 text-gray-600 hover:bg-gray-100"
              }`}
            >
              {tab.label}
            </Link>
          );
        })}
      </nav>
      {children}
    </div>
  );
}
