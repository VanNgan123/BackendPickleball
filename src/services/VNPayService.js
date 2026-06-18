const crypto = require("crypto");
const qs = require("qs");

const sortObject = (obj) => {
  const sorted = {};
  const keys = Object.keys(obj)
    .filter((key) => obj[key] !== undefined && obj[key] !== null && obj[key] !== "")
    .sort();

  for (const key of keys) {
    sorted[encodeURIComponent(key)] = encodeURIComponent(String(obj[key])).replace(
      /%20/g,
      "+"
    );
  }

  return sorted;
};

const getEnv = (key) => (process.env[key] || "").trim();

const formatDateGMT7 = (date = new Date()) => {
  const vietnamDate = new Date(
    date.getTime() + 7 * 60 * 60 * 1000
  );

  const pad = (value) =>
    String(value).padStart(2, "0");

  return (
    vietnamDate.getUTCFullYear().toString() +
    pad(vietnamDate.getUTCMonth() + 1) +
    pad(vietnamDate.getUTCDate()) +
    pad(vietnamDate.getUTCHours()) +
    pad(vietnamDate.getUTCMinutes()) +
    pad(vietnamDate.getUTCSeconds())
  );
};

const createPaymentUrl = ({ txnRef, amount, orderInfo, ipAddr }) => {
  const tmnCode = getEnv("VNPAY_TMN_CODE");
  const secretKey = getEnv("VNPAY_HASH_SECRET");
  const vnpUrl = getEnv("VNPAY_URL");
  const returnUrl = getEnv("VNPAY_RETURN_URL");

  if (!tmnCode || !secretKey || !vnpUrl || !returnUrl) {
    throw new Error("Thiếu cấu hình VNPay trong file .env");
  }

  const now = new Date();
  const createDate = formatDateGMT7(now);

  const expireDate = new Date(
    now.getTime() + 15 * 60 * 1000
  );

  const vnpExpireDate = formatDateGMT7(expireDate);

  let vnpParams = {
    vnp_Version: "2.1.0",
    vnp_Command: "pay",
    vnp_TmnCode: tmnCode,
    vnp_Locale: "vn",
    vnp_CurrCode: "VND",
    vnp_TxnRef: txnRef,
    vnp_OrderInfo: orderInfo || `Thanh toan giao dich ${txnRef}`,
    vnp_OrderType: "other",
    vnp_Amount: Math.round(Number(amount) * 100),
    vnp_ReturnUrl: returnUrl,
    vnp_IpAddr: ipAddr || "127.0.0.1",
    vnp_CreateDate: createDate,
    vnp_ExpireDate: vnpExpireDate,
  };

  vnpParams = sortObject(vnpParams);

  const signData = qs.stringify(vnpParams, { encode: false });

  const hmac = crypto.createHmac("sha512", secretKey);
  const signed = hmac.update(Buffer.from(signData, "utf-8")).digest("hex");

  vnpParams.vnp_SecureHash = signed;

  return `${vnpUrl}?${qs.stringify(vnpParams, { encode: false })}`;
};

const verifyVNPaySignature = (query) => {
  const secretKey = getEnv("VNPAY_HASH_SECRET");

  const vnpParams = { ...query };
  const secureHash = vnpParams.vnp_SecureHash;

  delete vnpParams.vnp_SecureHash;
  delete vnpParams.vnp_SecureHashType;

  const sortedParams = sortObject(vnpParams);
  const signData = qs.stringify(sortedParams, { encode: false });

  const hmac = crypto.createHmac("sha512", secretKey);
  const signed = hmac.update(Buffer.from(signData, "utf-8")).digest("hex");

  return String(secureHash || "").toLowerCase() === signed.toLowerCase();
};

module.exports = {
  createPaymentUrl,
  verifyVNPaySignature,
};
