import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { errorMessage } from "@/api/client";
import AuthCard, { authButton, authInput } from "@/components/auth/AuthCard";
import { useAuth } from "@/components/auth/AuthContext";
import { Field, REQUIRED_MSG, fieldBase, fieldError } from "@/components/projects/FormField";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import PasswordInput from "@/components/auth/PasswordInput";
import { cn } from "@/lib/utils";

export default function LoginPage() {
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const { signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState("");
  const [forgotNote, setForgotNote] = useState(false);

  const errors = submitted
    ? { email: email.trim() ? undefined : REQUIRED_MSG, password: password ? undefined : REQUIRED_MSG }
    : {};

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitted(true);
    setServerError("");
    if (!email.trim() || !password) return;
    setBusy(true);
    try {
      await signIn(email.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setServerError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthCard
      title="Welcome!"
      subtitle="Enter your email and password to continue."
      onSubmit={onSubmit}
      error={serverError}
      footer={
        <>
          <Button type="submit" disabled={busy} className={authButton}>
            {busy ? "Signing in…" : "Sign In →"}
          </Button>
          <p className="text-center text-[12px] leading-[18px] text-muted-foreground">
            No account?{" "}
            <Link to="/register" className="font-bold text-primary hover:underline">
              Register here
            </Link>
          </p>
        </>
      }
    >
      <Field id="login-email" label="Email" error={errors.email}>
        <Input
          id="login-email"
          type="email"
          autoComplete="email"
          autoFocus
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@example.com"
          aria-invalid={!!errors.email}
          className={cn(fieldBase, authInput, errors.email && fieldError)}
        />
      </Field>

      <div className="flex flex-col">
        <div className="flex items-center justify-between pb-[7px]">
          <label
            htmlFor="login-password"
            className="text-[11px] font-semibold uppercase leading-[16.5px] tracking-[0.77px] text-muted-foreground"
          >
            Password
          </label>
          <button
            type="button"
            onClick={() => setForgotNote(true)}
            className="text-[11px] leading-[16.5px] text-primary hover:underline"
          >
            Forgot password?
          </button>
        </div>
        <PasswordInput
          id="login-password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="••••••••"
          aria-invalid={!!errors.password}
          className={cn(fieldBase, authInput, errors.password && fieldError)}
        />
        {errors.password && <p className="mt-1 text-[11px] leading-[16.5px] text-destructive">{errors.password}</p>}
        {forgotNote && (
          <p className="mt-1 text-[11px] leading-[16.5px] text-muted-foreground">
            Password reset isn't available yet. Ask the project owner for help.
          </p>
        )}
      </div>
    </AuthCard>
  );
}
