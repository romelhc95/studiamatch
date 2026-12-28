"use client";

import { notifyComparison } from "@/components/courses/ComparisonNotice";
import { useEffect, useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import {
  ChevronLeft, MapPin, Clock, GraduationCap, Plus, DollarSign, X, ArrowRight
} from "lucide-react";
import Link from "next/link";
import { detailPath, pair, price, type Program } from '@/lib/catalog-search';
import { loadCatalog } from '@/lib/catalog-export';
import { catalogoEstatico, catalogoPro, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, COURSE_DISPLAY_FIELDS, normalizeCourseNumbers, type Course } from "@/lib/supabase";

// Componente Skeleton para Feedback Inmediato
const ComparisonSkeleton = () => (
  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
    {[1, 2, 3].map((i) => (
      <Card key={i} className="relative overflow-hidden border-brand-gray/50 animate-pulse rounded-3xl bg-slate-50/50">
        <div className="h-2 bg-slate-200 w-full" />
        <div className="p-8 space-y-8">
          <div className="space-y-4">
            <div className="h-4 bg-slate-200 rounded w-1/4" />
            <div className="h-8 bg-slate-200 rounded w-3/4" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="h-16 bg-white rounded-2xl border border-slate-100" />
            <div className="h-16 bg-white rounded-2xl border border-slate-100" />
          </div>
          <div className="space-y-4 pt-6">
            {[1, 2, 3, 4].map(j => (
              <div key={j} className="flex gap-4">
                <div className="w-10 h-10 bg-white rounded-xl" />
                <div className="flex-1 space-y-2 py-1">
                  <div className="h-2 bg-slate-100 rounded w-1/3" />
                  <div className="h-3 bg-slate-200 rounded w-1/2" />
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="p-8 bg-white border-t border-slate-100 space-y-3">
          <div className="h-14 bg-slate-100 rounded-2xl" />
          <div className="h-12 bg-slate-50 rounded-2xl" />
        </div>
      </Card>
    ))}
  </div>
);

export default function CompareContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [mounted, setMounted] = useState(false);
  const backQuery = new URLSearchParams(searchParams.get('return') || '').toString();
  const returnUrl = backQuery ? '/?' + backQuery : '/';
  const idsString = searchParams.get("ids");

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    if (!idsString) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setLoading(false);
      if (idsString === null) router.push(returnUrl);
      else setCourses([]);
      return;
    }

    const ids = idsString.split(",").filter(id => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id));

    const fetchCourses = async () => {
      try {
        setLoading(true);
        if (catalogoEstatico) {
          const catalog = await loadCatalog();
          const selected = catalog.filter(entry => ids.includes(entry.course.id)).map(entry => entry.display);
          if (catalogoPro || process.env.NEXT_PUBLIC_CATALOGO_FREE) {
            const allowed = selected.map(({ id, name }) => process.env.NEXT_PUBLIC_CATALOGO_FREE ? { id } : { id, name });
            try {
              localStorage.removeItem('StudIAMatch_courses_cache');
              localStorage.setItem('StudIAMatch_compare_list', JSON.stringify(allowed));
            } catch {}
            const current = allowed.map(item => item.id).join(',');
            if (current !== idsString) {
              router.replace(current ? '/compare?ids=' + current + (backQuery ? '&return=' + encodeURIComponent(backQuery) : '') : returnUrl);
            }
          }
          setCourses(selected);
          return;
        }
        const queryIds = ids.join(',');
        const headers = { 'apikey': SUPABASE_PUBLISHABLE_KEY };
        const [response, institutionsResponse, categoriesResponse] = await Promise.all([
          fetch(`${SUPABASE_URL}/rest/v1/courses_public_effective?id=in.(${queryIds})&select=${COURSE_DISPLAY_FIELDS}`, { headers }),
          fetch(`${SUPABASE_URL}/rest/v1/institutions?select=id,name,slug`, { headers }),
          fetch(`${SUPABASE_URL}/rest/v1/categories?select=id,name`, { headers })
        ]);

        if (!response.ok) throw new Error("Failed to fetch courses");

        const rawData = await response.json();
        const institutions = institutionsResponse.ok ? await institutionsResponse.json() : [];
        const categories = categoriesResponse.ok ? await categoriesResponse.json() : [];
        const dataArray = Array.isArray(rawData) ? rawData : [];
        const institutionArray = Array.isArray(institutions) ? institutions : [];
        const categoryArray = Array.isArray(categories) ? categories : [];

        const enriched = dataArray.map(c => {
          const normalized = normalizeCourseNumbers(c);
          return {
            ...normalized,
            institution_name: institutionArray.find((i: { id: string; name: string }) => i.id === c.institution_id)?.name || "StudIAMatch",
            institution_slug: institutionArray.find((i: { id: string; slug: string }) => i.id === c.institution_id)?.slug || "general",
            category: categoryArray.find((category: { id: string; name: string }) => category.id === c.category_id)?.name || c.category
          };
        });

        setCourses(enriched);

      } catch (error) {
        console.error("Error fetching courses for comparison:", error);
      } finally {
        setLoading(false);
      }
    };

    fetchCourses();
  }, [mounted, idsString, backQuery, returnUrl, router]);

  const handleRemove = (id: string) => {
    const updatedCourses = courses.filter(c => c.id !== id);
    setCourses(updatedCourses);
    notifyComparison("remove");

    const newIds = updatedCourses.map(c => c.id).join(",");
    router.push('/compare?ids=' + newIds + (backQuery ? '&return=' + encodeURIComponent(backQuery) : ''), { scroll: false });
    const stored = process.env.NEXT_PUBLIC_CATALOGO_FREE ? updatedCourses.map(({ id }) => ({ id })) : updatedCourses;
    try { localStorage.setItem("StudIAMatch_compare_list", JSON.stringify(stored)); } catch {}
  };

  if (!mounted) return null;
  return <Comparison courses={courses} returnUrl={returnUrl} handleRemove={handleRemove} loading={loading}/>;
}

