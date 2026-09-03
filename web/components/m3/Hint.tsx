/** ⓘ 툴팁 — 설명은 화면이 아니라 마우스를 올렸을 때 보인다 (브라우저 기본 title, 라이브러리 없음). */
export function Hint({ text, className = "" }: { text: string; className?: string }) {
  return (
    <span
      role="img"
      aria-label={text}
      title={text}
      className={`ml-1 inline-flex h-4 w-4 shrink-0 cursor-help select-none items-center justify-center rounded-full border border-gray-400 align-middle text-[10px] font-semibold leading-none text-gray-500 ${className}`}
    >
      i
    </span>
  );
}
