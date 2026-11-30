import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { MIN_PASSWORD } from "@/api/auth";
import { errorMessage } from "@/api/client";
import AuthCard, { authButton, authInput } from "@/components/auth/AuthCard";
import { useAuth } from "@/components/auth/AuthContext";
import { Field, REQUIRED_MSG, fieldBase, fieldError } from "@/components/projects/FormField";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import PasswordInput from "@/components/auth/PasswordInput";
import { cn } from "@/lib/utils";

interface Form {
  name: string;
  email: string;
  password: string;
  confirm: string;
}

function validate(f: Form): Partial<Record<keyof Form, string>> {
  const e: Partial<Record<keyof Form, string>> = {};
  if (!f.name.trim()) e.name = REQUIRED_MSG;
  const email = f.email.trim();
  if (!email) e.email = REQUIRED_MSG;
  else if (!/^[^@\s]+@[^@\s]+$/.test(email)) e.email = "Enter a valid email address.";
  if (!f.password) e.password = REQUIRED_MSG;
  else if (f.password.length < MIN_PASSWORD) e.password = `Use at least ${MIN_PASSWORD} characters.`;
  if (!f.confirm) e.confirm = REQUIRED_MSG;
  else if (f.confirm !== f.password) e.confirm = "Passwords don't match.";
  return e;
}

export default function RegisterPage() {
  const navigate = useNavigate();
  const { signUp } = useAuth();
  const [form, setForm] = useState<Form>({ name: "", email: "", password: "", confirm: "" });
  const [submitted, setSubmitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState("");
  const [emailTaken, setEmailTaken] = useState("");

  const errors = submitted ? validate(form) : {};
  if (!errors.email && emailTaken && emailTaken === form.email.trim().toLowerCase()) {
    errors.email = "This email is already registered.";
  }

  const set = (key: keyof Form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitted(true);
    setServerError("");
    if (Object.keys(validate(form)).length > 0) return;
    setBusy(true);
    try {
      await signUp(form.name.trim(), form.email.trim(), form.password);
      navigate("/", { replace: true });
    } catch (err) {
      const status = (err as { response?: { status?: number } }).response?.status;
      if (status === 409) setEmailTaken(form.email.trim().toLowerCase());
      else setServerError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const input = (key: keyof Form) => cn(fieldBase, authInput, errors[key] && fieldError);

  return (
    <AuthCard
      title="Create account"
      subtitle="Create your account to continue."
      onSubmit={onSubmit}
      error={serverError}
      gap="16"
      footer={
        <>
          <Button type="submit" disabled={busy} className={cn(authButton, "mt-0.5")}>
            {busy ? "Creating account…" : "Create Account →"}
          </Button>
          <p className="text-center text-[12px] leading-[18px] text-muted-foreground">
            Already have an account?{" "}
            <Link to="/login" className="font-bold text-primary hover:underline">
              Sign in
            </Link>
          </p>
        </>
      }
    >
      <Field id="register-name" label="Full Name" error={errors.name}>
        <Input
          id="register-name"
          autoComplete="name"
          autoFocus
          maxLength={100}
          value={form.name}
          onChange={set("name")}
          placeholder="Your full name"
          aria-invalid={!!errors.name}
          className={input("name")}
        />
      </Field>
      <Field id="register-email" label="Email" error={errors.email}>
        <Input
          id="register-email"
          type="email"
          autoComplete="email"
          maxLength={255}
          value={form.email}
          onChange={set("email")}
          placeholder="you@example.com"
          aria-invalid={!!errors.email}
          className={input("email")}
        />
      </Field>
      <Field id="register-password" label="Password" error={errors.password}>
        <PasswordInput
          id="register-password"
          autoComplete="new-password"
          maxLength={128}
          value={form.password}
          onChange={set("password")}
          placeholder={`Min. ${MIN_PASSWORD} chars`}
          aria-invalid={!!errors.password}
          className={input("password")}
        />
      </Field>
      <Field id="register-confirm" label="Confirm" error={errors.confirm}>
        <PasswordInput
          id="register-confirm"
          autoComplete="new-password"
          maxLength={128}
          value={form.confirm}
          onChange={set("confirm")}
          placeholder="Confirm Password"
          aria-invalid={!!errors.confirm}
          className={input("confirm")}
        />
      </Field>
    </AuthCard>
  );
}
