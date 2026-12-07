"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

type Area = { id: string; name: string };
export type Department = Area & {
  areas: Area[];
  is_default: boolean;
  can_create_department: boolean;
};

export function useDepartments(includeArchived = false) {
  return useQuery({
    queryKey: ["departments", includeArchived],
    queryFn: () => api<Department[]>(includeArchived ? "departments?include_archived=true" : "departments"),
  });
}
