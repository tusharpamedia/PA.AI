"use client";

import { AppShell } from "@/components/Shell";

export default function DeskLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
