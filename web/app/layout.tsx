import type { Metadata } from 'next';
import { Geist, Geist_Mono } from 'next/font/google';
import './globals.css';
import Sidebar from '@/components/layout/Sidebar';
import Breadcrumb from '@/components/layout/Breadcrumb';
import QueryProvider from '@/components/providers/QueryProvider';
import { ToastProvider } from '@/components/common/ToastProvider';

const geistSans = Geist({
  variable: '--font-geist-sans',
  subsets: ['latin'],
});

const geistMono = Geist_Mono({
  variable: '--font-geist-mono',
  subsets: ['latin'],
});

export const metadata: Metadata = {
  title: 'Agent Reliability Framework',
  description: 'AI Agent 신뢰성 평가 및 최적화 플랫폼',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko">
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased`}
      >
        <QueryProvider>
          <div className="flex h-screen">
            <div data-testid="sidebar">
              <Sidebar />
            </div>
            <div
              data-testid="main-content"
              className="flex-1 overflow-auto bg-gray-50 p-6"
            >
              <Breadcrumb />
              {children}
            </div>
          </div>
          <ToastProvider />
        </QueryProvider>
      </body>
    </html>
  );
}
