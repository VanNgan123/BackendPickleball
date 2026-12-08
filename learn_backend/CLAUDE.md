# CLAUDE.md — Backend (learn-backend)

> Sub-instruction for `learn-backend/`. See root `CLAUDE.md` for full project context.

## Quick Reference

**Runtime**: Node.js, CommonJS (`require`/`module.exports`), Express v5  
**Database**: MongoDB via Mongoose v8 — must be a replica set (orders use transactions)  
**Port**: 3001 (default)  
**Entry point**: `src/index.js` (used by `npm start`/`npm run dev`) -> `require("./server")`  
**Roles**: `customer`, `staff`, `admin` (no `manager`/`support`)

## Startup Sequence

```
src/server.js
  1. dotenv.config()
  2. validateEnv()       <- checks all required env vars
  3. await connectDB()   <- mongoose.connect(MONGO_DB)
  4. startPaymentExpiryJob()  <- cron: cancel expired ZaloPay orders every minute
  5. app.listen(PORT)
```

## Layered Architecture

```
Router -> Controller -> Service -> Model (Mongoose)
```

- **NEVER** put DB queries in Controller. All queries belong in Service.
- **NEVER** put business logic in Model.

## API Response Format (MUST follow)

```js
// Success
res.status(200).json({ status: "OK", message: "...", data: ... });

// Error
res.status(4xx/5xx).json({ status: "ERR", message: "..." });
```

## Adding a New Route

1. Create/update the relevant `Service` in `src/services/`
2. Create/update the relevant `Controller` in `src/controllers/`
3. Create/update the `Router` in `src/routers/`
4. Mount it in `src/routers/index.js`
5. Add Joi validation schema in `src/validators/` if needed

## Key Middleware (use as-is, do not duplicate)

```js
const { authMiddleware, Admin, AdminOnly, Staff, requireRole } = require('./middleware/authMiddleware');
// Staff = admin + staff (orders, reviews, chatbot config)
// Admin / AdminOnly = admin only (products, categories, coupons, users, deletes)
const { validateBody, validateParams } = require('./middleware/validateMiddleware');
const { uploadProductImages, uploadUserAvatar, uploadCategoryImage, uploadReviewImages,
        handleMulterError, processUploadedImages, getImageUrl, getImageUrls, deleteImageFile }
      = require('./middleware/uploadMiddleware');
const { generalLimiter, authLimiter } = require('./middleware/rateLimiter');
```

## Image Upload Pattern (DO NOT change this pipeline)

```
uploadProductImages  ->  processUploadedImages  ->  handleMulterError  ->  controller
```

All uploaded images are: validated MIME type -> resized -> converted to WebP -> saved to `/uploads/`

Image URL format: `/uploads/<filename>` (served as static at `/uploads`)

## JWT Tokens

- Access token: `Authorization: Bearer <token>` header, expires 1h
- Refresh token: HttpOnly cookie, expires 7d, hash stored in `RefreshSession` collection
- Payload structure in access token: `{ payload: { id, ... } }`

## AI Agent Integration

The separate `chatbot_agent/` FastAPI service runs on port `8001` and calls this commerce backend on port `3001`.

- Public Agent tools use product, category and review read APIs.
- Authenticated Agent tools forward `Authorization: Bearer <token>` for cart, coupon/shipping quote, personal order and safe ZaloPay-link APIs.
- Agent order creation must use `/api/orders/agent/preview` then `/api/orders/agent/confirm`; the preview is short-lived, owner-bound and idempotent.
- Order ownership must continue to be enforced in backend controllers/services; never trust an `order_id` alone.
- Cart request fields are `productId` and `qty`.
- Product search uses `search`, `minPrice`, `maxPrice`, `brand`, `category`, `sort`, `page` and `limit`.
- Product search returns products directly in `data`, with pagination in `pagination`.
- Product rating uses the `avgRating` field.

Do not expose admin/staff, cancellation, refund or mark-paid routes as Agent tools. Mutation/payment-link tools require authentication and explicit confirmation. The Agent never completes payment.

## Environment Variables Required

```
PORT, MONGO_DB, ACCESS_TOKEN, REFRESH_TOKEN, CLIENT_URL,
ZALOPAY_APP_ID, ZALOPAY_KEY1, ZALOPAY_KEY2, ZALOPAY_CALLBACK_URL, ZALOPAY_RETURN_URL
```

## Running Tests

```bash
npm test                 # Run all tests (uses mongodb-memory-server)
npm run test:watch       # Watch mode
npm run test:coverage    # With coverage report
```

Tests are in `tests/` directory. Use `tests/helpers.js` for shared test utilities.  
Test setup is in `tests/setup/`.

## Logging

Use `logger` from `src/config/logger.js` (Pino). Never use `console.log` in production code.

```js
const logger = require('./config/logger');
logger.info({ key: value }, 'Message');
logger.error({ err: error }, 'Error message');
```
