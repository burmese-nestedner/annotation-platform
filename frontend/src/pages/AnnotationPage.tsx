import { useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import AnnotationGrid from "../components/annotation/AnnotationGrid";
import EntityLegend from "../components/annotation/EntityLegend";
import StatusBar from "../components/annotation/StatusBar";
import { Button } from "@/components/ui/button";
import AlertPill from "../components/ui/AlertPill";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { toneForColor } from "@/components/ui/tone";
import { useAuth } from "@/components/auth/AuthContext";
import { errorMessage } from "@/api/client";
import {
  getSentences,
  listBatches,
  listEntityTypes,
  saveAnnotations,
  type BatchOut,
  type SentencePage,
} from "@/api/projects";
import { layerColumns } from "../utils/tags";
import type { Project } from "../types/project";
import type { EntityType, Sentence } from "../types/annotation";
import { validateBioes } from "@/utils/bioes";

const PAGE_SIZE = 50;

const cellKey = (tokenId: number, layer: number) => `${tokenId}:${layer}`; // layer is 1-based

function toSentences(page: SentencePage): Sentence[] {
  return page.items.map((s, i) => ({
    id: `SENT-${(page.page - 1) * page.pageSize + i + 1}`,
    text: s.text,
    tokens: s.tokens.map((t) => ({ id: t.id, text: t.text, tags: t.tags })),
  }));
}

export default function AnnotationPage() {
  const { project } = useOutletContext<{ project: Project }>();
  const { user } = useAuth();

  const [entities, setEntities] = useState<EntityType[]>([]);
  const [batch, setBatch] = useState<BatchOut | null>(null);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [data, setData] = useState<Sentence[] | null>(null); // null = loading
  const [loadError, setLoadError] = useState("");
  // edited cells: "tokenId:layer" -> tag; saved tags are kept to drop edits that go back
  const [changes, setChanges] = useState<Map<string, string>>(new Map());
  const [saved, setSaved] = useState<Map<string, string>>(new Map());
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [lastSaved, setLastSaved] = useState("—");
  const [sentenceId, setSentenceId] = useState("all");

  // project -> entity types + the batch to annotate (phase 1: one batch per project)
  useEffect(() => {
    let live = true;
    setData(null);
    setLoadError("");
    Promise.all([listEntityTypes(project.id), listBatches(project.id)])
      .then(([types, batches]) => {
        if (!live) return;
        setEntities(types.map((t, i) => ({ code: t.code, label: t.label, tone: toneForColor(t.color, i) })));
        const first = batches.find((b) => b.access === "edit") ?? batches[0] ?? null;
        setBatch(first);
        if (!first) setLoadError("This project has no batch to annotate yet.");
      })
      .catch((err) => live && setLoadError(errorMessage(err, "Could not load the project data.")));
    return () => {
      live = false;
    };
  }, [project.id]);

  // batch + page -> sentences
  useEffect(() => {
    if (!batch) return;
    let live = true;
    setData(null);
    getSentences(batch.id, page, PAGE_SIZE)
      .then((res) => {
        if (!live) return;
        const rows = toSentences(res);
        const tags = new Map<string, string>();
        for (const s of rows) for (const t of s.tokens) t.tags.forEach((g, k) => tags.set(cellKey(t.id!, k + 1), g));
        setSaved(tags);
        setChanges(new Map());
        setTotal(res.total);
        setSentenceId("all");
        setData(rows);
      })
      .catch((err) => live && setLoadError(errorMessage(err, "Could not load sentences.")));
    return () => {
      live = false;
    };
  }, [batch, page]);

  const dirty = changes.size > 0;
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const codes = useMemo(() => new Set(entities.map((e) => e.code)), [entities]);
  const layers = useMemo(() => layerColumns(project.layers), [project.layers]);
  const sentences = useMemo(
    () => (data ?? []).filter((s) => sentenceId === "all" || s.id === sentenceId),
    [data, sentenceId],
  );
  // real-time BIOES check over what is shown; the server checks nesting again on save
  const errors = useMemo(() => validateBioes(sentences, project.layers, codes), [sentences, project.layers, codes]);

  const setTag = (sid: string, tokenIndex: number, layer: number, tag: string) => {
    const token = data?.find((s) => s.id === sid)?.tokens[tokenIndex];
    if (token?.id === undefined) return;
    const key = cellKey(token.id, layer + 1);
    setChanges((prev) => {
      const next = new Map(prev);
      if (saved.get(key) === tag) next.delete(key);
      else next.set(key, tag);
      return next;
    });
    setSaveError("");
    setData((prev) =>
      (prev ?? []).map((s) =>
        s.id !== sid
          ? s
          : {
              ...s,
              tokens: s.tokens.map((t, i) =>
                i !== tokenIndex ? t : { ...t, tags: t.tags.map((g, l) => (l === layer ? tag : g)) },
              ),
            },
      ),
    );
  };

  const save = async () => {
    if (!batch || !dirty) return;
    setSaving(true);
    setSaveError("");
    try {
      const body = [...changes].map(([key, tag]) => {
        const [tokenId, layer] = key.split(":").map(Number);
        return { tokenId, layer, tag };
      });
      const res = await saveAnnotations(batch.id, body);
      setSaved((prev) => new Map([...prev, ...changes]));
      setChanges(new Map());
      setLastSaved(new Date(res.savedAt).toLocaleTimeString());
    } catch (err) {
      setSaveError(errorMessage(err, "Could not save. Please try again."));
    } finally {
      setSaving(false);
    }
  };

  const goTo = (next: number) => {
    if (dirty && !window.confirm("You have unsaved changes on this page. Leave without saving?")) return;
    setPage(next);
  };

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const tokenCount = sentences.reduce((n, s) => n + s.tokens.length, 0);
  const canEdit = batch?.access === "edit";

  return (
    <>
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b px-4 py-3 sm:px-5">
        <div className="min-w-[12rem] flex-1">
          <h1 className="text-[15px] font-bold leading-[22.5px]">Annotation Grid</h1>
          <p className="pt-px text-[11px] text-muted-foreground">
            {project.name} · Batch: {batch?.name ?? "—"} · Annotator: {user?.name ?? "—"}
          </p>
        </div>
        {errors.length > 0 && (
          <AlertPill>
            {errors.length} BIOES {errors.length === 1 ? "error" : "errors"}
          </AlertPill>
        )}
        <div className="flex items-center gap-2 text-[12px] text-muted-foreground">
          Sentence:
          <Select value={sentenceId} onValueChange={setSentenceId} disabled={!data}>
            <SelectTrigger size="sm" aria-label="Sentence">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All</SelectItem>
              {(data ?? []).map((s) => (
                <SelectItem key={s.id} value={s.id}>
                  {s.id}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {pages > 1 && (
          <div className="flex items-center gap-1.5 text-[12px] text-muted-foreground">
            <Button variant="outline" size="sm" disabled={page <= 1 || !data} onClick={() => goTo(page - 1)}>
              Prev
            </Button>
            <span className="font-mono">
              {page}/{pages}
            </span>
            <Button variant="outline" size="sm" disabled={page >= pages || !data} onClick={() => goTo(page + 1)}>
              Next
            </Button>
          </div>
        )}
        <Button size="sm" onClick={save} disabled={!canEdit || !dirty || saving}>
          {saving ? "Saving…" : dirty ? `Save (${changes.size})` : "Save"}
        </Button>
      </header>
      {saveError && (
        <p role="alert" className="border-b bg-destructive/5 px-4 py-2 text-[12px] text-destructive sm:px-5">
          {saveError}
        </p>
      )}

      <EntityLegend entities={entities} hint="Click a cell to change its tag · Hover a red cell to see the error" />

      <div className="@container flex-1 overflow-auto">
        {data ? (
          <AnnotationGrid
            sentences={sentences}
            layers={layers}
            entities={entities}
            errors={errors}
            onTagChange={setTag}
          />
        ) : (
          <p
            role={loadError ? "alert" : "status"}
            className={`p-8 text-center text-[13px] ${loadError ? "text-destructive" : "text-muted-foreground"}`}
          >
            {loadError || "Loading sentences…"}
          </p>
        )}
      </div>

      <StatusBar
        tokenCount={tokenCount}
        errorCount={errors.length}
        lastSaved={lastSaved}
        info={`Tokenizer: ${project.tokenizer} · Mode: ${project.mode} (${project.layers} ${
          project.layers === 1 ? "layer" : "layers"
        })`}
      />
    </>
  );
}
