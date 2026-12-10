import { Suspense } from "react";

import { OrderChat } from "@/app/components/OrderChat";

export default function OrderChatPage() {
  return (
    <Suspense
      fallback={
        <p
          className="flex-1 bg-slate-950 px-4 py-12 text-center text-slate-300"
          role="status"
        >
          Загружаем чат...
        </p>
      }
    >
      <OrderChat />
    </Suspense>
  );
}
