import CatalogEmpty from "@/components/CatalogEmpty";
import { Suspense } from "react";
import { catalogoEstatico } from "@/lib/supabase";
import CompareContent from "./CompareContent";

export default function ComparePage() {
  if (process.env.NEXT_PUBLIC_CATALOGO_FREE && !catalogoEstatico?.courses.length) return <CatalogEmpty compare />;

  return (
    <Suspense fallback={<div className="min-h-screen flex items-center justify-center">Cargando comparativa...</div>}>
      <CompareContent />
    </Suspense>
  );
}
