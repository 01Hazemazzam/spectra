import { useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../../stores/app";
import { DOCUMENTS } from "./documents";

/** Plain text of every section, for the search. */
function sections() {
  return DOCUMENTS.flatMap((d) => {
    const page = new DOMParser().parseFromString(d.html, "text/html");
    page.querySelectorAll("annotation").forEach((a) => a.remove());
    return d.headings.map((h) => {
      let text = "";
      for (let e = page.getElementById(h.id)?.nextElementSibling; e && !/^H[1-6]$/.test(e.tagName); e = e.nextElementSibling) text += ` ${e.textContent}`;
      return { document: d.id, name: d.name, ...h, words: text.replace(/\s+/g, " ") };
    });
  });
}

export function DocumentationPage() {
  const [id, setId] = useState("guide");
  const [query, setQuery] = useState("");
  const [target, setTarget] = useState<string | null>(null);
  const page = useRef<HTMLElement>(null);
  const all = useMemo(sections, []);
  const shown = DOCUMENTS.find((d) => d.id === id)!;
  const words = query.trim().toLowerCase();
  const found = words.length > 1 ? all.filter((s) => `${s.text} ${s.words}`.toLowerCase().includes(words)) : null;
  useEffect(() => useApp.setState({ activity: { state: "Ready", fs: null } }), []);
  useEffect(() => {
    if (target) page.current?.querySelector(`#${CSS.escape(target)}`)?.scrollIntoView();
    else page.current?.scrollTo(0, 0);
  }, [id, target]);
  const go = (document: string, heading: string | null) => { setId(document); setTarget(heading); if (heading === target && document === id && heading) page.current?.querySelector(`#${CSS.escape(heading)}`)?.scrollIntoView(); };
  const link = "block w-full truncate rounded-control px-2 py-0.5 text-left";

  return (
    <div className="grid h-full min-h-0 grid-cols-[272px_minmax(0,1fr)]">
      <nav aria-label="Documents" className="min-h-0 overflow-y-auto border-r border-line bg-chassis p-3">
        <input type="search" aria-label="Search the documentation" placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)}
          className="mb-3 h-6 w-full rounded-control border border-line bg-raised px-1.5 text-ink placeholder:text-ink-3" />
        {found ? (
          <ul aria-live="polite">
            <li className="px-2 pb-1 text-ink-3">{found.length === 0 ? "Nothing found" : `${found.length} ${found.length === 1 ? "section" : "sections"}`}</li>
            {found.map((s) => (
              <li key={`${s.document}/${s.id}`}><button type="button" onClick={() => go(s.document, s.id)} className={`${link} text-ink-2 hover:text-ink`}><span className="text-ink">{s.text}</span><span className="ml-2 text-ink-3">{s.name}</span></button></li>
            ))}
          </ul>
        ) : (
          DOCUMENTS.map((d) => (
            <div key={d.id} className="mb-1">
              <button type="button" aria-current={d.id === id ? "page" : undefined} onClick={() => go(d.id, null)} className={`${link} font-semibold ${d.id === id ? "bg-ink text-chassis" : "text-ink hover:bg-raised"}`}>{d.name}</button>
              {d.id === id && (
                <ul className="py-1">{d.headings.filter((h) => h.depth === 2).map((h) => (
                  <li key={h.id}><button type="button" onClick={() => go(d.id, h.id)} className={`${link} text-ink-2 hover:text-ink`}>{h.text}</button></li>
                ))}</ul>
              )}
            </div>
          ))
        )}
      </nav>
      <section ref={page} aria-label={shown.name} tabIndex={0} className="min-h-0 overflow-y-auto bg-screen">
        <article className="document" dangerouslySetInnerHTML={{ __html: shown.html }} />
      </section>
    </div>
  );
}