export function Comparison({ courses, returnUrl, handleRemove, loading = false }: {
  courses: Program[]; returnUrl: string; handleRemove: (key: string) => void; loading?: boolean;
}) {
  const versioned = courses.some(c => c.edition_id);
  const Back = versioned ? 'a' : Link;
  const known = courses.map(price).filter((value): value is number => value !== null);
  const minimum = known.length >= 2 ? Math.min(...known) : null;
  const tied = minimum !== null && known.filter(value => value === minimum).length > 1;
  const programs = new Set(courses.map(c => c.id)).size;
  const selection = versioned
    ? (courses.length === 1 ? '1 edición seleccionada' : courses.length + ' ediciones seleccionadas')
    : (courses.length === 1 ? '1 programa seleccionado' : courses.length + ' programas seleccionados');

  return (
    <div className="min-h-screen bg-white dark:bg-brand-slate text-brand-slate dark:text-white font-sans selection:bg-brand-mint/30">
      <main className="mx-auto max-w-7xl px-6 py-12">
        <div className="flex flex-col md:flex-row items-start md:items-end justify-between mb-12 gap-6">
          <div className="animate-in fade-in slide-in-from-left duration-500">
            <Back href={returnUrl} className="inline-flex items-center text-sm font-bold text-brand-blue hover:translate-x-[-4px] transition-all mb-4 group">
              <ChevronLeft className="h-5 w-5 mr-1 group-hover:stroke-[3px]" /> Volver a la búsqueda
            </Back>
            <h1 className="text-4xl font-bold text-brand-slate dark:text-white leading-tight">{versioned ? 'Comparativa de ediciones' : 'Comparativa de Programas'}</h1>
            <p className="text-slate-500 dark:text-slate-400 mt-2 text-lg">Compara la inversión, la duración y la modalidad de {versioned ? 'las ediciones seleccionadas' : 'los programas seleccionados'}.</p>
          </div>
          {!loading && (
            <Badge className="max-w-full flex-wrap gap-x-1 whitespace-normal px-5 py-2 text-sm font-bold bg-brand-blue/10 text-brand-blue dark:bg-brand-blue/20 border-0 rounded-xl animate-in zoom-in duration-300">
              {selection}
              {versioned && courses.length > 1 && <span>· {programs === 1 ? '1 programa' : programs + ' programas'}</span>}
            </Badge>
          )}
        </div>

        {loading ? (
          <ComparisonSkeleton />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8 animate-in fade-in slide-in-from-bottom-4 duration-700">
            {courses.map((course) => {
              const amount = price(course);
              const isCheapest = minimum !== null && amount === minimum;
              return (
              <Card key={pair(course)} className={cn(
                "relative overflow-hidden border-brand-gray/50 dark:border-white/10 shadow-premium flex flex-col rounded-3xl bg-white dark:bg-zinc-900/40 hover:shadow-2xl transition-all hover:-translate-y-1",
              )}>
                {isCheapest && (
                  <div className="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-emerald-400 to-teal-500 z-10" />
                )}
                <button
                  onClick={() => handleRemove(pair(course))}
                  className="absolute top-4 right-4 h-8 w-8 rounded-full bg-red-50 text-red-500 flex items-center justify-center hover:bg-red-500 hover:text-white transition-all z-20 shadow-sm"
                  title="Retirar de la comparativa"
                >
                  <X className="h-4 w-4" />
                </button>

                <div className="p-8 flex-1 space-y-8">
                  <div className="space-y-4">
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="secondary" className="max-w-full [overflow-wrap:anywhere] bg-brand-blue/10 text-brand-blue dark:bg-brand-blue/20 font-black border-0 px-3 text-[9px] uppercase tracking-widest">
                        {course.institution_name}
                      </Badge>
                      {course.course_type && (
                        <Badge variant="outline" className="border-brand-gray/30 text-slate-400 font-bold px-3 text-[9px] uppercase tracking-widest">
                          {course.course_type}
                        </Badge>
                      )}
                    </div>
                    <div className="flex min-h-5 flex-wrap gap-1.5">
                      {isCheapest && (
                        <Badge className="bg-emerald-50 text-emerald-700 border-emerald-200 font-bold text-[9px] px-2 py-0.5 rounded-md flex items-center gap-1">
                          <DollarSign className="h-3 w-3 text-emerald-500" /> {tied ? 'Precio mínimo compartido' : 'Más accesible'}
                        </Badge>
                      )}
                    </div>
                    <h2 className="text-xl font-bold text-brand-slate dark:text-white leading-snug min-h-14 [overflow-wrap:anywhere]">
                      {course.name}
                    </h2>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div className="bg-slate-50 dark:bg-zinc-800/50 p-4 rounded-2xl border border-brand-gray/30 dark:border-white/5">
                      <div className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-widest mb-1">Inversión</div>
                      <div className="text-lg font-bold text-brand-slate dark:text-white">
                        {amount === null ? "A consultar" : `S/ ${amount.toLocaleString()}`}
                      </div>
                    </div>
                    <div className="bg-emerald-50 dark:bg-emerald-500/10 p-4 rounded-2xl border border-emerald-100 dark:border-emerald-500/20">
                      <div className="text-[10px] font-bold text-emerald-700 dark:text-emerald-400 uppercase tracking-widest mb-1">Próximo inicio</div>
                      <div className="text-lg font-bold text-emerald-700 dark:text-emerald-400">
                        {course.start_date_text || course.start_date || "Sin confirmar"}
                      </div>
                    </div>
                  </div>

                  <div className="space-y-5 pt-6 border-t border-brand-gray/30 dark:border-white/10">
                    <div className="flex items-start gap-4">
                      <div className="w-10 h-10 rounded-xl bg-blue-50 dark:bg-blue-900/30 flex items-center justify-center shrink-0 shadow-sm">
                        <Clock className="h-5 w-5 text-brand-blue" />
                      </div>
                      <div>
                        <div className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-widest">Duración</div>
                        <div className="text-sm font-bold">{course.duration || "Consultar"}</div>
                      </div>
                    </div>

                    <div className="flex items-start gap-4">
                      <div className="w-10 h-10 rounded-xl bg-purple-50 dark:bg-purple-900/30 flex items-center justify-center shrink-0 shadow-sm">
                        <GraduationCap className="h-5 w-5 text-purple-600" />
                      </div>
                      <div>
                        <div className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-widest">Modalidad</div>
                        <div className="text-sm font-bold">{course.mode}</div>
                      </div>
                    </div>

                    <div className="flex items-start gap-4">
                      <div className="w-10 h-10 rounded-xl bg-amber-50 dark:bg-amber-900/30 flex items-center justify-center shrink-0 shadow-sm">
                        <MapPin className="h-5 w-5 text-amber-600" />
                      </div>
                      <div>
                        <div className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-widest">Ubicación</div>
                        <div className="text-sm font-bold line-clamp-1">{course.address || course.country || "Por confirmar"}</div>
                      </div>
                    </div>

                  </div>
                </div>

                <div className="p-8 bg-slate-50/50 dark:bg-zinc-800/30 border-t border-brand-gray/30 dark:border-white/10 flex flex-col gap-3 mt-auto">
                   {course.edition_id ? <a className="text-brand-blue font-semibold" href={detailPath(course) + '&return=' + encodeURIComponent(returnUrl.slice(2))}>Ver detalle</a> :
                   <Link prefetch={false} href={detailPath(course)} className="w-full">
                    <Button className="w-full bg-brand-mint hover:bg-brand-mint/90 text-brand-slate font-black h-14 rounded-2xl shadow-lg shadow-brand-mint/10 border-0 uppercase tracking-widest text-xs">
                      Ver detalle
                    </Button>
                  </Link>}
                </div>
              </Card>
            );
            })}

            {courses.length < 3 && (
              <div className="border-2 border-dashed border-brand-gray/50 dark:border-white/10 rounded-3xl flex flex-col items-center justify-center p-12 text-center space-y-6 bg-slate-50/20">
                <div className="w-20 h-20 rounded-full bg-slate-100 dark:bg-zinc-900 flex items-center justify-center shadow-inner">
                  <Plus className="h-10 w-10 text-slate-300" />
                </div>
                <div className="space-y-2">
                  <div className="text-xl font-bold text-slate-400">Espacio disponible</div>
                  <p className="text-sm text-slate-400 max-w-[200px] mx-auto">Agrega {versioned ? 'otra edición' : 'otro programa'} para una comparativa más completa.</p>
                </div>
                <Back href={versioned ? returnUrl : "/#programas"}>
                  <Button variant="outline" className="rounded-xl border-brand-blue text-brand-blue font-bold hover:bg-brand-blue hover:text-white transition-all">
                    <ArrowRight className="h-4 w-4 mr-1" /> Agregar más {versioned ? 'ediciones' : 'programas'}
                  </Button>
                </Back>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
