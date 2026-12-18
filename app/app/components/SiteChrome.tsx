"use client";

import Link from "next/link";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";

import {
  clearAuthToken,
  getAuthTokenSnapshot,
  getServerAuthTokenSnapshot,
  subscribeToAuthToken,
} from "@/app/data/cart";

type UserProfile = {
  email: string;
  userType: "buyer" | "shop";
  isStaff: boolean;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseUserProfile(value: unknown): UserProfile {
  if (
    !isRecord(value) ||
    typeof value.email !== "string" ||
    (value.user_type !== "buyer" && value.user_type !== "shop") ||
    typeof value.is_staff !== "boolean"
  ) {
    throw new Error("Сервер вернул профиль пользователя с неверным форматом.");
  }

  return {
    email: value.email,
    userType: value.user_type,
    isStaff: value.is_staff,
  };
}

export function SiteHeader() {
  const router = useRouter();
  const token = useSyncExternalStore(
    subscribeToAuthToken,
    getAuthTokenSnapshot,
    getServerAuthTokenSnapshot,
  );
  const [profile, setProfile] = useState<{ token: string; user: UserProfile } | null>(
    null,
  );
  const [profileError, setProfileError] = useState<{
    token: string;
    message: string;
  } | null>(null);

  useEffect(() => {
    if (!token) {
      return;
    }

    let active = true;
    fetch("/api/backend/auth/me/", {
      headers: { Authorization: `Token ${token}` },
      cache: "no-store",
    })
      .then(async (response) => {
        const payload: unknown = await response.json();
        if (!response.ok) {
          const detail =
            isRecord(payload) && typeof payload.detail === "string"
              ? payload.detail
              : `Не удалось загрузить профиль (HTTP ${response.status}).`;
          throw new Error(detail);
        }
        return parseUserProfile(payload);
      })
      .then((user) => {
        if (active) {
          setProfile({ token, user });
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setProfileError({
            token,
            message:
              error instanceof Error
                ? error.message
                : "Не удалось загрузить меню пользователя.",
          });
        }
      });

    return () => {
      active = false;
    };
  }, [token]);

  const currentUser = profile?.token === token ? profile.user : null;
  const currentProfileError =
    profileError?.token === token ? profileError.message : "";

  function signOut() {
    clearAuthToken();
    router.replace("/");
  }

  return (
    <header className="site-header sticky top-0 z-30 border-b border-white/10 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex min-w-0 items-center gap-3">
          <Image
            src="/assets/pirat-logo.jpg"
            alt="Pirat"
            width={112}
            height={63}
            priority
            className="h-14 w-24 shrink-0 rounded-lg object-contain sm:h-16 sm:w-28"
          />
          <span className="max-w-52 text-sm font-semibold leading-5 text-white sm:text-base">
            Цифровые подписки и аккаунты
          </span>
        </Link>

        {token ? (
          <div className="flex flex-wrap items-center justify-end gap-3 text-sm">
            {currentUser ? (
              <>
                <nav
                  aria-label="Основное меню"
                  className="flex flex-wrap items-center gap-3 text-slate-300"
                >
                  <Link href="/" className="hover:text-white">
                    Каталог
                  </Link>
                  <Link href="/orders" className="hover:text-white">
                    История заказов
                  </Link>
                  {currentUser.userType === "shop" || currentUser.isStaff ? (
                    <Link href="/seller/orders" className="hover:text-white">
                      Заказы продавца
                    </Link>
                  ) : null}
                </nav>
                <span className="hidden text-slate-400 lg:inline">
                  {currentUser.email}
                </span>
              </>
            ) : currentProfileError ? (
              <p className="max-w-sm text-rose-200" role="alert">
                {currentProfileError}
              </p>
            ) : (
              <span className="text-slate-400" role="status">
                Загружаем меню...
              </span>
            )}
            <button
              type="button"
              onClick={signOut}
              className="rounded-full border border-white/15 px-4 py-2 text-white hover:bg-white/5"
            >
              Выйти
            </button>
          </div>
        ) : (
          <nav aria-label="Вход в аккаунт" className="flex items-center gap-3">
            <Link
              href="/login"
              className="rounded-full border border-white/15 px-4 py-2 text-sm text-white hover:bg-white/5"
            >
              Вход
            </Link>
            <Link
              href="/register"
              className="rounded-full bg-cyan-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-cyan-400"
            >
              Регистрация
            </Link>
          </nav>
        )}
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t border-white/10 bg-slate-950">
      <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-8 text-sm text-slate-400 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
        <p>Pirat — цифровые товары и сопровождение заказа.</p>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <Link href="/admin" className="hover:text-white">
            Админка
          </Link>
        </div>
      </div>
    </footer>
  );
}
