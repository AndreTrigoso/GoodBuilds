import { Download, Monitor, Radio, X } from "lucide-react";
import { COMPANION_DOWNLOAD_URL } from "../services/companion";

interface CompanionBannerProps {
  onDismiss: () => void;
  onGoToLive: () => void;
}

export function CompanionBanner({
  onDismiss,
  onGoToLive,
}: CompanionBannerProps) {
  return (
    <div className="relative rounded-2xl border border-cyan-500/30 bg-[#111827]/80 px-4 py-3 backdrop-blur-md shadow-[0_0_24px_rgba(6,182,212,0.08)]">
      <div className="flex flex-col gap-3 pr-7 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3 sm:items-center">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-cyan-500/35 bg-cyan-500/15 text-cyan-300">
            <Monitor className="h-4 w-4" />
          </div>
          <p className="text-xs leading-relaxed text-slate-200 sm:text-sm">
            ¿Quieres detección automática en Champ Select y en partida como Porofessor? Descarga{" "}
            <strong className="font-bold text-cyan-300">GoodBuilds Companion</strong>{" "}
            <span className="text-slate-400">(opcional, Windows).</span>
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <a
            href={COMPANION_DOWNLOAD_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-cyan-500 to-sky-500 px-3.5 py-2 text-xs font-bold text-slate-950 shadow-md shadow-cyan-500/20 transition-all hover:from-cyan-400 hover:to-sky-400"
          >
            <Download className="h-3.5 w-3.5" />
            Descargar Companion (.exe)
          </a>
          <button
            type="button"
            onClick={onGoToLive}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#1F2937] bg-[#0B0F19]/80 px-3 py-2 text-xs font-semibold text-slate-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300"
          >
            <Radio className="h-3.5 w-3.5 text-cyan-400" />
            Ir a Modo En Vivo
          </button>
        </div>
      </div>

      <button
        type="button"
        onClick={onDismiss}
        aria-label="Cerrar anuncio de GoodBuilds Companion"
        title="Ocultar anuncio"
        className="absolute right-3 top-3 rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-800 hover:text-slate-200"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
