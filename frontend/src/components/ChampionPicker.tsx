import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Search, X } from "lucide-react";
import type { ChampionSummary } from "../types/api";

interface ChampionPickerProps {
  label?: string;
  placeholder?: string;
  champions: ChampionSummary[];
  value: string;
  onChange: (championId: string) => void;
  disabledIds?: Set<string>;
  compact?: boolean;
}

export function ChampionPicker({
  label,
  placeholder = "Buscar campeón...",
  champions,
  value,
  onChange,
  disabledIds,
  compact = false,
}: ChampionPickerProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const selected = useMemo(
    () =>
      champions.find(
        (c) =>
          c.id.toLowerCase() === value.toLowerCase() ||
          c.name.toLowerCase() === value.toLowerCase(),
      ) ?? null,
    [champions, value],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return champions.slice(0, 40);
    return champions
      .filter(
        (c) =>
          c.name.toLowerCase().includes(q) ||
          c.id.toLowerCase().includes(q),
      )
      .slice(0, 30);
  }, [champions, query]);

  useEffect(() => {
    function handleOutsideClick(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 20);
    } else {
      setQuery("");
    }
  }, [open]);

  return (
    <div ref={containerRef} className="relative w-full">
      {label && (
        <span className="mb-1.5 block text-xs font-medium uppercase tracking-wider text-slate-400">
          {label}
        </span>
      )}

      <div className="relative flex items-center">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          className={`flex w-full items-center justify-between gap-2 rounded-xl border bg-[#0B0F19] text-left transition-all ${
            open
              ? "border-cyan-500/60 ring-2 ring-cyan-500/20"
              : "border-[#1F2937] hover:border-slate-600"
          } ${compact ? "px-2.5 py-2" : "px-3 py-2.5"}`}
        >
          <div className="flex min-w-0 items-center gap-2.5">
            {selected ? (
              <>
                <img
                  src={selected.icon_url}
                  alt={selected.name}
                  className={`${
                    compact ? "h-7 w-7" : "h-8 w-8"
                  } shrink-0 rounded-lg border border-slate-700 object-cover`}
                />
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-slate-100">
                    {selected.name}
                  </div>
                  {!compact && (
                    <div className="truncate text-[11px] text-slate-400">
                      {selected.tags.join(" · ")}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <>
                <div
                  className={`${
                    compact ? "h-7 w-7" : "h-8 w-8"
                  } flex shrink-0 items-center justify-center rounded-lg border border-dashed border-slate-700 bg-slate-900/80 text-slate-500`}
                >
                  <Search className="h-3.5 w-3.5" />
                </div>
                <span className="truncate text-sm text-slate-500">
                  {value || placeholder}
                </span>
              </>
            )}
          </div>

          <ChevronDown
            className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${
              open ? "rotate-180 text-cyan-400" : ""
            }`}
          />
        </button>

        {value && (
          <button
            type="button"
            aria-label="Limpiar selección"
            onClick={(e) => {
              e.stopPropagation();
              onChange("");
            }}
            className="absolute right-8 rounded-md p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-200"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {open && (
        <div className="absolute left-0 right-0 z-50 mt-1.5 overflow-hidden rounded-xl border border-[#1F2937] bg-[#111827] shadow-2xl shadow-black/70">
          <div className="flex items-center gap-2 border-b border-[#1F2937] bg-[#0B0F19]/80 px-3 py-2">
            <Search className="h-4 w-4 shrink-0 text-slate-400" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Escribe el nombre (ej. Jinx, Ahri...)"
              className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
            />
          </div>

          <ul className="max-h-60 overflow-y-auto p-1.5">
            {filtered.length === 0 ? (
              <li className="px-3 py-4 text-center text-xs text-slate-500">
                No se encontraron campeones con &ldquo;{query}&rdquo;
              </li>
            ) : (
              filtered.map((champ) => {
                const isSelected = selected?.id === champ.id;
                const isDisabled =
                  !isSelected && Boolean(disabledIds?.has(champ.id));
                return (
                  <li key={champ.id}>
                    <button
                      type="button"
                      disabled={isDisabled}
                      onClick={() => {
                        onChange(champ.id);
                        setOpen(false);
                      }}
                      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-sm transition-colors ${
                        isSelected
                          ? "bg-cyan-500/20 text-cyan-200"
                          : isDisabled
                            ? "cursor-not-allowed opacity-35"
                            : "text-slate-200 hover:bg-slate-800/90"
                      }`}
                    >
                      <img
                        src={champ.icon_url}
                        alt={champ.name}
                        loading="lazy"
                        className="h-7 w-7 shrink-0 rounded-md border border-slate-700 object-cover"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium">{champ.name}</div>
                        <div className="truncate text-[11px] text-slate-400">
                          {champ.tags.join(" · ")}
                        </div>
                      </div>
                      {isDisabled && (
                        <span className="text-[10px] font-medium uppercase text-slate-500">
                          Elegido
                        </span>
                      )}
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
