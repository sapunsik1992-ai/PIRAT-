import {
  fetchProducts,
  parseProduct,
  parsePurchaseOption,
  type Product,
  type PurchaseOption,
} from "@/app/data/products";

export const CART_STORAGE_KEY = "aishop-cart";
export const CART_CHANGE_EVENT = "aishop-cart-change";
export const AUTH_TOKEN_KEY = "pirat-auth-token";
export const AUTH_CHANGE_EVENT = "pirat-auth-change";

export function getAuthTokenSnapshot() {
  return window.sessionStorage.getItem(AUTH_TOKEN_KEY) ?? "";
}

export function getServerAuthTokenSnapshot() {
  return "";
}

export function subscribeToAuthToken(onStoreChange: () => void) {
  window.addEventListener(AUTH_CHANGE_EVENT, onStoreChange);
  return () => window.removeEventListener(AUTH_CHANGE_EVENT, onStoreChange);
}

export function saveAuthToken(token: string) {
  window.sessionStorage.setItem(AUTH_TOKEN_KEY, token);
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

export function clearAuthToken() {
  window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

export type BasketItem = Product & {
  basketItemId: number;
  quantity: number;
  selectedPurchaseOption: PurchaseOption | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

async function readBasketResponse(response: Response): Promise<BasketItem[]> {
  const payload: unknown = await response.json();
  if (!response.ok) {
    const detail =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : isRecord(payload) &&
            typeof payload.purchase_option_code === "string"
          ? payload.purchase_option_code
        : `Ошибка корзины (HTTP ${response.status}).`;
    throw new Error(detail);
  }
  if (!isRecord(payload) || !Array.isArray(payload.items)) {
    throw new Error("Сервер вернул корзину с неверным форматом.");
  }

  return payload.items.map((item) => {
    if (!isRecord(item)) {
      throw new Error("Сервер вернул позицию корзины с неверным форматом.");
    }
    const id = item.id;
    const quantity = item.quantity;
    if (
      typeof id !== "number" ||
      !Number.isInteger(id) ||
      typeof quantity !== "number" ||
      !Number.isInteger(quantity) ||
      quantity < 1
    ) {
      throw new Error("Сервер вернул позицию корзины с неверным форматом.");
    }

    return {
      ...parseProduct(item.product),
      basketItemId: id,
      quantity,
      selectedPurchaseOption:
        item.purchase_option === null || item.purchase_option === undefined
          ? null
          : parsePurchaseOption(item.purchase_option),
    };
  });
}

async function updateBasket(
  token: string,
  path: string,
  method: "POST" | "PATCH" | "DELETE" | "GET",
  body?: Record<string, number | string>,
): Promise<BasketItem[]> {
  const response = await fetch(`/api/backend/${path}`, {
    method,
    headers: {
      Authorization: `Token ${token}`,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
    cache: "no-store",
  });
  return readBasketResponse(response);
}

export function fetchBasket(token: string): Promise<BasketItem[]> {
  return updateBasket(token, "basket/", "GET");
}

export function addBasketItem(
  token: string,
  productInfoId: number,
  quantity: number,
  purchaseOptionCode?: string,
): Promise<BasketItem[]> {
  return updateBasket(token, "basket/items/", "POST", {
    product_info_id: productInfoId,
    quantity,
    ...(purchaseOptionCode ? { purchase_option_code: purchaseOptionCode } : {}),
  });
}

export function updateBasketItem(
  token: string,
  basketItemId: number,
  quantity: number,
): Promise<BasketItem[]> {
  return updateBasket(
    token,
    `basket/items/${basketItemId}/`,
    "PATCH",
    { quantity },
  );
}

export function deleteBasketItem(
  token: string,
  basketItemId: number,
): Promise<BasketItem[]> {
  return updateBasket(
    token,
    `basket/items/${basketItemId}/`,
    "DELETE",
  );
}

export async function mergeGuestCart(token: string): Promise<void> {
  const rawCart = window.localStorage.getItem(CART_STORAGE_KEY);
  if (!rawCart) {
    return;
  }

  let guestItems: unknown;
  try {
    guestItems = JSON.parse(rawCart);
  } catch (error) {
    throw new Error("Не удалось прочитать гостевую корзину.", { cause: error });
  }
  if (!Array.isArray(guestItems)) {
    throw new Error("Гостевая корзина имеет неверный формат.");
  }
  if (guestItems.length === 0) {
    return;
  }

  const products = await fetchProducts();
  for (const guestItem of guestItems) {
    if (
      !isRecord(guestItem) ||
      typeof guestItem.id !== "string" ||
      typeof guestItem.name !== "string" ||
      typeof guestItem.quantity !== "number" ||
      !Number.isInteger(guestItem.quantity) ||
      guestItem.quantity < 1
    ) {
      throw new Error("В гостевой корзине найдена позиция с неверным форматом.");
    }

    const productInfoId =
      products.find((product) => product.productInfoId === guestItem.productInfoId)
        ?.productInfoId ??
      products.find((product) => product.name === guestItem.name)?.productInfoId;
    if (productInfoId === undefined) {
      throw new Error(`Товар «${guestItem.name}» больше недоступен в каталоге.`);
    }

    const product = products.find((item) => item.productInfoId === productInfoId);
    if (!product) {
      throw new Error(`Товар «${guestItem.name}» больше недоступен в каталоге.`);
    }

    let purchaseOptionCode: string | undefined;
    const savedOption = guestItem.selectedPurchaseOption;
    if (savedOption !== undefined && savedOption !== null) {
      if (!isRecord(savedOption) || typeof savedOption.code !== "string") {
        throw new Error(
          `Выбранный вариант товара «${guestItem.name}» имеет неверный формат.`,
        );
      }
      purchaseOptionCode = savedOption.code;
      if (!product.purchaseOptions.some((option) => option.code === purchaseOptionCode)) {
        throw new Error(
          `Выбранный вариант товара «${guestItem.name}» больше недоступен.`,
        );
      }
    } else if (product.purchaseOptions.length > 0) {
      throw new Error(
        `Выберите вариант покупки товара «${guestItem.name}» заново в каталоге.`,
      );
    }

    await addBasketItem(
      token,
      productInfoId,
      guestItem.quantity,
      purchaseOptionCode,
    );
    const remainingItems = (JSON.parse(
      window.localStorage.getItem(CART_STORAGE_KEY) ?? "[]",
    ) as unknown[]).filter(
      (item) => {
        if (!isRecord(item) || item.id !== guestItem.id) {
          return true;
        }
        const selectedCode =
          isRecord(item.selectedPurchaseOption) &&
          typeof item.selectedPurchaseOption.code === "string"
            ? item.selectedPurchaseOption.code
            : undefined;
        return selectedCode !== purchaseOptionCode;
      },
    );
    window.localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(remainingItems));
    window.dispatchEvent(new Event(CART_CHANGE_EVENT));
  }
}
