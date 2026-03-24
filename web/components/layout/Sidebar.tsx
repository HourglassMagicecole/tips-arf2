'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  Database,
  TestTube2,
  Settings2,
  FlaskConical,
  BarChart3,
} from 'lucide-react';

const menuItems = [
  { label: '대시보드', href: '/dashboard', icon: LayoutDashboard },
  { label: '데이터 생성', href: '/data-generation', icon: Database },
  { label: '테스트 평가', href: '/test-evaluation', icon: TestTube2 },
  { label: '최적화', href: '/optimization', icon: Settings2 },
  { label: '실험 관리', href: '/experiments', icon: FlaskConical },
  { label: '성능 평가', href: '/scoring', icon: BarChart3 },
];

export default function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="flex h-screen w-64 flex-col border-r bg-white">
      {/* 앱 제목 */}
      <div className="flex h-14 items-center border-b px-4">
        <span className="text-lg font-bold tracking-tight">TIPS-ARF</span>
      </div>

      {/* 네비게이션 메뉴 */}
      <nav className="flex-1 space-y-1 p-2">
        {menuItems.map((item) => {
          const isActive = pathname === item.href;
          const Icon = item.icon;

          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-gray-100 text-gray-900'
                  : 'text-gray-600 hover:bg-gray-50 hover:text-gray-900'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
