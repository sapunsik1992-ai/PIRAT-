# Pirat storefront

The Next.js frontend provides the Pirat storefront. Its catalog is loaded from the Django API through the `/api/backend/*` rewrite configured in `next.config.ts`.

## Run locally

Start Django from the `backend/` directory, then start the frontend:

```powershell
cd app
npm ci
npm run dev
```

Open `http://localhost:3000`. If Django is running at a different address, set `DJANGO_API_URL` before starting Next.js.

The catalog displays API-backed product prices, stock, categories, shops, and characteristics, with loading and error states. Authenticated users read and update their Django basket; guest items are stored in browser storage and transferred after login. Digital checkout creates a Django order without online payment and emails the buyer the order details and a confirmation code. After verifying the code, the seller shares purchase details and instructions in the order chat. Buyers can review their orders at `/orders`; sellers can open their order inbox at `/seller/orders`. Each order/shop pair has a private chat at `/orders/[id]/chat/[shopId]`, refreshed by polling the backend every five seconds. The chat is for order discussion and instructions only: never send account passwords, verification codes, session/API keys, or payment data.

Authentication forms use Django endpoints. For this local learning demo, the token is kept in `sessionStorage`; do not use this token storage approach for a public production deployment.
