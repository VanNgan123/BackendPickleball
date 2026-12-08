/**
 * ZALOPAY SANDBOX GIA LAP - CHI DUNG DE PHAT TRIEN / DEMO TREN MAY LOCAL.
 *
 * KHONG phai cong thanh toan that, KHONG xu ly tien that, KHONG ket noi ZaloPay.
 * Day la mot may chu thu nghiem cai dat dung hop dong API v2 cua ZaloPay de doi
 * chung phan tich hop, dung khi chua xin duoc credential sandbox tu ZaloPay.
 *
 * Vi sao can: credential sandbox cong khai (app_id 2553) da bi ZaloPay thu hoi,
 * tra ve -402 "Chu ky khong hop le". Stub nay dung CHINH key1/key2 trong .env cua
 * ban nen toan bo luong ky/xac thuc MAC van chay that, khong sua mot dong code
 * nao cua ZaloPayService hay PaymentController.
 *
 * Chay:
 *   node scripts/zalopay-sandbox-stub.js
 *
 * Roi tro backend sang stub (trong learn-backend/.env):
 *   ZALOPAY_ENDPOINT=http://localhost:3002/v2/create
 *   ZALOPAY_QUERY_ENDPOINT=http://localhost:3002/v2/query
 *
 * Muon quay lai ZaloPay that: doi 2 bien tren ve https://sb-openapi.zalopay.vn/...
 */

require("dotenv").config();
const crypto = require("crypto");
const express = require("express");
const axios = require("axios");

const PORT = Number(process.env.ZALOPAY_STUB_PORT || 3002);
const BASE = `http://localhost:${PORT}`;

const getEnv = (key, fallback = "") => (process.env[key] || fallback).trim();
const KEY1 = getEnv("ZALOPAY_KEY1", "PcY4iZIKFCIdgZvA6ueMcMHHUbRLYjPL");
const KEY2 = getEnv("ZALOPAY_KEY2", "kLtgPl8HHhfvMuD2wKfgccIdio8075DA");

const hmac = (key, data) =>
  crypto.createHmac("sha256", key).update(data).digest("hex");

/** Kho giao dich trong RAM; tat server la mat, dung cho demo nen chap nhan duoc. */
const transactions = new Map();

const app = express();
app.use(express.urlencoded({ extended: true }));
app.use(express.json());

const money = (n) => Number(n || 0).toLocaleString("vi-VN") + "đ";
const log = (...args) => console.log("[zalopay-stub]", ...args);

// ─── POST /v2/create : tao don thanh toan ────────────────────────────────
app.post("/v2/create", (req, res) => {
  const b = req.body || {};
  const macInput = [
    b.app_id,
    b.app_trans_id,
    b.app_user,
    b.amount,
    b.app_time,
    b.embed_data,
    b.item,
  ].join("|");
  const expected = hmac(KEY1, macInput);

  if (expected !== String(b.mac || "").toLowerCase()) {
    log("TU CHOI: chu ky khong hop le cho", b.app_trans_id);
    return res.json({
      return_code: 2,
      return_message: "Giao dịch thất bại",
      sub_return_code: -402,
      sub_return_message: "Chữ ký không hợp lệ",
    });
  }

  let embed = {};
  try {
    embed = JSON.parse(b.embed_data || "{}");
  } catch {
    embed = {};
  }

  transactions.set(b.app_trans_id, {
    appTransId: b.app_trans_id,
    appId: b.app_id,
    appUser: b.app_user,
    amount: Number(b.amount),
    appTime: Number(b.app_time),
    embedData: b.embed_data || "{}",
    item: b.item || "[]",
    redirectUrl: embed.redirecturl || "",
    callbackUrl: b.callback_url || "",
    status: "Pending",
    zpTransId: Date.now(),
  });

  log("Tao don:", b.app_trans_id, money(b.amount));
  return res.json({
    return_code: 1,
    return_message: "Giao dịch thành công",
    sub_return_code: 1,
    sub_return_message: "Giao dịch thành công",
    order_url: `${BASE}/pay/${encodeURIComponent(b.app_trans_id)}`,
    zp_trans_token: `STUB_${b.app_trans_id}`,
  });
});

