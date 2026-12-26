"use client";

import { useEffect } from "react";
import Link from "next/link";

export default function CatalogEmpty({ compare = false }: { compare?: boolean }) {
  useEffect(() => {
    try {
      localStorage.removeItem("StudIAMatch_courses_cache");
      localStorage.removeItem("StudIAMatch_compare_list");
    } catch {}
    if (compare && location.search) history.replaceState(history.state, "", location.pathname);
  }, [compare]);

  return (
    <main className="mx-auto max-w-3xl px-6 py-16 text-center">
      <h1 className="text-3xl font-bold text-brand-slate" role="status">
        {compare ? "No hay programas para comparar" : "No hay programas disponibles"}
      </h1>
      {compare && <Link prefetch={false} className="mt-6 inline-block text-brand-blue" href="/">Volver al catálogo</Link>}
    </main>
  );
}
