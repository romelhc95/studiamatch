import { loadCatalog, loadCourseDetail } from "@/lib/catalog-export";
import type { Course } from "@/lib/supabase";
import type { Metadata } from "next";
import CourseDetailClientWrapper from "./CourseDetailClientWrapper";

export async function generateMetadata({ params }: { params: Promise<{ institution: string, slug: string }> }): Promise<Metadata> {
  if (process.env.SM_CATALOG_EDITIONS === '1') return { title: 'Detalle de programa | StudIAMatch' };
  const { institution, slug } = await params;
  const course = await loadCourseDetail(institution, slug);

  const courseName = course.name;
  const instName = course.institutions.name;
  const title = `${courseName} - ${instName} | StudIAMatch`;
  const description = course.description_long?.substring(0, 160) || `Programa ${courseName} en ${instName}.`;

  return {
    title,
    description,
    openGraph: {
      title,
      description,
      type: "website",
      locale: "es_PE",
    },
    ...(process.env.NEXT_PUBLIC_CERTIFICACION === "true" ? {} : {
      alternates: {
        canonical: `https://studiamatch.com/courses/${institution}/${slug}/`,
      },
    }),
  };
}

export async function generateStaticParams() {
  // Static exports still receive the exact approved paths. Only local Next serves dynamic details.
  if (process.env.SM_CATALOG_EDITIONS === '1') return [];
  const catalog = await loadCatalog();
  if (!catalog.length) throw new Error('Catálogo vacío confirmado: exportación bloqueada');
  return catalog.map(entry => entry.route);
}

function CourseJsonLd({ course }: { course: Course & { institutions?: { name: string } } }) {
  const ld = {
    "@context": "https://schema.org",
    "@type": "Course",
    "name": course.name,
    "description": course.description_long || `Programa en ${course.institutions?.name}`,
    "provider": {
      "@type": "EducationalOrganization",
      "name": course.institutions?.name || ""
    },
    ...(course.price_pen && course.price_pen > 0 ? {
      "offers": {
        "@type": "Offer",
        "price": course.price_pen,
        "priceCurrency": "PEN"
      }
    } : {}),
    "educationalCredentialAwarded": course.course_type || "Programa",
    "inLanguage": "es",
    ...(course.url ? { "url": course.url } : {})
  };

  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }}
    />
  );
}

export default async function CourseDetailPage({ 
  params 
}: { 
  params: Promise<{ institution: string; slug: string }> 
}) {
  const { institution, slug } = await params;
  if (process.env.SM_CATALOG_EDITIONS === '1') {
    const { default: EditionCatalog } = await import('../../../EditionCatalog');
    return <EditionCatalog />;
  }
  const courseMeta = await loadCourseDetail(institution, slug);

  return (
    <>
      <CourseJsonLd course={courseMeta} />
      <CourseDetailClientWrapper institutionSlug={institution} courseSlug={slug} />
    </>
  );
}
