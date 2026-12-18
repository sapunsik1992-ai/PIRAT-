"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState, useSyncExternalStore } from "react";
import { useParams } from "next/navigation";

import {
  getAuthTokenSnapshot,
  getServerAuthTokenSnapshot,
  subscribeToAuthToken,
} from "@/app/data/cart";
import {
  fetchOrderMessages,
  sendOrderMessage,
  type OrderMessage,
} from "@/app/data/orders";

export function OrderChat() {
  const params = useParams<{ id: string; shopId: string }>();
  const orderId = Number(params.id);
  const shopId = Number(params.shopId);
  const token = useSyncExternalStore(
    subscribeToAuthToken,
    getAuthTokenSnapshot,
    getServerAuthTokenSnapshot,
  );
  const [messages, setMessages] = useState<OrderMessage[]>([]);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [loadedToken, setLoadedToken] = useState("");
  const [sending, setSending] = useState(false);
  const validRoute =
    Number.isInteger(orderId) &&
    orderId > 0 &&
    Number.isInteger(shopId) &&
    shopId > 0;
  const loading = Boolean(token && loadedToken !== token);

  useEffect(() => {
    if (!validRoute || !token) {
      return;
    }

    let active = true;
    let isRefreshing = false;
    const refresh = async (initial: boolean) => {
      if (isRefreshing) {
        return;
      }
      isRefreshing = true;
      try {
        const loadedMessages = await fetchOrderMessages(token, orderId, shopId);
        if (active) {
          setMessages(loadedMessages);
          setError("");
        }
      } catch (requestError) {
        if (active) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "Не удалось обновить чат.",
          );
        }
      } finally {
        isRefreshing = false;
        if (active && initial) {
          setLoadedToken(token);
        }
      }
    };

    void refresh(true);
    const timer = window.setInterval(() => void refresh(false), 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [orderId, shopId, token, validRoute]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = text.trim();
    if (!token || !message || sending) {
      return;
    }
    setSending(true);
    setError("");
    try {
      await sendOrderMessage(token, orderId, shopId, message);
      setText("");
      setMessages(await fetchOrderMessages(token, orderId, shopId));
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Не удалось отправить сообщение.",
      );
    } finally {
      setSending(false);
    }
  }

  return (
    <main className="flex-1 bg-slate-950 px-4 py-12 text-white sm:px-6 lg:px-8">
      <div className="mx-auto max-w-3xl">
        <header className="chat-hero mb-6 flex items-center justify-between gap-4 rounded-3xl border border-cyan-400/20 p-5 sm:p-6">
          <div>
            <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">
              Заказ #{orderId}
            </p>
            <h1 className="mt-2 text-3xl font-bold">Чат по заказу</h1>
          </div>
          <Link href="/orders" className="rounded-full border border-white/10 px-4 py-2 text-sm hover:bg-white/5">
            К заказам
          </Link>
        </header>

        {!validRoute ? (
          <p className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-rose-200" role="alert">
            Ссылка на чат содержит неверный идентификатор.
          </p>
        ) : !token ? (
          <div className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300">
            Войдите в аккаунт, чтобы открыть чат.{" "}
            <Link href="/login" className="text-cyan-300 underline">Войти</Link>
          </div>
        ) : loading ? (
          <p className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300" role="status">
            Загружаем чат...
          </p>
        ) : (
          <>
            <p className="mb-4 rounded-xl border border-white/10 bg-slate-900 px-4 py-3 text-sm text-slate-300">
              Здесь обсуждается только заказ #{orderId} с этим продавцом. Обновление сообщений происходит автоматически.
            </p>
            <p className="mb-4 rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-sm text-cyan-100" role="note">
              Чтобы подтвердить заказ, отправьте продавцу код заказа из письма. После проверки продавец ответит здесь и передаст данные покупки и инструкции.
            </p>
            <p className="mb-4 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-100" role="note">
              Не отправляйте сюда пароли, коды входа или 2FA, ключи сессии/API и платёжные данные. Разрешённый код заказа из письма используется только для подтверждения этой покупки.
            </p>
            {error ? (
              <p className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200" role="alert">
                {error}
              </p>
            ) : null}
            <section className="rounded-2xl border border-white/10 bg-slate-900 p-4 sm:p-6">
              <div className="mb-5 max-h-[55vh] min-h-64 space-y-3 overflow-y-auto" aria-live="polite">
                {messages.length === 0 ? (
                  <p className="py-8 text-center text-sm text-slate-400">
                    Сообщений пока нет. Напишите продавцу по этому заказу.
                  </p>
                ) : (
                  messages.map((message) => (
                    <div
                      key={message.id}
                      className={`flex ${message.isMine ? "justify-end" : "justify-start"}`}
                    >
                      <article
                        className={`max-w-[85%] rounded-2xl px-4 py-3 ${
                          message.isMine
                            ? "bg-cyan-500 text-slate-950"
                            : "border border-white/10 bg-slate-800 text-slate-100"
                        }`}
                      >
                        <p className="mb-1 text-[11px] opacity-70">
                          {message.isMine ? "Вы" : "Собеседник"} ·{" "}
                          {new Date(message.createdAt).toLocaleString("ru-RU")}
                        </p>
                        <p className="whitespace-pre-wrap break-words text-sm">{message.text}</p>
                      </article>
                    </div>
                  ))
                )}
              </div>
              <form onSubmit={handleSubmit} className="border-t border-white/10 pt-4">
                <label htmlFor="order-message" className="sr-only">Сообщение</label>
                <textarea
                  id="order-message"
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  maxLength={4000}
                  rows={3}
                  placeholder="Напишите сообщение по заказу..."
                  className="w-full resize-y rounded-xl border border-white/10 bg-slate-950 px-4 py-3 text-sm text-white outline-none focus:border-cyan-400"
                />
                <div className="mt-3 flex items-center justify-between gap-3">
                  <p className="text-xs text-slate-500">До 4000 символов</p>
                  <button
                    type="submit"
                    disabled={!text.trim() || sending}
                    className="rounded-full bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {sending ? "Отправляем..." : "Отправить"}
                  </button>
                </div>
              </form>
            </section>
          </>
        )}
      </div>
    </main>
  );
}
