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
  dashboard: '대시보드',
  'data-generation': '데이터 생성',
  'test-evaluation': '테스트 평가',
  optimization: '최적화',
  experiments: '실험 관리',
};

export default function Breadcrumb() {
  const pathname = usePathname();
  const segments = pathname.split('/').filter(Boolean);
  // dashboard는 홈과 동일하므로 breadcrumb 세그먼트에서 제외
  const displaySegments = segments.filter((s) => s !== 'dashboard');

  return (
    <BreadcrumbRoot className="mb-4">
      <BreadcrumbList>
        {/* 홈 링크 */}
        <BreadcrumbItem>
          <BreadcrumbLink render={<Link href="/dashboard" />}>
            홈
          </BreadcrumbLink>
        </BreadcrumbItem>

        {displaySegments.map((segment, index) => {
          const href =
            '/' + displaySegments.slice(0, index + 1).join('/');
          const label = labelMap[segment] || segment;
          const isLast = index === displaySegments.length - 1;

          return (
            <span key={href} className="contents">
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
