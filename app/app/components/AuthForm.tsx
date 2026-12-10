"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { mergeGuestCart, saveAuthToken } from "@/app/data/cart";
import { AuthCard, authInputClassName } from "@/app/components/AuthCard";

type AuthMode = "login" | "register";
type ApiPayload = Record<string, unknown>;

async function readPayload(response: Response): Promise<ApiPayload> {
  const payload: unknown = await response.json();
  if (typeof payload === "object" && payload !== null && !Array.isArray(payload)) {
    return payload as ApiPayload;
  }
  return {};
}

function getErrorMessage(payload: ApiPayload, fallback: string) {
  if (typeof payload.detail === "string") {
    return payload.detail;
  }

  const messages = Object.entries(payload).flatMap(([field, value]) => {
    if (typeof value === "string") {
      return [`${field}: ${value}`];
    }
    if (Array.isArray(value)) {
      return value
        .filter((message): message is string => typeof message === "string")
        .map((message) => `${field}: ${message}`);
    }
    return [];
  });

  return messages.join(" ") || fallback;
}

export function AuthForm({ mode }: { mode: AuthMode }) {
  const router = useRouter();
  const isRegister = mode === "register";
  const [awaitingConfirmation, setAwaitingConfirmation] = useState(false);
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    setIsSubmitting(true);

    const formData = new FormData(event.currentTarget);
    const requestBody = isRegister
      ? {
          email: formData.get("email"),
          password: formData.get("password"),
          first_name: formData.get("first_name"),
          last_name: formData.get("last_name"),
        }
      : {
          email: formData.get("email"),
          password: formData.get("password"),
        };

    try {
      const response = await fetch(
        `/api/backend/auth/${isRegister ? "register" : "login"}/`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(requestBody),
        },
      );
      const payload = await readPayload(response);

      if (!response.ok) {
        setError(getErrorMessage(payload, "Не удалось выполнить запрос."));
        return;
      }

      if (isRegister) {
        setEmail(String(requestBody.email));
        setAwaitingConfirmation(true);
        setMessage(
          "Регистрация создана. Проверьте письмо и введите ключ подтверждения ниже.",
        );
        return;
      }

      if (typeof payload.token !== "string") {
        setError("Сервер не вернул токен авторизации.");
        return;
      }

      await mergeGuestCart(payload.token);
      saveAuthToken(payload.token);
      router.push("/");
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

  async function handleConfirmation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    setIsSubmitting(true);

    const formData = new FormData(event.currentTarget);

    try {
      const response = await fetch("/api/backend/auth/confirm/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: formData.get("key") }),
      });
      const payload = await readPayload(response);

      if (!response.ok) {
        setError(getErrorMessage(payload, "Не удалось подтвердить email."));
        return;
      }

      if (typeof payload.token !== "string") {
        setError("Сервер не вернул токен авторизации.");
        return;
      }

      await mergeGuestCart(payload.token);
      saveAuthToken(payload.token);
      setMessage("Email подтверждён. Выполняется вход...");
      router.push("/");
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
      eyebrow={isRegister ? "Новый аккаунт" : "Личный кабинет"}
      title={isRegister ? "Регистрация" : "Вход в аккаунт"}
      description={
        isRegister
          ? "Создайте аккаунт, чтобы оформлять заказы и отслеживать их статус."
          : "Войдите, чтобы открыть доступные разделы аккаунта и историю заказов."
      }
    >
      {awaitingConfirmation ? (
        <form onSubmit={handleConfirmation} className="space-y-4">
          <label className="block space-y-2 text-sm text-slate-300">
            <span>Ключ из письма для {email}</span>
            <input
              className={authInputClassName}
              name="key"
              autoComplete="one-time-code"
              required
            />
          </label>
          <p className="text-sm leading-6 text-slate-400">
            В локальном режиме письмо отображается в окне PowerShell с запущенным
            backend-сервером.
          </p>
          <button
            className="w-full rounded-full bg-cyan-500 px-5 py-3 font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isSubmitting}
            type="submit"
          >
            {isSubmitting ? "Подтверждаем..." : "Подтвердить email"}
          </button>
        </form>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {isRegister ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block space-y-2 text-sm text-slate-300">
                <span>Имя</span>
                <input className={authInputClassName} name="first_name" autoComplete="given-name" required />
              </label>
              <label className="block space-y-2 text-sm text-slate-300">
                <span>Фамилия</span>
                <input className={authInputClassName} name="last_name" autoComplete="family-name" required />
              </label>
            </div>
          ) : null}
          <label className="block space-y-2 text-sm text-slate-300">
            <span>Email</span>
            <input
              className={authInputClassName}
              name="email"
              type="email"
              autoComplete="email"
              required
            />
          </label>
          <label className="block space-y-2 text-sm text-slate-300">
            <span>Пароль</span>
            <input
              className={authInputClassName}
              name="password"
              type="password"
              minLength={isRegister ? 8 : undefined}
              autoComplete={isRegister ? "new-password" : "current-password"}
              required
            />
          </label>
          {!isRegister ? (
            <div className="text-right">
              <Link href="/password-reset" className="text-sm text-cyan-300 hover:text-cyan-200">
                Забыли пароль?
              </Link>
            </div>
          ) : null}
          <button
            className="w-full rounded-full bg-cyan-500 px-5 py-3 font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isSubmitting}
            type="submit"
          >
            {isSubmitting
              ? "Отправляем..."
              : isRegister
                ? "Создать аккаунт"
                : "Войти"}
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

      <div className="mt-6 border-t border-white/10 pt-5 text-sm text-slate-400">
        {isRegister ? (
          <p>
            Уже есть аккаунт?{" "}
            <Link href="/login" className="text-cyan-300 hover:text-cyan-200">
              Войти
            </Link>
          </p>
        ) : (
          <p>
            Нет аккаунта?{" "}
            <Link href="/register" className="text-cyan-300 hover:text-cyan-200">
              Зарегистрироваться
            </Link>
          </p>
        )}
      </div>
    </AuthCard>
  );
}
