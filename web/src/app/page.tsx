import { Suspense } from "react";
import type { Metadata } from "next";
import { loadCatalog } from "@/lib/catalog-export";
import HomeContent from "./HomeContent";

export const metadata: Metadata = {
  title: "StudIAMatch - Encuentra tu educación ideal",
  description: "Compara inversión, contenido y retorno financiero de programas tech en Perú. Datos reales de mercado para elegir tu próximo programa educativo con certeza.",
  openGraph: {
    title: "StudIAMatch - Data-driven education decisions",
    description: "Compara inversión, contenido y retorno financiero de programas tech en Perú.",
    type: "website",
    locale: "es_PE",
  },
  alternates: {
    canonical: "https://studiamatch.com",
  },
};

export default async function Home() {
  const initialCourses = (await loadCatalog()).map(entry => entry.display);

  return (
    <Suspense fallback={
      <div className="min-h-screen bg-brand-slate flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-brand-blue"></div>
      </div>
    }>
      <HomeContent initialCourses={initialCourses} />
    </Suspense>
  );
}
