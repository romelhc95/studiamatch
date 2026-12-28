"use client";

import { useEffect, useState } from "react";

const notices = {
  add: "Programa añadido a la comparativa.",
  remove: "Programa retirado de la comparativa.",
  clear: "Comparativa vaciada.",
  limit: "Puedes comparar hasta tres programas.",
};

export function notifyComparison(action: keyof typeof notices) {
  window.dispatchEvent(new CustomEvent("studiamatch:comparison", { detail: action }));
}

export function ComparisonNotice() {
  const [message, setMessage] = useState("");
  useEffect(() => {
    let timer: number;
    function announce(event: Event) {
      const action = (event as CustomEvent<keyof typeof notices>).detail;
      if (!Object.hasOwn(notices, action)) return;
      window.clearTimeout(timer);
      setMessage(notices[action]);
      timer = window.setTimeout(() => setMessage(""), 4000);
    }
    window.addEventListener("studiamatch:comparison", announce);
    return () => {
      window.removeEventListener("studiamatch:comparison", announce);
      window.clearTimeout(timer);
    };
  }, []);
  return <div role="status" aria-atomic="true"
    className="pointer-events-none fixed inset-x-4 top-40 z-[110] mx-auto w-fit max-w-[90vw] rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white shadow-lg empty:sr-only">
    {message}
  </div>;
}
