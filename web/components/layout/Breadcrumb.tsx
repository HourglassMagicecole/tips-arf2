'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Breadcrumb as BreadcrumbRoot,
  BreadcrumbList,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb';

/** URL pathname 세그먼트 → 한글 라벨 매핑 */
const labelMap: Record<string, string> = {
  scoring: '성능 평가',
  'data-generation': '합성 데이터 생성',
  'test-evaluation': '테스트 자동화 프레임워크',
  optimization: 'LLM/RAG 최적화',
  experiments: '실험 관리',
};

export default function Breadcrumb() {
  const pathname = usePathname();
  const segments = pathname.split('/').filter(Boolean);
  // scoring은 홈과 동일하므로 breadcrumb 세그먼트에서 제외
  const displaySegments = segments.filter((s) => s !== 'scoring');

  return (
    <BreadcrumbRoot className="mb-4">
      <BreadcrumbList>
        {/* 홈 링크 */}
        <BreadcrumbItem>
          <BreadcrumbLink render={<Link href="/scoring" />}>
            홈
          </BreadcrumbLink>
        </BreadcrumbItem>

        {displaySegments.map((segment, index) => {
          const rawHref =
            '/' + displaySegments.slice(0, index + 1).join('/');
          // /optimization은 구 RAGAS 화면(탭에서 숨김, 2026-09-03) — 중간 조각 링크는 LLM 트랙으로 보낸다
          const href = rawHref === '/optimization' ? '/optimization/llm' : rawHref;
          const label = labelMap[segment] || segment;
          const isLast = index === displaySegments.length - 1;

          return (
            <span key={rawHref} className="contents">
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                {isLast ? (
                  <BreadcrumbPage>{label}</BreadcrumbPage>
                ) : (
                  <BreadcrumbLink render={<Link href={href} />}>
                    {label}
                  </BreadcrumbLink>
                )}
              </BreadcrumbItem>
            </span>
          );
        })}
      </BreadcrumbList>
    </BreadcrumbRoot>
  );
}
