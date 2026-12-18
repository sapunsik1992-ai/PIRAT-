"use client";

import Link from "next/link";
import Image from "next/image";
import {
  type FormEvent,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
} from "react";

import {
  addBasketItem,
  CART_CHANGE_EVENT,
  CART_STORAGE_KEY,
  deleteBasketItem,
  fetchBasket,
  getAuthTokenSnapshot,
  getServerAuthTokenSnapshot,
  subscribeToAuthToken,
  updateBasketItem,
} from "@/app/data/cart";
import {
  fetchProducts,
  type Product,
  type PurchaseOption,
} from "@/app/data/products";

type CartItem = Product & {
  basketItemId?: number;
  quantity: number;
  selectedPurchaseOption?: PurchaseOption | null;
};

function sameCartLine(left: CartItem, right: CartItem) {
  return (
    left.id === right.id &&
    (left.selectedPurchaseOption?.code ?? "") ===
      (right.selectedPurchaseOption?.code ?? "")
  );
}

function getCartSnapshot() {
  return window.localStorage.getItem(CART_STORAGE_KEY) ?? "[]";
}

function getServerCartSnapshot() {
  return "[]";
}

function subscribeToCart(onStoreChange: () => void) {
  const handleStorage = (event: StorageEvent) => {
    if (event.key === CART_STORAGE_KEY || event.key === null) {
      onStoreChange();
    }
  };

  window.addEventListener("storage", handleStorage);
  window.addEventListener(CART_CHANGE_EVENT, onStoreChange);

  return () => {
    window.removeEventListener("storage", handleStorage);
    window.removeEventListener(CART_CHANGE_EVENT, onStoreChange);
  };
}

function parseCartSnapshot(snapshot: string): CartItem[] {
  try {
    const parsed: unknown = JSON.parse(snapshot);
    return Array.isArray(parsed) ? (parsed as CartItem[]) : [];
  } catch (error) {
    console.error("Не удалось прочитать сохранённую корзину.", error);
    return [];
  }
}

function updateCart(updater: (current: CartItem[]) => CartItem[]) {
  const current = parseCartSnapshot(getCartSnapshot());
  window.localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(updater(current)));
  window.dispatchEvent(new Event(CART_CHANGE_EVENT));
}

const formatPrice = (value: number) =>
  new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 0,
  }).format(value);

function ProductArtwork({ product }: { product: Product }) {
  const name = product.name.toLocaleLowerCase("ru");
  const artwork = name.includes("claude max")
    ? { src: "/assets/claude-max.webp", animated: false }
    : name.includes("claude pro")
      ? { src: "/assets/claude-pro-banner.png", animated: false }
      : name.includes("midjourney")
        ? { src: "/assets/midjourney.webp", animated: false }
        : name.includes("team pack")
          ? { src: "/assets/ai-team-pack.gif", animated: true }
          : null;

  if (!artwork) {
    return null;
  }

  return (
    <div className="relative -mx-5 -mt-5 mb-5 aspect-[16/9] overflow-hidden rounded-t-3xl bg-slate-800">
      <Image
        src={artwork.src}
        alt={`Иллюстрация товара «${product.name}»`}
        fill
        unoptimized={artwork.animated}
        sizes="(max-width: 768px) 100vw, (max-width: 1280px) 50vw, 25vw"
        className="object-cover transition-transform duration-500 group-hover:scale-105"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-gradient-to-t from-slate-900/70 via-transparent to-transparent"
      />
    </div>
  );
}

