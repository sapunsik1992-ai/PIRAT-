"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { AuthCard, authInputClassName } from "@/app/components/AuthCard";

type ApiPayload = Record<string, unknown>;

async function readPayload(response: Response): Promise<ApiPayload> {
  const payload: unknown = await response.json();
  if (typeof payload === "object" && payload !== null && !Array.isArray(payload)) {
    return payload as ApiPayload;
  }
  return {};
}

function getErrorMessage(payload: ApiPayload) {
  if (typeof payload.detail === "string") {
    return payload.detail;
  }
  return Object.values(payload)
    .flatMap((value) => (Array.isArray(value) ? value : [value]))
    .filter((value): value is string => typeof value === "string")
    .join(" ");
}

export function PasswordResetForm() {
  const [email, setEmail] = useState("");
  const [requested, setRequested] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    setIsSubmitting(true);
    const formData = new FormData(event.currentTarget);
    const submittedEmail = String(formData.get("email"));

    try {
      const response = await fetch("/api/backend/auth/password-reset/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: submittedEmail }),
      });
      const payload = await readPayload(response);
      if (!response.ok) {
        setError(getErrorMessage(payload) || "Не удалось отправить запрос.");
        return;
      }
      setEmail(submittedEmail);
      setRequested(true);
      setMessage(
        "Если аккаунт существует, инструкция отправлена на почту. В локальном режиме письмо выводится в консоль backend.",
      );
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Не удалось связаться с сервером.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleConfirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    setIsSubmitting(true);
    const formData = new FormData(event.currentTarget);

    try {
      const response = await fetch("/api/backend/auth/password-reset/confirm/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          key: formData.get("key"),
          password: formData.get("password"),
        }),
      });
      const payload = await readPayload(response);
      if (!response.ok) {
        setError(getErrorMessage(payload) || "Не удалось изменить пароль.");
        return;
      }
      setMessage("Пароль изменён. Теперь можно войти в аккаунт.");
      setRequested(false);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Не удалось связаться с сервером.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthCard
      eyebrow="Безопасность аккаунта"
      title="Восстановление пароля"
      description="Запросите письмо, затем введите одноразовый ключ и новый пароль."
    >
      {requested ? (
        <form onSubmit={handleConfirm} className="space-y-4">
          <label className="block space-y-2 text-sm text-slate-300">
            <span>Ключ из письма для {email}</span>
            <input className={authInputClassName} name="key" autoComplete="one-time-code" required />
          </label>
          <label className="block space-y-2 text-sm text-slate-300">
            <span>Новый пароль</span>
            <input
              className={authInputClassName}
              name="password"
              type="password"
              minLength={8}
              autoComplete="new-password"
              required
            />
          </label>
          <button
            className="w-full rounded-full bg-cyan-500 px-5 py-3 font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isSubmitting}
            type="submit"
          >
            {isSubmitting ? "Сохраняем..." : "Изменить пароль"}
          </button>
        </form>
      ) : (
        <form onSubmit={handleRequest} className="space-y-4">
          <label className="block space-y-2 text-sm text-slate-300">
            <span>Email аккаунта</span>
            <input className={authInputClassName} name="email" type="email" autoComplete="email" required />
          </label>
          <button
            className="w-full rounded-full bg-cyan-500 px-5 py-3 font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isSubmitting}
            type="submit"
          >
            {isSubmitting ? "Отправляем..." : "Получить ключ"}
          </button>
        </form>
      )}

      {error ? (
        <p className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200" role="alert">
          {error}
        </p>
      ) : null}
      {message ? (
        <p className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200" role="status">
          {message}
        </p>
      ) : null}

      <p className="mt-6 border-t border-white/10 pt-5 text-sm text-slate-400">
        <Link href="/login" className="text-cyan-300 hover:text-cyan-200">
          Вернуться ко входу
        </Link>
      </p>
    </AuthCard>
  );
}
