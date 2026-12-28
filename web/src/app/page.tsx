import { CatalogGuide } from "../components/CatalogGuide";
import CatalogEmpty from "../components/CatalogEmpty";
import { Suspense } from "react";
import type { Metadata } from "next";
import { loadCatalog } from "@/lib/catalog-export";
import HomeContent from "./HomeContent";

export const metadata: Metadata = {
  title: "StudIAMatch - Encuentra tu educación ideal",
  description: "Encuentra y compara programas de tecnología por institución, modalidad y precio.",
  openGraph: {
    title: "StudIAMatch - Programas de tecnología",
    description: "Compara programas de tecnología por institución, modalidad y duración.",
    type: "website",
    locale: "es_PE",
  },
  ...(process.env.NEXT_PUBLIC_CERTIFICACION === "true" || process.env.SM_CATALOG_EDITIONS === "1" ? {} : {
    alternates: {
      canonical: "https://studiamatch.com",
    },
  }),
};

export default async function Home() {
  if (process.env.SM_CATALOG_EDITIONS === '1') {
    const { default: EditionCatalog } = await import('./EditionCatalog');
    return <EditionCatalog />;
  }
  const initialCourses = (await loadCatalog()).map(entry => entry.display);

  if (process.env.NEXT_PUBLIC_CATALOGO_FREE && !initialCourses.length) return <><CatalogEmpty /><CatalogGuide /></>;

  return (
    <Suspense fallback={<>
      <div className="min-h-screen bg-brand-slate flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-brand-blue"></div>
      </div>
      <CatalogGuide />
    </>}>
      <HomeContent initialCourses={initialCourses} />
    </Suspense>
  );
}