// ─── GET /pay/:id : trang thanh toan gia lap ─────────────────────────────
app.get("/pay/:id", (req, res) => {
  const txn = transactions.get(req.params.id);
  if (!txn) return res.status(404).send("Khong tim thay giao dich");

  const done = txn.status !== "Pending";
  res.set("Content-Type", "text/html; charset=utf-8").send(`<!doctype html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ZaloPay Sandbox giả lập</title>
<style>
  :root{color-scheme:light}
  body{margin:0;min-height:100vh;display:grid;place-items:center;
       font-family:system-ui,'Segoe UI',sans-serif;background:#eef2f7;padding:16px}
  .card{background:#fff;border-radius:16px;max-width:420px;width:100%;
        box-shadow:0 18px 40px rgba(15,23,42,.14);overflow:hidden}
  .hd{background:#0068FF;color:#fff;padding:18px 22px}
  .hd b{font-size:1.05rem}
  .warn{background:#FEF3C7;color:#92400E;font-size:.8rem;padding:8px 22px;
        border-bottom:1px solid #FDE68A}
  .bd{padding:22px}
  .row{display:flex;justify-content:space-between;gap:12px;margin-bottom:10px;font-size:.92rem}
  .row span:first-child{color:#64748b}
  .row span:last-child{font-weight:700;color:#0f172a;word-break:break-all;text-align:right}
  .amt{font-size:1.7rem;font-weight:900;color:#0068FF;margin:14px 0 20px}
  button{width:100%;padding:13px;border:0;border-radius:10px;font-weight:800;
         font-size:.95rem;cursor:pointer;margin-bottom:9px}
  .ok{background:#16a34a;color:#fff}
  .no{background:#fff;color:#dc2626;border:2px solid #fecaca}
  .done{text-align:center;padding:10px;border-radius:10px;font-weight:800;
        background:#dcfce7;color:#166534}
</style></head><body>
<div class="card">
  <div class="hd"><b>ZaloPay Sandbox giả lập</b></div>
  <div class="warn">⚠ Máy chủ thử nghiệm chạy trên máy bạn — không phải ZaloPay thật, không có tiền thật.</div>
  <div class="bd">
    <div class="row"><span>Mã giao dịch</span><span>${txn.appTransId}</span></div>
    <div class="row"><span>Người dùng</span><span>${txn.appUser}</span></div>
    <div class="amt">${money(txn.amount)}</div>
    ${
      done
        ? `<div class="done">Giao dịch đã ${txn.status === "Paid" ? "thanh toán" : "hủy"}</div>`
        : `<form method="POST" action="/pay/${encodeURIComponent(txn.appTransId)}/confirm">
             <button class="ok" name="ket_qua" value="thanh_cong" type="submit">Thanh toán thành công</button>
             <button class="no" name="ket_qua" value="that_bai" type="submit">Hủy / Thất bại</button>
           </form>`
    }
  </div>
</div></body></html>`);
});

