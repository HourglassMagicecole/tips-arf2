"use client";

import { useRef, useEffect, useState, useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { uploadSeedData } from "@/lib/api/m1";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";

const ACCEPTED_EXTENSIONS = ".txt,.pdf,.md,.json";

export function SeedDataUploader() {
  const mountedRef = useRef(true);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const uploadedFiles = useM1Store((s) => s.uploadedFiles);
  const addUploadedFile = useM1Store((s) => s.addUploadedFile);
  const removeUploadedFile = useM1Store((s) => s.removeUploadedFile);
  const toast = useToast();

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadSeedData(file),
    onSuccess: (result, file) => {
      if (!mountedRef.current) return;
      addUploadedFile({ name: file.name, s3_path: result.s3_path });
      toast.success(`${file.name} 업로드 성공`);
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "파일 업로드에 실패했습니다.");
    },
  });

  const handleFile = useCallback(
    (file: File) => {
      // 확장자 검증
      const ext = file.name.toLowerCase().split(".").pop();
      if (!ext || !["txt", "pdf", "md", "json"].includes(ext)) {
        toast.error("txt, pdf, md, json 파일만 업로드할 수 있습니다.");
        return;
      }

      // 중복 파일명 체크
      if (uploadedFiles.some((f) => f.name === file.name)) {
        toast.error(`이미 업로드된 파일입니다: ${file.name}`);
        return;
      }

      uploadMutation.mutate(file);
    },
    [uploadedFiles, uploadMutation, toast]
  );

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (files && files.length > 0) {
      Array.from(files).forEach((file) => handleFile(file));
    }
    // input 초기화 (동일 파일 재선택 가능)
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const files = e.dataTransfer.files;
    if (files && files.length > 0) {
      Array.from(files).forEach((file) => handleFile(file));
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>시드 데이터 업로드</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* 드래그앤드롭 영역 */}
        <div
          className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 transition-colors ${
            isDragging
              ? "border-blue-400 bg-blue-50"
              : "border-gray-300 bg-gray-50 hover:border-gray-400"
          }`}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
        >
          {uploadMutation.isPending ? (
            <LoadingSpinner size="sm" label="업로드 중..." />
          ) : (
            <>
              <p className="text-sm text-gray-600">
                파일을 드래그하거나 클릭하여 선택하세요
              </p>
              <p className="mt-1 text-xs text-gray-400">
                txt, pdf, md, json 파일만 지원
              </p>
            </>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_EXTENSIONS}
            multiple
            className="hidden"
            onChange={handleInputChange}
          />
        </div>

        {/* 업로드된 파일 목록 */}
        {uploadedFiles.length > 0 && (
          <div>
            <p className="mb-2 text-sm font-medium text-gray-700">
              업로드된 파일 ({uploadedFiles.length}건)
            </p>
            <ul className="space-y-1">
              {uploadedFiles.map((file, idx) => (
                <li
                  key={idx}
                  className="flex items-center gap-2 rounded bg-gray-100 px-3 py-2 text-sm"
                >
                  <span className="truncate">{file.name}</span>
                  <span className="ml-auto text-xs text-gray-400 truncate max-w-[200px]">
                    {file.s3_path}
                  </span>
                  <button
                    type="button"
                    className="ml-2 text-red-500 hover:text-red-700 text-xs"
                    onClick={() => removeUploadedFile(idx)}
                  >
                    삭제
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
