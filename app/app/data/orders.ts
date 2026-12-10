import {
  parsePurchaseOption,
  type PurchaseOption,
} from "@/app/data/products";

export type StoreOrder = {
  id: number;
  state: string;
  createdAt: string;
  total: number;
  items: Array<{
    id: number;
    shopId: number;
    shop: string;
    name: string;
    quantity: number;
    purchaseOption: PurchaseOption | null;
  }>;
};

export type OrderMessage = {
  id: number;
  senderId: number;
  isMine: boolean;
  text: string;
  createdAt: string;
};

export type SupplierOrder = {
  id: number;
  shopId: number;
  shopName: string;
  state: string;
  createdAt: string;
  customer: string;
  total: number;
  verificationRequired: boolean;
  verificationCodeVerified: boolean;
  items: Array<{
    product: string;
    quantity: number;
    price: number;
    purchaseOption: PurchaseOption | null;
  }>;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseInteger(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1) {
    throw new Error(`В ответе сервера поле «${field}» имеет неверный формат.`);
  }
  return value;
}

function parseString(value: unknown, field: string): string {
  if (typeof value !== "string") {
    throw new Error(`В ответе сервера поле «${field}» имеет неверный формат.`);
  }
  return value;
}

function parseMoney(value: unknown, field: string): number {
  const parsed = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(parsed) || parsed < 0) {
    throw new Error(`В ответе сервера поле «${field}» имеет неверный формат.`);
  }
  return parsed;
}

function parseOrder(value: unknown): StoreOrder {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    throw new Error("Сервер вернул заказ с неверным форматом.");
  }

  const items = value.items.map((item): StoreOrder["items"][number] => {
    if (!isRecord(item) || !isRecord(item.product)) {
      throw new Error("Сервер вернул позицию заказа с неверным форматом.");
    }
    return {
      id: parseInteger(item.id, "items.id"),
      shopId: parseInteger(item.shop_id, "items.shop_id"),
      shop: parseString(item.product.shop, "items.product.shop"),
      name: parseString(item.product.name, "items.product.name"),
      quantity: parseInteger(item.quantity, "items.quantity"),
      purchaseOption:
        item.purchase_option === null || item.purchase_option === undefined
          ? null
          : parsePurchaseOption(item.purchase_option),
    };
  });

  return {
    id: parseInteger(value.id, "id"),
    state: parseString(value.state, "state"),
    createdAt: parseString(value.created_at, "created_at"),
    total: parseMoney(value.total, "total"),
    items,
  };
}

function parseMessage(value: unknown): OrderMessage {
  if (!isRecord(value) || typeof value.is_mine !== "boolean") {
    throw new Error("Сервер вернул сообщение с неверным форматом.");
  }
  return {
    id: parseInteger(value.id, "message.id"),
    senderId: parseInteger(value.sender_id, "message.sender_id"),
    isMine: value.is_mine,
    text: parseString(value.text, "message.text"),
    createdAt: parseString(value.created_at, "message.created_at"),
  };
}

async function request(
  token: string,
  path: string,
  init: RequestInit = {},
): Promise<unknown> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Token ${token}`);
  if (init.body) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`/api/backend/${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  const payload: unknown = await response.json();

  if (!response.ok) {
    const detail =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : `Ошибка запроса (HTTP ${response.status}).`;
    throw new Error(detail);
  }
  return payload;
}

export async function fetchOrders(token: string): Promise<StoreOrder[]> {
  const payload = await request(token, "orders/");
  const results =
    Array.isArray(payload)
      ? payload
      : isRecord(payload) && Array.isArray(payload.results)
        ? payload.results
        : null;
  if (!results) {
    throw new Error("Сервер вернул список заказов с неверным форматом.");
  }
  return results.map(parseOrder);
}

export async function fetchOrder(
  token: string,
  orderId: number,
): Promise<StoreOrder> {
  return parseOrder(await request(token, `orders/${orderId}/`));
}

export async function fetchOrderMessages(
  token: string,
  orderId: number,
  shopId: number,
): Promise<OrderMessage[]> {
  const payload = await request(
    token,
    `orders/${orderId}/shops/${shopId}/messages/`,
  );
  if (!Array.isArray(payload)) {
    throw new Error("Сервер вернул чат с неверным форматом.");
  }
  return payload.map(parseMessage);
}

export async function sendOrderMessage(
  token: string,
  orderId: number,
  shopId: number,
  text: string,
): Promise<OrderMessage> {
  return parseMessage(
    await request(token, `orders/${orderId}/shops/${shopId}/messages/`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  );
}

export async function verifyOrderCode(
  token: string,
  orderId: number,
  shopId: number,
  code: string,
): Promise<boolean> {
  const payload = await request(
    token,
    `orders/${orderId}/shops/${shopId}/verify-code/`,
    {
      method: "POST",
      body: JSON.stringify({ code }),
    },
  );
  if (!isRecord(payload) || typeof payload.verified !== "boolean") {
    throw new Error("Сервер вернул результат проверки кода с неверным форматом.");
  }
  return payload.verified;
}

export async function fetchSupplierOrders(token: string): Promise<SupplierOrder[]> {
  const payload = await request(token, "supplier/orders/");
  if (!Array.isArray(payload)) {
    throw new Error("Сервер вернул список заказов продавца с неверным форматом.");
  }
  return payload.map((value): SupplierOrder => {
    if (
      !isRecord(value) ||
      !Array.isArray(value.items) ||
      typeof value.verification_required !== "boolean" ||
      typeof value.verification_code_verified !== "boolean"
    ) {
      throw new Error("Сервер вернул заказ продавца с неверным форматом.");
    }
    return {
      id: parseInteger(value.id, "id"),
      shopId: parseInteger(value.shop_id, "shop_id"),
      shopName: parseString(value.shop, "shop"),
      state: parseString(value.state, "state"),
      createdAt: parseString(value.created_at, "created_at"),
      customer: parseString(value.customer, "customer"),
      total: parseMoney(value.total, "total"),
      verificationRequired: value.verification_required,
      verificationCodeVerified: value.verification_code_verified,
      items: value.items.map((item) => {
        if (!isRecord(item)) {
          throw new Error("Сервер вернул позицию заказа с неверным форматом.");
        }
        return {
          product: parseString(item.product, "items.product"),
          quantity: parseInteger(item.quantity, "items.quantity"),
          price: parseMoney(item.price, "items.price"),
          purchaseOption:
            item.purchase_option === null || item.purchase_option === undefined
              ? null
              : parsePurchaseOption(item.purchase_option),
        };
      }),
    };
  });
}