// ─── POST /pay/:id/confirm : xac nhan ket qua ────────────────────────────
app.post("/pay/:id/confirm", async (req, res) => {
  const txn = transactions.get(req.params.id);
  if (!txn) return res.status(404).send("Khong tim thay giao dich");

  const paid = req.body.ket_qua === "thanh_cong";
  txn.status = paid ? "Paid" : "Failed";
  log(paid ? "THANH TOAN" : "HUY", txn.appTransId);

  // 1. Ban callback (IPN) ve backend, ky bang key2 dung chuan ZaloPay
  if (paid && txn.callbackUrl) {
    const dataStr = JSON.stringify({
      app_id: Number(txn.appId),
      app_trans_id: txn.appTransId,
      app_time: txn.appTime,
      app_user: txn.appUser,
      amount: txn.amount,
      embed_data: txn.embedData,
      item: txn.item,
      zp_trans_id: txn.zpTransId,
      server_time: Date.now(),
      channel: 36,
      merchant_user_id: txn.appUser,
      user_fee_amount: 0,
      discount_amount: 0,
    });
    try {
      const r = await axios.post(
        txn.callbackUrl,
        { data: dataStr, mac: hmac(KEY2, dataStr), type: 1 },
        { timeout: 8000 }
      );
      log("Callback ->", txn.callbackUrl, "=>", JSON.stringify(r.data));
    } catch (e) {
      log("Callback LOI:", e.message);
    }
  }

  // 2. Chuyen trinh duyet ve redirecturl kem checksum ky bang key2
  if (!txn.redirectUrl) {
    return res.send(
      `Da ghi nhan: ${txn.status}. Giao dich nay khong co redirecturl.`
    );
  }
  const q = {
    appid: String(txn.appId),
    apptransid: txn.appTransId,
    pmcid: "38",
    bankcode: "ZALOPAY",
    amount: String(txn.amount),
    discountamount: "0",
    status: paid ? "1" : "-49",
  };
  const checksumInput = [
    q.appid, q.apptransid, q.pmcid, q.bankcode, q.amount, q.discountamount, q.status,
  ].join("|");
  const url = new URL(txn.redirectUrl);
  Object.entries(q).forEach(([k, v]) => url.searchParams.set(k, v));
  url.searchParams.set("checksum", hmac(KEY2, checksumInput));
  return res.redirect(url.toString());
});

// ─── POST /v2/query : tra cuu trang thai ─────────────────────────────────
app.post("/v2/query", (req, res) => {
  const b = req.body || {};
  const expected = hmac(KEY1, `${b.app_id}|${b.app_trans_id}|${KEY1}`);
  if (expected !== String(b.mac || "").toLowerCase()) {
    return res.json({
      return_code: 2,
      return_message: "Giao dịch thất bại",
      sub_return_code: -402,
      sub_return_message: "Chữ ký không hợp lệ",
    });
  }

  const txn = transactions.get(b.app_trans_id);
  if (!txn) {
    return res.json({
      return_code: 2,
      return_message: "Giao dịch thất bại",
      sub_return_code: -54,
      sub_return_message: "Giao dịch không tồn tại",
      is_processing: false,
    });
  }
  if (txn.status === "Paid") {
    return res.json({
      return_code: 1,
      return_message: "Giao dịch thành công",
      sub_return_code: 1,
      sub_return_message: "Giao dịch thành công",
      is_processing: false,
      amount: txn.amount,
      zp_trans_id: txn.zpTransId,
      server_time: Date.now(),
      discount_amount: 0,
    });
  }
  if (txn.status === "Failed") {
    return res.json({
      return_code: 2,
      return_message: "Giao dịch thất bại",
      sub_return_code: -49,
      sub_return_message: "Người dùng hủy giao dịch",
      is_processing: false,
    });
  }
  return res.json({
    return_code: 3,
    return_message: "Giao dịch đang xử lý",
    sub_return_code: 3,
    sub_return_message: "Giao dịch đang xử lý",
    is_processing: true,
  });
});

app.get("/health", (_req, res) =>
  res.json({ ok: true, stub: true, transactions: transactions.size })
);

app.listen(PORT, () => {
  log(`Dang chay tai ${BASE}`);
  log("ĐÂY LÀ MÁY CHỦ GIẢ LẬP TRÊN MÁY BẠN, KHÔNG PHẢI ZALOPAY THẬT.");
  log("Dat trong learn-backend/.env:");
  log(`  ZALOPAY_ENDPOINT=${BASE}/v2/create`);
  log(`  ZALOPAY_QUERY_ENDPOINT=${BASE}/v2/query`);
});
