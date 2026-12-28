"use client";

import { useRef, useState } from "react";

export function InformationRequest({ course, reference, preview }: {
  course: string; reference?: string; preview: boolean;
}) {
  const address = useRef<HTMLInputElement>(null);
  const consent = useRef<HTMLInputElement>(null);
  const busy = useRef(false);
  const [state, setState] = useState<"idle" | "sending" | "done" | "error" | "invalid">("idle");

  async function send() {
    const email = address.current;
    const permission = consent.current;
    if (preview || busy.current || !email || !permission) return;
    if (!email.validity.valid || !permission.checked) {
      setState("invalid");
      (email.validity.valid ? permission : email).focus();
      return;
    }
    busy.current = true;
    setState("sending");
    try {
      const proof = reference ?? document.querySelector<HTMLMetaElement>(
        'meta[name="sm-info-' + CSS.escape(course) + '"]')?.content;
      if (!proof) throw Error();
      const result = await fetch("/api/informacion", {
        method: "POST", mode: "same-origin", credentials: "omit", cache: "no-store", redirect: "error",
        headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(15000),
        body: JSON.stringify({ reference: proof, email: email.value.trim(), consent: "informacion-v1" }),
      });
      if (result.status === 400) {
        busy.current = false;
        setState("invalid");
        return;
      }
      if (result.status !== 201 || (await result.json()).registered !== true) throw Error();
      email.value = "";
      permission.checked = false;
      setState("done");
    } catch {
      setState("error");
    }
  }

  // A lost acknowledgement may follow a committed request. Never resubmit it.
  const locked = state === "sending" || state === "done" || state === "error";
  return <section className="space-y-5 text-brand-slate" aria-label="Solicitar información" data-inquiry="">
    <h2 className="text-2xl font-bold tracking-tight">Solicitar información</h2>
    <label className="block text-sm font-semibold">Correo electrónico
      <input type="email" autoComplete="off" required maxLength={254} ref={address} disabled={locked}
        className="mt-2 block w-full min-w-0 rounded-xl border border-slate-400 bg-white px-3 py-3 text-base font-normal outline-brand-blue"
        onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); void send(); } }} />
    </label>
    <label className="flex items-start gap-3 text-sm leading-5 text-slate-700">
      <input type="checkbox" ref={consent} disabled={locked} required autoComplete="off" className="mt-0.5 size-5 shrink-0 accent-brand-blue"/>
      Autorizo a StudiaMatch a usar mi correo para confirmar esta solicitud y contactarme sobre el programa.
    </label>
    <button type="button" onClick={send} disabled={locked} aria-disabled={preview || undefined}
      className="w-full rounded-xl bg-brand-blue px-3 py-3 font-bold text-white disabled:bg-slate-600 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand-blue">
      {state === "sending" ? "Registrando…" : "Solicitar información"}
    </button>
    <p role="status" aria-atomic="true" className={`rounded-xl text-sm font-semibold leading-6 empty:sr-only p-3 ${
      state === "done" ? "bg-emerald-50 text-emerald-900" : "bg-amber-50 text-amber-950"}`}>
      {state === "sending" && "Registrando la solicitud…"}
      {state === "done" && "Registramos tu solicitud de información. Un asesor se pondrá en contacto contigo."}
      {state === "invalid" && "Revisa tu correo electrónico y la autorización."}
      {state === "error" && "No pudimos confirmar el registro. Por seguridad, no repitas la solicitud."}
    </p>
  </section>;
}
