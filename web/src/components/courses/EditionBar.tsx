import { notifyComparison } from "@/components/courses/ComparisonNotice";
import { detailPath, pair, type Program } from '@/lib/catalog-search';

type Choice = Pick<Program, 'start_date' | 'mode'>;
type Props = { selected: Choice; navigation?: {
  selected: Program; siblings: Program[]; chosen: Program[]; back: string; setChosen: (next: Program[]) => void;
} };

// A private choice deliberately has no URL, identifiers or callbacks.
export function EditionBar({ selected: display, navigation }: Props) {
  const { selected, chosen = [], back, setChosen } = navigation ?? {};
  const isSelected = !!selected && chosen.some(c => pair(c) === pair(selected));
  return (
    <nav className="edition-choices" aria-label="Ediciones del programa" inert={!navigation}>
      <a href={back}>Volver a la búsqueda</a>
      {navigation ? navigation.siblings.map(c => <a key={pair(c)} aria-current={c === selected ? 'page' : undefined}
        href={detailPath(c) + '&return=' + encodeURIComponent(navigation.back.slice(2))}>{c.start_date} · {c.mode}</a>)
        : <a aria-current="page">{display.start_date} · {display.mode}</a>}
      <button type="button" aria-pressed={isSelected} disabled={!isSelected && chosen.length >= 3}
        onClick={() => {
          if (!selected || !setChosen) return;
          notifyComparison(isSelected ? 'remove' : 'add');
          setChosen(isSelected ? chosen.filter(c => pair(c) !== pair(selected)) : [...chosen,selected]);
        }}>
        {isSelected ? 'Quitar de la comparación' : 'Añadir a la comparación'}</button>
      {navigation && !!chosen.length && <a href={'/compare/?pairs='+chosen.map(pair).join(',')+'&return='+encodeURIComponent(navigation.back.slice(2))}>
        Comparar ({chosen.length})</a>}
    </nav>
  );
}
