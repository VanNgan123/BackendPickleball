const rateLimit = require("express-rate-limit");

const isDev = process.env.NODE_ENV !== "production";

// ─── General Limiter ───────────────────────────────────────────────────────
// Dev: bỏ qua hoàn toàn để không bị chặn khi phát triển
// Production: giới hạn 500 requests / 15 phút
const generalLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 500,
  standardHeaders: true,
  legacyHeaders: false,
  skip: (req) =>
    isDev || // ← Bỏ qua toàn bộ khi development
    process.env.NODE_ENV === "test" ||
    req.originalUrl.startsWith("/api/payments/zalopay/callback"),
  message: {
    status: "ERR",
    message: "Quá nhiều yêu cầu từ IP này, vui lòng thử lại sau 15 phút.",
  },
});

// ─── Auth Limiter ──────────────────────────────────────────────────────────
// Dev: tăng lên 100 lần để thoải mái test đăng nhập
// Production: giới hạn chặt 5 lần / 15 phút
const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: isDev ? 100 : 5,
  message: {
    status: "ERR",
    message: "Quá nhiều lần thử đăng nhập, vui lòng thử lại sau 15 phút.",
  },
  standardHeaders: true,
  legacyHeaders: false,
  skip: () => process.env.NODE_ENV === "test",
  skipSuccessfulRequests: true,
});

module.exports = {
  generalLimiter,
  authLimiter,
};
