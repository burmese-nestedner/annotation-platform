import type { FormEvent, ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "./AuthContext";

interface AuthCardProps {
  title: string;
  subtitle: string;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  error?: string; // server error shown above the button
  children: ReactNode;
  footer: ReactNode;
  gap?: "16" | "18";
}

/** Centred card used by Sign in and Register (Figma 16:412, 18:838). */
export default function AuthCard({ title, subtitle, onSubmit, error, children, footer, gap = "18" }: AuthCardProps) {
  const { status } = useAuth();
  if (status === "signed-in") return <Navigate to="/" replace />;

  return (
    <div className="flex min-h-dvh items-center justify-center bg-white px-4 py-10">
      <div className="w-full max-w-[380px] overflow-hidden rounded-[16px] border border-border bg-white shadow-[0_8px_32px_rgba(0,0,0,0.14)]">
        <form
          noValidate
          onSubmit={onSubmit}
          className={gap === "18" ? "flex flex-col gap-[18px] px-8 pb-8 pt-7" : "flex flex-col gap-4 px-8 pb-8 pt-7"}
        >
          <div className="flex flex-col items-center text-center">
            <h1 className="text-[18px] font-bold leading-[27px]">{title}</h1>
            <p className="pt-1 text-[12px] leading-[18px] text-muted-foreground">{subtitle}</p>
          </div>
          {children}
          {error && (
            <p
              role="alert"
              className="rounded-8 bg-destructive/10 px-3 py-2 text-[12px] leading-[18px] text-destructive"
            >
              {error}
            </p>
          )}
          {footer}
        </form>
      </div>
    </div>
  );
}

export const authInput = "h-[42px] px-3.5";
export const authButton =
  "h-11 w-full rounded-[9px] text-[13px] font-bold leading-[19.5px] tracking-[0.26px] disabled:opacity-60";
