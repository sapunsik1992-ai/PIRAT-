export type Product = {
  id: string;
  productInfoId: number;
  name: string;
  category: string;
  shop: string;
  model: string;
  price: number;
  priceRrc: number;
  quantity: number;
  comingSoon: boolean;
  parameters: Record<string, string>;
  description: string;
  kind: "subscription" | "account";
  badge: string;
  paymentMethods: string[];
  features: string[];
  purchaseOptions: PurchaseOption[];
};

export type PurchaseOption = {
  code: string;
  label: string;
  fulfillmentType: "new_account" | "activation_key" | "manual_renewal";
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseString(value: unknown, field: string): string {
  if (typeof value !== "string") {
    throw new Error(`В ответе каталога поле «${field}» имеет неверный формат.`);
  }
  return value;
}

function parsePrice(value: unknown, field: string): number {
  const parsed = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(parsed) || parsed < 0) {
    throw new Error(`В ответе каталога поле «${field}» имеет неверный формат.`);
  }
  return parsed;
}

export function parsePurchaseOption(value: unknown): PurchaseOption {
  if (
    !isRecord(value) ||
    typeof value.code !== "string" ||
    !/^[a-z0-9][a-z0-9_-]{0,49}$/.test(value.code) ||
    typeof value.label !== "string" ||
    value.label.trim().length === 0 ||
    value.label.length > 100 ||
    (value.fulfillment_type !== "new_account" &&
      value.fulfillment_type !== "activation_key" &&
      value.fulfillment_type !== "manual_renewal")
  ) {
    throw new Error("Сервер вернул вариант покупки с неверным форматом.");
  }
  return {
    code: value.code,
    label: value.label,
    fulfillmentType: value.fulfillment_type,
  };
}

export function parseProduct(value: unknown): Product {
  if (!isRecord(value) || !isRecord(value.parameters)) {
    throw new Error("Сервер вернул товар с неверным форматом.");
  }

  const id = value.id;
  const quantity = value.quantity;
  if (!Number.isInteger(id) || typeof id !== "number" || id < 1) {
    throw new Error("Сервер вернул товар с неверным идентификатором.");
  }
  if (!Number.isInteger(quantity) || typeof quantity !== "number" || quantity < 0) {
    throw new Error("Сервер вернул товар с неверным остатком.");
  }
  if (typeof value.coming_soon !== "boolean") {
    throw new Error("Сервер вернул товар с неверным статусом наличия.");
  }

  const parameters = Object.fromEntries(
    Object.entries(value.parameters).map(([name, parameterValue]) => [
      name,
      parseString(parameterValue, name),
    ]),
  );
  const category = parseString(value.category, "category");
  const purchaseOptions =
    value.purchase_options === undefined ? [] : value.purchase_options;
  if (!Array.isArray(purchaseOptions)) {
    throw new Error("Сервер вернул варианты покупки с неверным форматом.");
  }

  return {
    id: String(id),
    productInfoId: id,
    name: parseString(value.name, "name"),
    category,
    shop: parseString(value.shop, "shop"),
    model: parseString(value.model, "model"),
    price: parsePrice(value.price, "price"),
    priceRrc: parsePrice(value.price_rrc, "price_rrc"),
    quantity,
    comingSoon: value.coming_soon,
    parameters,
    description: parameters["описание"] ?? "",
    kind: category.toLocaleLowerCase("ru").includes("подпис")
      ? "subscription"
      : "account",
    badge: parameters["отметка"] ?? category,
    paymentMethods:
      parameters["способы оплаты"]
        ?.split(",")
        .map((method) => method.trim())
        .filter(Boolean) ?? [],
    features: Object.entries(parameters)
      .filter(([name]) => /^преимущество\s+\d+$/i.test(name))
      .sort(([left], [right]) => {
        const leftNumber = Number(left.match(/\d+/)?.[0] ?? 0);
        const rightNumber = Number(right.match(/\d+/)?.[0] ?? 0);
        return leftNumber - rightNumber;
      })
      .map(([, feature]) => feature),
    purchaseOptions: purchaseOptions.map(parsePurchaseOption),
  };
}

export async function fetchProducts(): Promise<Product[]> {
  const retryDelays = [500, 1000];

  for (let attempt = 0; attempt <= retryDelays.length; attempt += 1) {
    let response: Response;
    try {
      response = await fetch("/api/backend/products/", { cache: "no-store" });
    } catch (error) {
      if (attempt === retryDelays.length) {
        throw error;
      }
      await new Promise((resolve) => setTimeout(resolve, retryDelays[attempt]));
      continue;
    }

    if (!response.ok) {
      if (response.status < 500 || attempt === retryDelays.length) {
        throw new Error(`Не удалось загрузить каталог (HTTP ${response.status}).`);
      }
      await new Promise((resolve) => setTimeout(resolve, retryDelays[attempt]));
      continue;
    }

    const payload: unknown = await response.json();
    if (!isRecord(payload) || !Array.isArray(payload.results)) {
      throw new Error("Сервер вернул каталог с неверным форматом.");
    }

    return payload.results.map(parseProduct);
  }

  throw new Error("Не удалось загрузить каталог.");
}
