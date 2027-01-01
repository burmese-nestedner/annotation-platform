import { useEffect, useState } from "react";
import { Navigate, Outlet, useLocation, useParams } from "react-router-dom";
import Sidebar from "./Sidebar";
import { AnnotateIcon, Menu } from "../icons";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/auth/AuthContext";
import { errorMessage } from "@/api/client";
import { getProject, toProject } from "@/api/projects";
import type { Project } from "@/types/project";

export default function ProjectLayout() {
  const { projectId = "" } = useParams();
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const { user, signOut } = useAuth();
  useEffect(() => setMenuOpen(false), [pathname]);

  const id = Number(projectId);
  const [project, setProject] = useState<Project | null>(null);
  const [loadError, setLoadError] = useState("");
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    if (!Number.isInteger(id) || id <= 0) {
      setMissing(true);
      return;
    }
    let live = true;
    setProject(null);
    setLoadError("");
    getProject(id)
      .then((p) => live && setProject(toProject(p)))
      .catch((err) => {
        if (!live) return;
        const status = (err as { response?: { status?: number } }).response?.status;
        if (status === 404 || status === 403) setMissing(true);
        else setLoadError(errorMessage(err, "Could not load the project."));
      });
    return () => {
      live = false;
    };
  }, [id]);

  if (missing || !user) return <Navigate to="/" replace />;
  if (!project) {
    return (
      <p
        role={loadError ? "alert" : "status"}
        className={`p-8 text-center text-[13px] ${loadError ? "text-destructive" : "text-muted-foreground"}`}
      >
        {loadError || "Loading project…"}
      </p>
    );
  }

  return (
    <div className="flex h-dvh overflow-hidden">
      {menuOpen && (
        <div className="fixed inset-0 z-30 bg-foreground/30 md:hidden" onClick={() => setMenuOpen(false)} />
      )}
      <Sidebar
        project={project}
        user={{ ...user, role: project.role ?? undefined }}
        onSignOut={signOut}
        className={`fixed inset-y-0 left-0 z-40 transition-transform md:static md:translate-x-0 ${
          menuOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      />
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2.5 border-b px-4 py-2 md:hidden">
          <Button variant="outline" size="icon" aria-label="Open menu" onClick={() => setMenuOpen(true)}>
            <Menu size={15} strokeWidth={1.5} />
          </Button>
          <span className="inline-flex size-6 items-center justify-center rounded-6 bg-primary">
            <AnnotateIcon size={13} strokeWidth={1.5} color="white" />
          </span>
          <span className="truncate text-[13px] font-bold">{project.name}</span>
        </div>
        <Outlet context={{ project }} />
      </main>
    </div>
  );
}
