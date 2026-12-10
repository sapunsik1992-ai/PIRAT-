"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";

import {
  getAuthTokenSnapshot,
  getServerAuthTokenSnapshot,
  subscribeToAuthToken,
} from "@/app/data/cart";
import { fetchOrders, type StoreOrder } from "@/app/data/orders";

const stateLabels: Record<string, string> = {
  new: "Новый",
  confirmed: "Подтверждён",
  assembled: "Собран",
  sent: "Отправлен",
  delivered: "Доставлен",
  canceled: "Отменён",
};

const formatPrice = (value: number) =>
  new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 2,
  }).format(value);

export function OrderHistory() {
  const token = useSyncExternalStore(
    subscribeToAuthToken,
    getAuthTokenSnapshot,
    getServerAuthTokenSnapshot,
  );
  const [orders, setOrders] = useState<StoreOrder[]>([]);
  const [error, setError] = useState("");
  const [loadedToken, setLoadedToken] = useState("");
  const loading = Boolean(token && loadedToken !== token);

  useEffect(() => {
    if (!token) {
      return;
    }

    let active = true;
    fetchOrders(token)
      .then((loadedOrders) => {
        if (active) {
          setOrders(loadedOrders);
          setError("");
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "Не удалось загрузить заказы.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setLoadedToken(token);
        }
      });

    return () => {
      active = false;
    };
  }, [token]);

  return (
    <main className="flex-1 bg-slate-950 px-4 py-12 text-white sm:px-6 lg:px-8">
      <div className="mx-auto max-w-4xl">
        <header className="mb-8 flex items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">Покупки</p>
            <h1 className="mt-2 text-3xl font-bold">Мои заказы</h1>
          </div>
          <Link href="/" className="rounded-full border border-white/10 px-4 py-2 text-sm hover:bg-white/5">
            В каталог
          </Link>
        </header>

        {!token ? (
          <div className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300">
            Войдите в аккаунт, чтобы посмотреть свои заказы.{" "}
            <Link href="/login" className="text-cyan-300 underline">Войти</Link>
          </div>
        ) : loading ? (
          <p className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300" role="status">
            Загружаем заказы...
          </p>
        ) : error ? (
          <p className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-rose-200" role="alert">
            {error}
          </p>
        ) : orders.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/15 bg-slate-900 p-8 text-center text-slate-300">
            Заказов пока нет.{" "}
            <Link href="/" className="text-cyan-300 underline">Перейти в каталог</Link>
          </div>
        ) : (
          <div className="space-y-5">
            {orders.map((order) => {
              const shops = Array.from(
                new Map(order.items.map((item) => [item.shopId, item.shop])).entries(),
              );
              return (
                <article key={order.id} className="rounded-2xl border border-white/10 bg-slate-900 p-6">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-xl font-semibold">Заказ #{order.id}</h2>
                      <p className="mt-1 text-sm text-slate-400">
                        {new Date(order.createdAt).toLocaleString("ru-RU")}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm text-cyan-200">{stateLabels[order.state] ?? order.state}</p>
                      <p className="mt-1 font-semibold">{formatPrice(order.total)}</p>
                    </div>
                  </div>
                  <ul className="mt-4 space-y-2 border-t border-white/10 pt-4 text-sm text-slate-300">
                    {order.items.map((item) => (
                      <li key={item.id} className="flex justify-between gap-4">
                        <span>
                          {item.name} × {item.quantity}
                          {item.purchaseOption ? (
                            <span className="block text-xs text-cyan-200">
                              Вариант: {item.purchaseOption.label}
                            </span>
                          ) : null}
                        </span>
                        <span className="text-slate-400">{item.shop}</span>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-5 flex flex-wrap gap-3">
                    {shops.map(([shopId, shopName]) => (
                      <Link
                        key={shopId}
                        href={`/orders/${order.id}/chat/${shopId}`}
                        className="rounded-full bg-cyan-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-cyan-400"
                      >
                        Чат: {shopName}
                      </Link>
                    ))}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </main>
  );
}
