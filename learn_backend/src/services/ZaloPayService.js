const crypto = require("crypto");
const axios = require("axios");
const qs = require("qs");
const logger = require("../config/logger");

const getEnv = (key, fallback = "") => (process.env[key] || fallback).trim();

/**
 * Format date YYMMDD theo múi giờ GMT+7 của Việt Nam
 */
const formatDateYYMMDD = (date = new Date()) => {
  const vnDate = new Date(date.getTime() + 7 * 60 * 60 * 1000);
  const pad = (v) => String(v).padStart(2, "0");
  const yy = String(vnDate.getUTCFullYear()).slice(-2);
  const mm = pad(vnDate.getUTCMonth() + 1);
  const dd = pad(vnDate.getUTCDate());
  return `${yy}${mm}${dd}`;
};

/**
 * Cấu hình mặc định ZaloPay Sandbox
 */
const getConfig = () => {
  const isProd = process.env.NODE_ENV === "production";
  const appId = getEnv("ZALOPAY_APP_ID", isProd ? "" : "2553");
  const key1 = getEnv(
    "ZALOPAY_KEY1",
    isProd ? "" : "PcY4iZIKFCIdgZvA6ueMcMHHUbRLYjPL"
  );
  const key2 = getEnv(
    "ZALOPAY_KEY2",
    isProd ? "" : "kLtgPl8HHhfvMuD2wKfgccIdio8075DA"
  );

  if (isProd && (!appId || !key1 || !key2)) {
    throw new Error(
      "❌ Thiếu cấu hình ZaloPay production trong file .env (ZALOPAY_APP_ID, ZALOPAY_KEY1, ZALOPAY_KEY2)"
    );
  }

  return {
    appId: Number(appId),
    key1,
    key2,
    endpoint: getEnv(
      "ZALOPAY_ENDPOINT",
      "https://sb-openapi.zalopay.vn/v2/create"
    ),
    queryEndpoint: getEnv(
      "ZALOPAY_QUERY_ENDPOINT",
      "https://sb-openapi.zalopay.vn/v2/query"
    ),
    callbackUrl: getEnv("ZALOPAY_CALLBACK_URL", ""),
    returnUrl: getEnv("ZALOPAY_RETURN_URL", ""),
  };
};

/**
 * Tạo đơn hàng thanh toán trên ZaloPay
 * @param {Object} params
 * @param {string} params.appTransId - Mã giao dịch format yyMMdd_xxx (tối đa 40 ký tự)
 * @param {string} params.appUser - Tên/ID người dùng
 * @param {number} params.amount - Số tiền (VND, số nguyên)
 * @param {string} params.description - Mô tả đơn hàng
 * @param {Array}  [params.items] - Danh sách sản phẩm (optional)
 * @param {Object} [params.embedData] - Dữ liệu nhúng kèm (ví dụ redirecturl)
 * @param {string} [params.bankCode] - Mã ngân hàng hoặc "" để chọn tại gateway
 * @param {number} [params.expireDurationSeconds] - Thời hạn link thanh toán (300–2592000 giây)
 */
const createPaymentOrder = async ({
  appTransId,
  appUser = "ZaloPayUser",
  amount,
  description,
  items = [],
  embedData = {},
  bankCode = "",
  expireDurationSeconds = null,
}) => {
  const config = getConfig();
  // Dung CUNG mot gia tri so nguyen cho ca chuoi MAC va du lieu gui di
  const amountInt = Math.round(Number(amount));

  const appTime = Date.now();
  const embedDataStr = JSON.stringify(embedData || {});
  const itemStr = JSON.stringify(items || []);
  const callbackUrl = config.callbackUrl || "";

  // Chuỗi tính mã MAC cho Create Order ZaloPay v2:
  // app_id|app_trans_id|app_user|amount|app_time|embed_data|item
  const hmacInput = [
    config.appId,
    appTransId,
    appUser,
    amountInt,
    appTime,
    embedDataStr,
    itemStr,
  ].join("|");

  const mac = crypto
    .createHmac("sha256", config.key1)
    .update(hmacInput)
    .digest("hex");

  const orderData = {
    app_id: config.appId,
    app_user: appUser,
    app_trans_id: appTransId,
    app_time: appTime,
    amount: amountInt,
    item: itemStr,
    description: description || `Thanh toán đơn hàng ${appTransId}`,
    embed_data: embedDataStr,
    bank_code: bankCode,
    mac,
  };

  if (callbackUrl) {
    orderData.callback_url = callbackUrl;
  }
  if (expireDurationSeconds) {
    // ZaloPay chi nhan 300..2592000 giay; link khong duoc song lau hon han giu don
    orderData.expire_duration_seconds = Math.min(
      Math.max(Math.floor(expireDurationSeconds), 300),
      2592000
    );
  }

  logger.info(
    { appTransId, amount, endpoint: config.endpoint },
    "Sending create order request to ZaloPay"
  );

  const response = await axios({
    method: "POST",
    url: config.endpoint,
    data: qs.stringify(orderData),
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    timeout: 15000,
  });

  return response.data;
};

/**
 * Xác thực chữ ký Callback / Webhook từ ZaloPay gửi đến
 * @param {string} dataStr - Chuỗi data JSON nhận từ body.data
 * @param {string} reqMac - Mã mac nhận từ body.mac
 */
const verifyCallbackSignature = (dataStr, reqMac) => {
  const config = getConfig();
  if (!dataStr || !reqMac) return false;

  const calculatedMac = crypto
    .createHmac("sha256", config.key2)
    .update(dataStr)
    .digest("hex");

  const a = Buffer.from(calculatedMac.toLowerCase(), "utf8");
  const b = Buffer.from(String(reqMac).toLowerCase(), "utf8");

  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
};

/**
 * Xác thực checksum trên URL redirect (trình duyệt quay về sau khi thanh toán).
 * checksum = HMAC_SHA256(key2, appid|apptransid|pmcid|bankcode|amount|discountamount|status)
 * Chỉ dùng để hiển thị kết quả; KHÔNG dùng để đánh dấu đã thanh toán.
 */
const verifyRedirectChecksum = (query = {}) => {
  const config = getConfig();
  const { checksum } = query;
  if (!checksum) return false;

  const input = [
    query.appid,
    query.apptransid,
    query.pmcid,
    query.bankcode,
    query.amount,
    query.discountamount,
    query.status,
  ]
    .map((value) => (value === undefined ? "" : String(value)))
    .join("|");

  const calculated = crypto
    .createHmac("sha256", config.key2)
    .update(input)
    .digest("hex");

  const a = Buffer.from(calculated.toLowerCase(), "utf8");
  const b = Buffer.from(String(checksum).toLowerCase(), "utf8");
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
};

/**
 * Tra cứu trạng thái đơn hàng từ ZaloPay API v2
 * @param {string} appTransId - Mã đơn giao dịch yyMMdd_xxx
 */
const checkOrderStatus = async (appTransId) => {
  const config = getConfig();
  const hmacInput = `${config.appId}|${appTransId}|${config.key1}`;
  const mac = crypto
    .createHmac("sha256", config.key1)
    .update(hmacInput)
    .digest("hex");

  const response = await axios({
    method: "POST",
    url: config.queryEndpoint,
    data: qs.stringify({
      app_id: config.appId,
      app_trans_id: appTransId,
      mac,
    }),
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
    timeout: 10000,
  });

  return response.data;
};

module.exports = {
  formatDateYYMMDD,
  getConfig,
  createPaymentOrder,
  verifyCallbackSignature,
  verifyRedirectChecksum,
  checkOrderStatus,
};
