import { ComparisonNotice } from "@/components/courses/ComparisonNotice";
import type { Metadata } from "next";
import "./catalog.css";
import "./globals.css";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";

const certification = process.env.NEXT_PUBLIC_CERTIFICACION === "true";

export const metadata: Metadata = {
  ...(certification || process.env.SM_CATALOG_EDITIONS === "1" ? { robots: { index: false, follow: false } } : {}),
  title: "StudIAMatch - Encuentra tu educación ideal",
  description: "Busca y compara programas de tecnología por institución, modalidad y duración.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="es"
      className="h-full antialiased"
    >
      <body className="min-h-full flex flex-col">
        {certification && <p className="bg-amber-50 px-3 py-1 text-center text-xs font-medium text-amber-950">{process.env.NEXT_PUBLIC_CATALOGO_ENSAYO ? 'Simulación · datos ficticios' : process.env.NEXT_PUBLIC_CATALOGO_FREE ? 'Certificación · Free' : 'Entorno de pruebas'}</p>}
        <Header />
        {process.env.SM_CATALOG_EDITIONS === "1" && !certification &&
          <p className="bg-amber-100 p-2 text-center text-xs">Laboratorio local · Datos ficticios</p>}
        <div className="flex-1">
          {children}
        </div>
        <Footer />
        <ComparisonNotice />
      </body>
    </html>
  );
}
