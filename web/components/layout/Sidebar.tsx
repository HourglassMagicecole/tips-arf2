'use client';

import { usePathname, useRouter } from 'next/navigation';
import {
  Database,
  TestTube2,
  Settings2,
  FlaskConical,
  BarChart3,
} from 'lucide-react';
import { useM1Store } from '@/lib/store/m1Store';
import { useM2Store } from '@/lib/store/m2Store';
import { useM3Store } from '@/lib/store/m3Store';
import { useScoringStore } from '@/lib/store/scoringStore';

const menuItems = [
  { label: '합성 데이터 생성', href: '/data-generation', icon: Database },
  { label: '테스트 자동화 프레임워크', href: '/test-evaluation', icon: TestTube2 },
  { label: 'LLM/RAG 최적화', href: '/optimization/llm', icon: Settings2 },
  // '실험 관리'(/experiments)는 숨김(09-05) — 실험은 M3 run의 FK용으로만 남아 M3 화면이 기본 실험을 자동으로 만든다.
  // 페이지·코드는 그대로라 주소로는 열린다
];

function resetStoreForPage(href: string) {
  switch (href) {
    case '/scoring':
      useScoringStore.getState().resetOnEntry();
      break;
    case '/data-generation':
      useM1Store.getState().resetOnEntry();
      break;
    case '/test-evaluation':
      useM1Store.getState().clearSelectedExperimentId();
      useM2Store.getState().resetOnEntry();
      break;
    case '/optimization/llm':
      useM3Store.getState().resetResults();
      break;
  }
}

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();

  const handleNavClick = (e: React.MouseEvent, href: string) => {
    e.preventDefault();
    resetStoreForPage(href);
    router.push(href);
  };

  return (
    <aside className="flex h-screen w-64 flex-col border-r bg-white">
      {/* 앱 제목 */}
      <div className="flex h-14 items-center border-b px-4">
        <span className="text-lg font-bold tracking-tight">Agent Reliability Framework</span>
      </div>

      {/* 네비게이션 메뉴 */}
      <nav className="flex-1 space-y-1 p-2">
        {menuItems.map((item) => {
          const isActive = pathname === item.href;
          const Icon = item.icon;

          return (
            <a
              key={item.href}
              href={item.href}
              onClick={(e) => handleNavClick(e, item.href)}
              className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-gray-100 text-gray-900'
                  : 'text-gray-600 hover:bg-gray-50 hover:text-gray-900'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
            </a>
          );
        })}
      </nav>
    </aside>
  );
}
