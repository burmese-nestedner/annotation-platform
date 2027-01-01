import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { isAxiosError } from "axios";
import { errorMessage } from "@/api/client";
import { addCatalogType, createProject } from "@/api/projects";
import { buildImport } from "@/utils/buildImport";
import { useNewProject } from "@/components/projects/NewProjectContext";
import WizardFooter from "@/components/projects/WizardFooter";
import { ANNOTATION_MODES, LANGUAGE_OPTIONS, NO_TOKENIZER, TOKENIZER_OPTIONS } from "@/data/createProject";
import { NOT_MAPPED, mappingTargets } from "@/utils/columnMap";

/** 422 from create: import problems ({message, unknownTypes, problems}) or field errors (a list). */
function createError(err: unknown): string {
  if (isAxiosError(err) && err.response?.status === 422) {
    const detail = (err.response.data as { detail?: unknown })?.detail;
    if (Array.isArray(detail)) return String(detail[0]?.msg ?? "Some project settings are not valid.");
    if (detail && typeof detail === "object") {
      const d = detail as { message?: string; unknownTypes?: string[]; problems?: string[] };
      const parts = [d.message ?? "The file cannot be imported."];
      if (d.unknownTypes?.length) parts.push(`Add these entity types on step 4: ${d.unknownTypes.join(", ")}.`);
      if (d.problems?.length) parts.push(d.problems.slice(0, 3).join("; "));
      return parts.join(" ");
    }
  }
  return errorMessage(err, "Could not create the project. Please try again.");
}

const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;

function SummaryItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 rounded-8 border border-border bg-muted px-4 py-3">
      <p className="text-[10px] uppercase leading-[15px] tracking-[0.7px] text-muted-foreground">{label}</p>
      <p className="truncate pt-1 text-[13px] font-bold leading-[19.5px]" title={value}>
        {value}
      </p>
    </div>
  );
}

export default function ReviewStepPage() {
  const navigate = useNavigate();
  const { form, table, mapping, entities, customTypes, layers, sentences, pipes } = useNewProject();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!table || !form.file) return <Navigate to="/projects/new" replace />;

  const nested = form.mode === "nested";
  const modeLabel = ANNOTATION_MODES.find((m) => m.value === form.mode)?.label ?? form.mode;
  const tokenizer =
    [...TOKENIZER_OPTIONS, NO_TOKENIZER].find((t) => t.value === form.tokenizer)?.label ?? form.tokenizer;
  const language = LANGUAGE_OPTIONS.find((l) => l.value === form.language)?.label ?? form.language;
  const ext = form.file.name.split(".").pop()?.toUpperCase() ?? "";
  const targets = mappingTargets(form.mode);
  const mapped = Object.values(mapping).filter((t) => t !== NOT_MAPPED && targets.includes(t)).length;

  const create = async () => {
    if (!form.file || busy) return;
    setBusy(true);
    setError("");
    try {
      const layerCount = nested ? layers : 1;
      const data = await buildImport({
        file: form.file,
        mode: form.mode,
        layers: layerCount,
        mapping,
        tokenizer: form.tokenizer,
        sentences: sentences ?? [],
        pipes,
      });
      if (data.sentences.length === 0) throw new Error("No sentences to import.");
      // custom types created on step 4 join the shared catalog (already there = fine)
      for (const t of customTypes.filter((c) => entities.some((e) => e.code === c.code))) {
        await addCatalogType({ code: t.code, label: t.label, color: t.color }).catch((err) => {
          if (!isAxiosError(err) || err.response?.status !== 409) throw err;
        });
      }
      const columnMapping = Object.fromEntries(
        Object.entries(mapping).filter(([, t]) => t !== NOT_MAPPED && targets.includes(t)),
      );
      await createProject({
        name: form.name.trim(),
        description: form.description.trim() || undefined,
        language: form.language,
        tokenizer: form.tokenizer,
        mode: nested ? "nested" : "flat",
        layers: layerCount,
        entityTypes: entities.map((e) => ({
          code: e.code,
          label: e.label,
          group: e.group ?? null,
          color: e.color,
          nestable: e.nested,
        })),
        document: { name: form.file.name, format: data.format, columnMapping },
        sentences: data.sentences,
      });
      navigate("/", { state: { createdProject: form.name.trim() } });
    } catch (err) {
      setError(err instanceof Error && !isAxiosError(err) ? err.message : createError(err));
      setBusy(false);
    }
  };

  return (
    <>
      <main className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex w-full max-w-[820px] flex-col gap-5 px-4 py-7 sm:px-10">
          <h2 className="text-[16px] font-bold leading-6">Review &amp; Create</h2>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <SummaryItem label="Project Name" value={form.name.trim()} />
            <SummaryItem label="Language" value={language} />
            <SummaryItem label="Annotation Mode" value={nested ? `${modeLabel} (${plural(layers, "layer")})` : modeLabel} />
            <SummaryItem label="Tokenizer" value={tokenizer} />
            <SummaryItem label="Entity Types" value={plural(entities.length, "type")} />
            {/* batches are out of scope this term */}
            <SummaryItem label="Batches" value="-" />
            <SummaryItem label="Data File" value={`${form.file.name} (${ext})`} />
            <SummaryItem label="Column Mapping" value={`${plural(mapped, "column")} mapped`} />
          </div>

          <section className="rounded-10 border border-border bg-muted p-[18px]">
            <h3 className="text-[12px] font-bold leading-[18px]">Entity Types</h3>
            <div className="flex flex-wrap gap-[7px] pt-3">
              {entities.map((e) => (
                <span
                  key={e.code}
                  title={e.label}
                  className="rounded-5 border px-[9px] py-[2.5px] font-mono text-[11px] font-bold leading-[16.5px]"
                  style={{ color: e.color, background: `${e.color}17`, borderColor: `${e.color}36` }}
                >
                  {e.code}
                  {nested && e.nested && <span className="opacity-60">⁺</span>}
                </span>
              ))}
            </div>
          </section>
          {error && (
            <p role="alert" className="rounded-8 border border-destructive bg-destructive/5 px-4 py-3 text-[12px] leading-[18px] text-destructive">
              {error}
            </p>
          )}
        </div>
      </main>
      <WizardFooter
        onBack={busy ? undefined : () => navigate("/projects/new/batches")}
        onNext={create}
        nextDisabled={busy}
        nextLabel={busy ? "Creating…" : "Create Project"}
      />
    </>
  );
}
