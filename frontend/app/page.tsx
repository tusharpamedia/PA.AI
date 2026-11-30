"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { ApiError, ensureCsrf, me } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    ensureCsrf()
      .then(() => me())
      .then(() => router.replace("/projects"))
      .catch((error: unknown) => {
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
          router.replace("/login");
          return;
        }
        router.replace("/login");
      });
  }, [router]);
  return <p className="p-8 text-[var(--muted)]">Opening the desk…</p>;
}
