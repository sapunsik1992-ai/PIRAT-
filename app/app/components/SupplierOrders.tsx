"use client";

import Link from "next/link";
import {
  type FormEvent,
  useEffect,
  useState,
  useSyncExternalStore,
} from "react";

import {
  getAuthTokenSnapshot,
  getServerAuthTokenSnapshot,
  subscribeToAuthToken,
} from "@/app/data/cart";
import {
  fetchSupplierOrders,
  type SupplierOrder,
  verifyOrderCode,
} from "@/app/data/orders";

const formatPrice = (value: number) =>
  new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 2,
  }).format(value);

export function SupplierOrders() {
  const token = useSyncExternalStore(
    subscribeToAuthToken,
    getAuthTokenSnapshot,
    getServerAuthTokenSnapshot,
  );
  const [orders, setOrders] = useState<SupplierOrder[]>([]);
  const [loadedToken, setLoadedToken] = useState("");
  const [error, setError] = useState("");
  const [verificationCodes, setVerificationCodes] = useState<
    Record<string, string>
  >({});
  const [verificationErrors, setVerificationErrors] = useState<
    Record<string, string>
  >({});
  const [verifyingOrderKey, setVerifyingOrderKey] = useState<string | null>(null);
  const loading = Boolean(token && loadedToken !== token);

  useEffect(() => {
    if (!token) {
      return;
    }

    let active = true;
    fetchSupplierOrders(token)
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
              : "Не удалось загрузить заказы продавца.",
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

  async function handleCodeVerification(
    event: FormEvent<HTMLFormElement>,
    order: SupplierOrder,
  ) {
    event.preventDefault();
    const key = `${order.id}:${order.shopId}`;
    const code = verificationCodes[key]?.trim();
    if (!token || !code || verifyingOrderKey !== null) {
      return;
    }

    setVerifyingOrderKey(key);
    setVerificationErrors((current) => ({ ...current, [key]: "" }));
    try {
      await verifyOrderCode(token, order.id, order.shopId, code);
      setOrders((current) =>
        current.map((item) =>
          item.id === order.id
            ? { ...item, verificationCodeVerified: true }
            : item,
        ),
      );
      setVerificationCodes((current) => ({ ...current, [key]: "" }));
    } catch (requestError) {
      setVerificationErrors((current) => ({
        ...current,
        [key]:
          requestError instanceof Error
            ? requestError.message
            : "Не удалось проверить код заказа.",
      }));
    } finally {
      setVerifyingOrderKey(null);
    }
  }

  return (
    <main className="flex-1 bg-slate-950 px-4 py-12 text-white sm:px-6 lg:px-8">
      <div className="mx-auto max-w-4xl">
        <header className="mb-8 flex items-center justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">Продавцу</p>
            <h1 className="mt-2 text-3xl font-bold">Заказы покупателей</h1>
          </div>
          <Link href="/" className="rounded-full border border-white/10 px-4 py-2 text-sm hover:bg-white/5">
            В каталог
          </Link>
        </header>

        {!token ? (
          <div className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300">
            Войдите в аккаунт продавца, чтобы открыть заказы.{" "}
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
          <p className="rounded-2xl border border-dashed border-white/15 bg-slate-900 p-8 text-center text-slate-300">
            Заказов пока нет.
          </p>
        ) : (
          <div className="space-y-5">
            {orders.map((order) => {
              const orderKey = `${order.id}:${order.shopId}`;
              return (
              <article key={orderKey} className="rounded-2xl border border-white/10 bg-slate-900 p-6">
                <div className="flex flex-wrap justify-between gap-3">
                  <div>
                    <h2 className="text-xl font-semibold">Заказ #{order.id}</h2>
                    <p className="mt-1 text-sm text-cyan-200">
                      Магазин: {order.shopName}
                    </p>
                    <p className="mt-1 text-sm text-slate-400">
                      Покупатель: {order.customer}
                    </p>
                    <p className="mt-1 text-sm text-slate-500">
                      {new Date(order.createdAt).toLocaleString("ru-RU")}
                    </p>
                  </div>
                  <p className="font-semibold">{formatPrice(order.total)}</p>
                </div>
                <ul className="mt-4 space-y-2 border-t border-white/10 pt-4 text-sm text-slate-300">
                  {order.items.map((item, index) => (
                    <li key={`${item.product}-${index}`} className="flex justify-between gap-4">
                      <span>
                        {item.product} × {item.quantity}
                        {item.purchaseOption ? (
                          <span className="block text-xs text-cyan-200">
                            Вариант: {item.purchaseOption.label}
                          </span>
                        ) : null}
                      </span>
                      <span>{formatPrice(item.price * item.quantity)}</span>
                    </li>
                  ))}
                </ul>
                {order.verificationRequired ? (
                  <section className="mt-5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
                    {order.verificationCodeVerified ? (
                      <p className="text-sm font-medium text-emerald-200">
                        Код заказа проверен. Можно продолжать общение с покупателем.
                      </p>
                    ) : (
                      <>
                        <p className="mb-3 text-sm text-amber-100">
                          Попросите покупателя отправить код из письма в чате заказа.
                          Введите полученный код здесь для проверки; до этого ответ продавца
                          в чате заблокирован.
                        </p>
                        <form
                          onSubmit={(event) => handleCodeVerification(event, order)}
                          className="flex flex-col gap-2 sm:flex-row"
                        >
                          <label className="sr-only" htmlFor={`order-code-${orderKey}`}>
                            Код подтверждения заказа
                          </label>
                          <input
                            id={`order-code-${orderKey}`}
                            value={verificationCodes[orderKey] ?? ""}
                            onChange={(event) =>
                              setVerificationCodes((current) => ({
                                ...current,
                                [orderKey]: event.target.value,
                              }))
                            }
                            autoComplete="off"
                            maxLength={11}
                            placeholder="ABCDE-FGHIJ"
                            className="min-w-0 flex-1 rounded-xl border border-white/10 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-cyan-400"
                          />
                          <button
                            type="submit"
                            disabled={
                              !verificationCodes[orderKey]?.trim() ||
                              verifyingOrderKey !== null
                            }
                            className="rounded-full bg-cyan-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {verifyingOrderKey === orderKey
                              ? "Проверяем..."
                              : "Проверить код"}
                          </button>
                        </form>
                        {verificationErrors[orderKey] ? (
                          <p className="mt-2 text-sm text-rose-200" role="alert">
                            {verificationErrors[orderKey]}
                          </p>
                        ) : null}
                      </>
                    )}
                  </section>
                ) : null}
                <Link
                  href={`/orders/${order.id}/chat/${order.shopId}`}
                  className="mt-5 inline-block rounded-full bg-cyan-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-cyan-400"
                >
                  Открыть чат с покупателем
                </Link>
              </article>
              );
            })}
          </div>
        )}
      </div>
    </main>
  );
}
