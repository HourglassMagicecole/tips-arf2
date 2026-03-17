"use client";

import { useState, useRef, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  listTemplates,
  createTemplate,
  updateTemplate,
  deleteTemplate,
} from "@/lib/api/m1";
import type { Template } from "@/lib/types/m1";
import { useToast } from "@/lib/hooks/useToast";
import { DataTable } from "@/components/common/DataTable";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/utils/formatters";

export function TemplateManager() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState<Template | null>(null);
  const [deletingTemplateId, setDeletingTemplateId] = useState<string | null>(
    null
  );

  // 폼 상태
  const [formName, setFormName] = useState("");
  const [formAgentType, setFormAgentType] = useState("");
  const [formDescription, setFormDescription] = useState("");

  const toast = useToast();
  const queryClient = useQueryClient();
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const {
    data: templates,
    isLoading,
  } = useQuery({
    queryKey: ["templates"],
    queryFn: () => listTemplates(),
  });

  // 생성/수정 mutation
  const saveMutation = useMutation({
    mutationFn: async () => {
      const data = {
        name: formName,
        agent_type: formAgentType || undefined,
        description: formDescription || undefined,
      };
      if (editingTemplate) {
        return updateTemplate(editingTemplate.id, data);
      }
      return createTemplate(data);
    },
    onSuccess: () => {
      if (!mountedRef.current) return;
      queryClient.invalidateQueries({ queryKey: ["templates"] });
      toast.success(
        editingTemplate
          ? "템플릿이 수정되었습니다."
          : "템플릿이 생성되었습니다."
      );
      closeDialog();
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(
        err.message ||
          (editingTemplate
            ? "템플릿 수정에 실패했습니다."
            : "템플릿 생성에 실패했습니다.")
      );
    },
  });

  // 삭제 mutation
  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteTemplate(id),
    onSuccess: () => {
      if (!mountedRef.current) return;
      queryClient.invalidateQueries({ queryKey: ["templates"] });
      toast.success("템플릿이 삭제되었습니다.");
      setDeletingTemplateId(null);
    },
    onError: (err: Error) => {
      if (!mountedRef.current) return;
      toast.error(err.message || "템플릿 삭제에 실패했습니다.");
      setDeletingTemplateId(null);
    },
  });

  const openCreateDialog = () => {
    setEditingTemplate(null);
    setFormName("");
    setFormAgentType("");
    setFormDescription("");
    setDialogOpen(true);
  };

  const openEditDialog = (template: Template) => {
    setEditingTemplate(template);
    setFormName(template.name);
    setFormAgentType(template.agent_type ?? "");
    setFormDescription(template.description ?? "");
    setDialogOpen(true);
  };

  const closeDialog = () => {
    setDialogOpen(false);
    setEditingTemplate(null);
    setFormName("");
    setFormAgentType("");
    setFormDescription("");
  };

  const handleSave = () => {
    if (!formName.trim()) return;
    saveMutation.mutate();
  };

  const handleDeleteConfirm = () => {
    if (!deletingTemplateId) return;
    deleteMutation.mutate(deletingTemplateId);
  };

  const columns = [
    { key: "name", header: "이름", sortable: true },
    { key: "agent_type", header: "Agent 유형", sortable: true },
    {
      key: "is_default",
      header: "기본 여부",
      render: (value: unknown) => ((value as boolean) ? "Y" : "-"),
    },
    { key: "description", header: "설명" },
    {
      key: "created_at",
      header: "생성일",
      sortable: true,
      render: (value: unknown) => formatDate(value as string),
    },
    {
      key: "actions",
      header: "",
      render: (_: unknown, row: Record<string, unknown>) => {
        const tmpl = row as unknown as Template;
        return (
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={(e) => {
                e.stopPropagation();
                openEditDialog(tmpl);
              }}
            >
              수정
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={(e) => {
                e.stopPropagation();
                setDeletingTemplateId(tmpl.id);
              }}
            >
              삭제
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>템플릿 관리</CardTitle>
        <Button onClick={openCreateDialog}>템플릿 추가</Button>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <DataTable
            columns={columns}
            data={[]}
            loading={true}
          />
        ) : templates && templates.length === 0 ? (
          <EmptyState title="템플릿이 없습니다. 새 템플릿을 추가하세요" />
        ) : (
          <DataTable
            columns={columns}
            data={(templates ?? []) as unknown as Record<string, unknown>[]}
          />
        )}

        {/* 생성/수정 Dialog */}
        <Dialog open={dialogOpen} onOpenChange={(open) => { if (!open) closeDialog(); }}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {editingTemplate ? "템플릿 수정" : "새 템플릿"}
              </DialogTitle>
            </DialogHeader>
            <div className="space-y-4">
              <div>
                <label
                  htmlFor="template-name"
                  className="mb-1 block text-sm font-medium text-gray-700"
                >
                  이름
                </label>
                <Input
                  id="template-name"
                  placeholder="템플릿 이름"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                />
              </div>
              <div>
                <label
                  htmlFor="template-agent-type"
                  className="mb-1 block text-sm font-medium text-gray-700"
                >
                  Agent 유형
                </label>
                <Input
                  id="template-agent-type"
                  placeholder="Agent 유형 (선택)"
                  value={formAgentType}
                  onChange={(e) => setFormAgentType(e.target.value)}
                />
              </div>
              <div>
                <label
                  htmlFor="template-description"
                  className="mb-1 block text-sm font-medium text-gray-700"
                >
                  설명
                </label>
                <Input
                  id="template-description"
                  placeholder="설명 (선택)"
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                />
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={closeDialog}>
                취소
              </Button>
              <Button
                onClick={handleSave}
                disabled={!formName.trim() || saveMutation.isPending}
              >
                {saveMutation.isPending ? "저장 중..." : "저장"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        {/* 삭제 확인 Dialog */}
        <ConfirmDialog
          open={!!deletingTemplateId}
          title="템플릿 삭제"
          description="이 템플릿을 삭제하시겠습니까?"
          variant="danger"
          loading={deleteMutation.isPending}
          onConfirm={handleDeleteConfirm}
          onCancel={() => setDeletingTemplateId(null)}
        />
      </CardContent>
    </Card>
  );
}