export function Storefront({ mode = "catalog" }: { mode?: "catalog" | "cart" | "checkout" }) {
  const cartSnapshot = useSyncExternalStore(
    subscribeToCart,
    getCartSnapshot,
    getServerCartSnapshot,
  );
  const guestCart = useMemo(() => parseCartSnapshot(cartSnapshot), [cartSnapshot]);
  const authToken = useSyncExternalStore(
    subscribeToAuthToken,
    getAuthTokenSnapshot,
    getServerAuthTokenSnapshot,
  );
  const [apiCart, setApiCart] = useState<CartItem[]>([]);
  const [loadedBasketToken, setLoadedBasketToken] = useState<string | null>(null);
  const [basketError, setBasketError] = useState("");
  const isBasketLoading =
    authToken !== "" && loadedBasketToken !== authToken;
  const cart = useMemo(
    () => (authToken ? apiCart : guestCart),
    [apiCart, authToken, guestCart],
  );
  const [confirmedOrderId, setConfirmedOrderId] = useState<number | null>(null);
  const [orderError, setOrderError] = useState("");
  const [isOrderSubmitting, setIsOrderSubmitting] = useState(false);
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedPurchaseOptions, setSelectedPurchaseOptions] = useState<
    Record<number, string>
  >({});
  const [isCatalogLoading, setIsCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");

  useEffect(() => {
    if (!authToken) {
      return;
    }

    let active = true;
    fetchBasket(authToken)
      .then((items) => {
        if (active) {
          setApiCart(items);
          setBasketError("");
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setBasketError(
            requestError instanceof Error
              ? requestError.message
              : "Не удалось загрузить корзину.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setLoadedBasketToken(authToken);
        }
      });

    return () => {
      active = false;
    };
  }, [authToken]);

  useEffect(() => {
    if (mode !== "catalog") {
      return;
    }

    let active = true;
    fetchProducts()
      .then((loadedProducts) => {
        if (active) {
          setProducts(loadedProducts);
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setCatalogError(
            requestError instanceof Error
              ? requestError.message
              : "Не удалось загрузить каталог.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setIsCatalogLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [mode]);

  const addToCart = async (product: Product, optionCode?: string) => {
    if (product.comingSoon) {
      setBasketError("Этот товар скоро появится и пока недоступен для заказа.");
      return;
    }
    const selectedPurchaseOption =
      product.purchaseOptions.find((option) => option.code === optionCode) ?? null;
    if (product.purchaseOptions.length > 0 && !selectedPurchaseOption) {
      setBasketError("Сначала выберите вариант покупки.");
      return;
    }

    if (authToken) {
      setBasketError("");
      try {
        setApiCart(
          await addBasketItem(
            authToken,
            product.productInfoId,
            1,
            selectedPurchaseOption?.code,
          ),
        );
      } catch (requestError) {
        setBasketError(
          requestError instanceof Error
            ? requestError.message
            : "Не удалось добавить товар в корзину.",
        );
      }
      return;
    }

    updateCart((current) => {
      const newItem: CartItem = {
        ...product,
        quantity: 1,
        selectedPurchaseOption,
      };
      const existing = current.find((item) => sameCartLine(item, newItem));
      if (existing) {
        return current.map((item) =>
          sameCartLine(item, newItem)
            ? { ...item, quantity: item.quantity + 1 }
            : item,
        );
      }
      return [...current, newItem];
    });
  };

  const removeFromCart = async (item: CartItem) => {
    if (authToken && item.basketItemId !== undefined) {
      setBasketError("");
      try {
        setApiCart(await deleteBasketItem(authToken, item.basketItemId));
      } catch (requestError) {
        setBasketError(
          requestError instanceof Error
            ? requestError.message
            : "Не удалось удалить товар из корзины.",
        );
      }
      return;
    }

    updateCart((current) => current.filter((cartItem) => !sameCartLine(cartItem, item)));
  };

  const changeQuantity = async (item: CartItem, delta: number) => {
    const quantity = Math.max(0, item.quantity + delta);
    if (authToken && item.basketItemId !== undefined) {
      setBasketError("");
      try {
        const updatedCart =
          quantity === 0
            ? await deleteBasketItem(authToken, item.basketItemId)
            : await updateBasketItem(authToken, item.basketItemId, quantity);
        setApiCart(updatedCart);
      } catch (requestError) {
        setBasketError(
          requestError instanceof Error
            ? requestError.message
            : "Не удалось изменить количество товара.",
        );
      }
      return;
    }

    updateCart((current) =>
      current
        .map((cartItem) =>
          sameCartLine(cartItem, item) ? { ...cartItem, quantity } : cartItem,
        )
        .filter((cartItem) => cartItem.quantity > 0),
    );
  };

  const subtotal = useMemo(
    () => cart.reduce((sum, item) => sum + item.price * item.quantity, 0),
    [cart],
  );

  async function confirmOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setOrderError("");
    setConfirmedOrderId(null);
    if (!authToken) {
      setOrderError("Войдите в аккаунт, чтобы создать заказ.");
      return;
    }

    setIsOrderSubmitting(true);
    try {
      const response = await fetch("/api/backend/orders/confirm/", {
        method: "POST",
        headers: {
          Authorization: `Token ${authToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({}),
      });
      let payload: unknown;
      try {
        payload = await response.json();
      } catch {
        throw new Error(
          response.ok
            ? "Сервер вернул ответ на создание заказа в неверном формате."
            : `Не удалось создать заказ (HTTP ${response.status}).`,
        );
      }

      if (!response.ok) {
        const detail =
          typeof payload === "object" &&
          payload !== null &&
          !Array.isArray(payload) &&
          "detail" in payload &&
          typeof payload.detail === "string"
            ? payload.detail
            : `Не удалось создать заказ (HTTP ${response.status}).`;
        throw new Error(detail);
      }

      if (
        typeof payload !== "object" ||
        payload === null ||
        Array.isArray(payload) ||
        !("id" in payload) ||
        typeof payload.id !== "number"
      ) {
        throw new Error("Сервер вернул заказ с неверным форматом.");
      }

      setConfirmedOrderId(payload.id);
      setApiCart([]);
    } catch (requestError) {
      setOrderError(
        requestError instanceof Error
          ? requestError.message
          : "Не удалось связаться с сервером.",
      );
    } finally {
      setIsOrderSubmitting(false);
    }
  }

  if (mode === "catalog") {
    return (
      <div className="flex-1 bg-transparent text-white">
        <main className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
          <section className="store-hero relative isolate overflow-hidden rounded-3xl border border-cyan-500/20 p-8 sm:p-10">
            <div aria-hidden="true" className="store-hero__art">
              <Image
                src="/assets/pirate-mark.jpeg"
                alt=""
                fill
                preload
                sizes="(max-width: 640px) 65vw, 38vw"
                className="object-contain"
              />
            </div>
            <div className="store-hero__content relative z-10">
              <p className="mb-4 inline-flex rounded-full border border-cyan-400/40 bg-cyan-500/10 px-3 py-1 text-xs font-medium uppercase tracking-[0.2em] text-cyan-300">
                Магазин цифровых товаров
              </p>
              <h2 className="max-w-xl text-4xl font-bold tracking-tight text-white sm:text-5xl">
                Готовые AI-подписки и доступы для клиентов
              </h2>
              <p className="mt-5 max-w-xl text-base text-slate-300">
                Простая площадка для продажи цифровых товаров: подписки на Claude, ChatGPT,
                AI-пакеты, готовые аккаунты и рабочие наборы для бизнеса.
              </p>
              <div className="mt-8 flex flex-wrap gap-4">
                <Link href="/checkout" className="rounded-full bg-cyan-500 px-6 py-3 font-medium text-slate-950 shadow-lg shadow-cyan-500/20 hover:bg-cyan-400">
                  Оформить заказ
                </Link>
                <Link href="/cart" aria-label={`Корзина, товаров: ${cart.reduce((sum, item) => sum + item.quantity, 0)}`} className="rounded-full border border-cyan-400/50 bg-cyan-500/10 px-6 py-3 font-medium text-cyan-100 hover:bg-cyan-500/20">
                  Корзина ({cart.reduce((sum, item) => sum + item.quantity, 0)})
                </Link>
              </div>
            </div>
          </section>

          <section className="mt-12">
            <div className="mb-6 flex items-end justify-between gap-4">
              <div>
                <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">Каталог</p>
                <h3 className="mt-2 text-3xl font-semibold">Популярные товары</h3>
              </div>
              <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-sm text-slate-300">
                {isCatalogLoading ? "Загрузка..." : `${products.length} товаров`}
              </span>
            </div>

            {basketError ? (
              <p className="mb-6 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200" role="alert">
                {basketError}
              </p>
            ) : null}

            {isCatalogLoading ? (
              <p className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300" role="status">
                Загружаем каталог...
              </p>
            ) : catalogError ? (
              <p className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-rose-200" role="alert">
                {catalogError}
              </p>
            ) : products.length === 0 ? (
              <p className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300">
                Сейчас в каталоге нет доступных товаров.
              </p>
            ) : (
              <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
                {products.map((product) => (
                  <article key={product.id} className="group rounded-3xl border border-white/10 bg-slate-900 p-5 shadow-xl shadow-slate-950/40">
                    <ProductArtwork product={product} />
                    <div className="mb-4 flex items-center justify-between">
                      <span className="rounded-full border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[10px] font-medium uppercase tracking-[0.18em] text-cyan-300">
                        {product.comingSoon ? "Скоро в наличии" : product.badge}
                      </span>
                      <span className="text-sm text-slate-400">{product.kind === "subscription" ? "Подписка" : "Аккаунт"}</span>
                    </div>
                    <h4 className="text-2xl font-semibold text-white">{product.name}</h4>
                    <p className="mt-2 text-xs text-cyan-200">
                      {product.category} · {product.model}
                    </p>
                    <p className="mt-1 text-xs text-slate-400">Поставщик: {product.shop}</p>
                    <p className="mt-3 text-sm leading-6 text-slate-300">{product.description}</p>
                    <div className="mt-4 flex flex-wrap gap-2">
                      {product.paymentMethods.map((method) => (
                        <span key={method} className="rounded-full border border-white/10 bg-slate-800 px-2 py-1 text-[10px] uppercase tracking-[0.15em] text-slate-300">
                          {method}
                        </span>
                      ))}
                    </div>
                    <ul className="mt-4 space-y-2 text-sm text-slate-300">
                      {product.features.map((feature) => (
                        <li key={feature}>• {feature}</li>
                      ))}
                    </ul>
                    {product.purchaseOptions.length > 0 ? (
                      <label className="mt-5 block space-y-2 text-sm text-slate-300">
                        <span>Вариант покупки</span>
                        <select
                          value={selectedPurchaseOptions[product.productInfoId] ?? ""}
                          onChange={(event) =>
                            setSelectedPurchaseOptions((current) => ({
                              ...current,
                              [product.productInfoId]: event.target.value,
                            }))
                          }
                          className="w-full rounded-xl border border-white/10 bg-slate-800 px-3 py-2 text-white outline-none focus:border-cyan-400"
                        >
                          <option value="">Выберите вариант</option>
                          {product.purchaseOptions.map((option) => (
                            <option key={option.code} value={option.code}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    ) : null}
                    {Object.entries(product.parameters)
                      .filter(
                        ([name]) =>
                          !["описание", "отметка", "способы оплаты"].includes(name) &&
                          !/^преимущество\s+\d+$/i.test(name),
                      )
                      .map(([name, value]) => (
                        <p key={name} className="mt-2 text-xs text-slate-400">
                          {name}: {value}
                        </p>
                      ))}
                    <div className="mt-6 flex items-center justify-between">
                      <span className="text-3xl font-bold text-white">{formatPrice(product.price)}</span>
                      <div className="text-right">
                        <p className="mb-2 text-xs text-slate-400">
                          {product.comingSoon
                            ? "Скоро в наличии"
                            : `В наличии: ${product.quantity}`}
                        </p>
                        <button
                          type="button"
                          onClick={() =>
                            addToCart(
                              product,
                              selectedPurchaseOptions[product.productInfoId],
                            )
                          }
                          disabled={
                            product.comingSoon ||
                            (product.purchaseOptions.length > 0 &&
                              !selectedPurchaseOptions[product.productInfoId])
                          }
                          className="rounded-full bg-cyan-500 px-4 py-2 font-medium text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {product.comingSoon ? "Скоро в наличии" : "В корзину"}
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="mt-14 rounded-3xl border border-cyan-500/20 bg-gradient-to-r from-slate-900 to-cyan-950/40 p-8">
            <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">
              Сопровождение заказа
            </p>
            <h3 className="mt-2 text-2xl font-semibold text-white">
              Выбор, заказ и связь с продавцом — в одном месте
            </h3>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-slate-300">
              После оформления состав заказа приходит на email. Дальнейшие
              вопросы и инструкции продавец передаёт в чате заказа.
            </p>
          </section>

          <section className="mt-6">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {[
                {
                  title: "Подтверждение на email",
                  text: "Письмо с составом заказа и кодом подтверждения отправляется после оформления.",
                },
                {
                  title: "Гарантия выполнения заказа",
                  text: "По вопросам выполнения заказа можно обратиться к продавцу в чате.",
                },
                {
                  title: "Чат с продавцом",
                  text: "Обсудите детали и получите инструкции в чате заказа.",
                },
                {
                  title: "Поддержка",
                  text: "Telegram и email поддержки будут добавлены позже.",
                },
              ].map((item) => (
                <div key={item.title} className="support-card rounded-2xl border border-white/10 bg-slate-900 p-5">
                  {item.title === "Поддержка" ? (
                    <div className="support-card__image relative mb-4 h-32 overflow-hidden rounded-xl border border-cyan-400/15">
                      <Image
                        src="/assets/ai-brain.webp"
                        alt=""
                        fill
                        sizes="(max-width: 640px) 100vw, 25vw"
                        className="object-cover"
                      />
                    </div>
                  ) : null}
                  <p className="text-lg font-semibold text-white">{item.title}</p>
                  <p className="mt-2 text-sm text-slate-300">{item.text}</p>
                  {item.title === "Поддержка" ? (
                    <p className="mt-4 flex flex-wrap gap-4 text-sm text-cyan-200">
                      <span aria-label="Telegram: скоро">
                        <span aria-hidden="true">✈</span> Telegram — скоро
                      </span>
                      <span aria-label="Email: скоро">
                        <span aria-hidden="true">✉</span> Email — скоро
                      </span>
                    </p>
                  ) : null}
                </div>
              ))}
            </div>
          </section>
        </main>
      </div>
    );
  }

  if (mode === "cart") {
    return (
      <div className="flex-1 bg-slate-950 px-4 py-12 text-white sm:px-6 lg:px-8">
        <div className="mx-auto max-w-5xl">
          <div className="mb-8 flex items-center justify-between gap-3">
            <div>
              <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">Корзина</p>
              <h2 className="mt-2 text-3xl font-bold">Ваш заказ</h2>
            </div>
            <Link href="/" className="rounded-full border border-white/10 px-4 py-2 text-sm hover:bg-white/5">
              Вернуться в каталог
            </Link>
          </div>

          {basketError ? (
            <p className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200" role="alert">
              {basketError}
            </p>
          ) : null}

          {authToken && isBasketLoading ? (
            <p className="rounded-2xl border border-white/10 bg-slate-900 p-6 text-slate-300" role="status">
              Загружаем корзину...
            </p>
          ) : authToken && basketError ? null : cart.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-white/15 bg-slate-900 p-6 text-center sm:p-10">
              <div className="cart-empty-art relative mx-auto mb-6 h-44 w-full max-w-md overflow-hidden rounded-2xl border border-violet-400/20">
                <Image
                  src="/assets/cart-illustration.png"
                  alt=""
                  fill
                  loading="eager"
                  sizes="(max-width: 640px) 90vw, 448px"
                  className="object-cover"
                />
              </div>
              <p className="text-lg text-slate-200">Корзина пока пустая</p>
              <p className="mt-2 text-slate-400">Добавьте хотя бы один товар, чтобы оформить заказ.</p>
              <Link href="/" className="mt-6 inline-block rounded-full bg-cyan-500 px-5 py-3 font-medium text-slate-950">
                Перейти к товарам
              </Link>
            </div>
          ) : (
            <div className="grid gap-6 lg:grid-cols-[1.3fr_0.7fr]">
              <div className="space-y-4">
                {cart.map((item) => (
                  <div key={`${item.id}:${item.selectedPurchaseOption?.code ?? ""}`} className="flex flex-col gap-4 rounded-2xl border border-white/10 bg-slate-900 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="text-xl font-semibold">{item.name}</p>
                      <p className="mt-1 text-sm text-slate-400">{item.kind === "subscription" ? "Подписка" : "Готовый доступ"}</p>
                      {item.selectedPurchaseOption ? (
                        <p className="mt-1 text-sm text-cyan-200">
                          Вариант: {item.selectedPurchaseOption.label}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="flex items-center rounded-full border border-white/10 bg-slate-800">
                        <button type="button" onClick={() => changeQuantity(item, -1)} className="px-3 py-2 text-xl text-slate-200 hover:bg-white/5">−</button>
                        <span className="min-w-10 text-center text-sm font-medium">{item.quantity}</span>
                        <button type="button" onClick={() => changeQuantity(item, 1)} className="px-3 py-2 text-xl text-slate-200 hover:bg-white/5">+</button>
                      </div>
                      <p className="min-w-[100px] text-right font-semibold">{formatPrice(item.price * item.quantity)}</p>
                      <button type="button" onClick={() => removeFromCart(item)} className="text-sm text-rose-400 hover:text-rose-300">Удалить</button>
                    </div>
                  </div>
                ))}
              </div>

              <aside className="cart-summary rounded-2xl border border-cyan-500/20 p-6">
                <p className="text-sm uppercase tracking-[0.2em] text-cyan-300">Итого</p>
                <div className="mt-6 space-y-3 text-sm text-slate-300">
                  <div className="flex justify-between"><span>Товаров</span><span>{cart.reduce((sum, item) => sum + item.quantity, 0)}</span></div>
                  <div className="flex justify-between border-t border-white/10 pt-3 text-base font-semibold text-white"><span>Сумма заказа</span><span>{formatPrice(subtotal)}</span></div>
                </div>
                <Link href="/checkout" className="mt-6 block rounded-full bg-cyan-500 px-5 py-3 text-center font-medium text-slate-950 hover:bg-cyan-400">
                  Перейти к оформлению
                </Link>
              </aside>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 bg-slate-950 px-4 py-12 text-white sm:px-6 lg:px-8">
      <div className="mx-auto max-w-4xl">
        <div className="mb-8 flex items-center justify-between gap-3">
          <div>
            <p className="text-xs uppercase tracking-[0.25em] text-cyan-300">Оформление</p>
            <h2 className="mt-2 text-3xl font-bold">Подтверждение цифрового заказа</h2>
          </div>
          <Link href="/cart" className="rounded-full border border-white/10 px-4 py-2 text-sm hover:bg-white/5">
            Назад в корзину
          </Link>
        </div>

        {confirmedOrderId !== null ? (
          <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/10 p-8 text-emerald-100">
            <h3 className="text-xl font-semibold">Заказ #{confirmedOrderId} создан</h3>
            <p className="mt-3 text-sm leading-6">
              Письмо с составом заказа и кодом подтверждения отправлено на email
              аккаунта. В локальном режиме его текст выводится в консоль Django.
              Откройте чат по заказу и отправьте код продавцу; после проверки он
              передаст данные покупки в чате. Онлайн-оплата пока не подключена.
            </p>
            <Link href="/" className="mt-6 inline-block rounded-full bg-cyan-500 px-5 py-3 font-medium text-slate-950">
              Вернуться в каталог
            </Link>
            <Link href="/orders" className="ml-3 mt-6 inline-block rounded-full border border-white/15 px-5 py-3 font-medium text-white hover:bg-white/5">
              Перейти к заказу и чату
            </Link>
          </div>
        ) : cart.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/15 bg-slate-900 p-10 text-center">
            <p className="text-lg text-slate-200">Нечего оплачивать</p>
            <Link href="/" className="mt-6 inline-block rounded-full bg-cyan-500 px-5 py-3 font-medium text-slate-950">
              Вернуться в каталог
            </Link>
          </div>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
            <form
              onSubmit={confirmOrder}
              className="rounded-2xl border border-white/10 bg-slate-900 p-6"
            >
              <div className="rounded-2xl border border-cyan-500/20 bg-cyan-500/5 p-4 text-sm text-cyan-100">
                На email аккаунта будет отправлен код подтверждения (в локальном
                режиме письмо выводится в консоль Django). Передайте код продавцу
                в чате заказа, чтобы он начал обработку. Заказ создаётся без
                онлайн-оплаты.
              </div>

              {!authToken ? (
                <p className="mt-4 text-sm text-amber-200">
                  Для оформления нужно войти в аккаунт.{" "}
                  <Link href="/login" className="underline">Войти</Link>
                </p>
              ) : null}
              {orderError ? (
                <p className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200" role="alert">
                  {orderError}
                </p>
              ) : null}

              <button
                type="submit"
                disabled={!authToken || isOrderSubmitting}
                className="mt-6 w-full rounded-full bg-cyan-500 px-6 py-3 font-medium text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isOrderSubmitting ? "Создаём заказ..." : "Создать заказ"}
              </button>
            </form>

            <aside className="rounded-2xl border border-white/10 bg-slate-900 p-6">
              <p className="text-sm uppercase tracking-[0.2em] text-cyan-300">Итог</p>
              <div className="mt-5 space-y-3 text-sm text-slate-300">
                {cart.map((item) => (
                  <div key={item.id} className="flex justify-between gap-2">
                    <span>{item.name} × {item.quantity}</span>
                    <span>{formatPrice(item.price * item.quantity)}</span>
                  </div>
                ))}
              </div>
              <div className="mt-5 border-t border-white/10 pt-4 space-y-3 text-sm">
                <div className="flex justify-between text-base font-semibold text-white"><span>Сумма заказа</span><span>{formatPrice(subtotal)}</span></div>
              </div>
            </aside>
          </div>
        )}
      </div>
    </div>
  );
}
