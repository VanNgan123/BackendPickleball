/**
 * Quy tac size cua san pham, dung chung cho Cart, Order va Agent checkout.
 *
 * - San pham co `sizes` khong rong  -> khach BAT BUOC chon mot size trong danh sach.
 * - San pham co `sizes` rong        -> khong co size, moi size gui len deu bi bo qua.
 *
 * Ton kho dung chung cho moi size (khong tach stock theo tung size), nen o day
 * chi kiem tra tinh hop le cua size chu khong dung den stock.
 */

const normalize = (value) => String(value ?? "").trim();

/** San pham nay co bat buoc chon size khong? */
const requiresSize = (product) =>
  Array.isArray(product?.sizes) && product.sizes.length > 0;

/** Danh sach size hop le, da chuan hoa. */
const availableSizes = (product) =>
  requiresSize(product) ? product.sizes.map(normalize).filter(Boolean) : [];

/**
 * Chuan hoa + kiem tra size cho mot san pham.
 * Tra ve chuoi size de luu, hoac "" neu san pham khong co size.
 * Nem Error voi thong bao tieng Viet neu thieu hoac sai size.
 */
const resolveSize = (product, size) => {
  const wanted = normalize(size);

  if (!requiresSize(product)) return "";

  const allowed = availableSizes(product);
  if (!wanted) {
    throw new Error(
      `Vui lòng chọn size cho "${product.name}". Size có sẵn: ${allowed.join(", ")}.`
    );
  }

  const matched = allowed.find(
    (value) => value.toLowerCase() === wanted.toLowerCase()
  );
  if (!matched) {
    throw new Error(
      `Size "${wanted}" không có cho "${product.name}". Size có sẵn: ${allowed.join(", ")}.`
    );
  }

  return matched;
};

/**
 * Kiem tra lai size cua mot dong GIO HANG truoc khi dat (dong cu co the duoc them
 * truoc khi san pham co danh sach size). Tra ve size hop le, nem loi neu thieu/sai.
 */
const assertCartLineSize = (product, size) => {
  try {
    return resolveSize(product, size);
  } catch (error) {
    throw new Error(
      `"${product.name}" trong giỏ hàng chưa có size hợp lệ. ` +
        `Vui lòng chọn size (${availableSizes(product).join(", ")}) hoặc xóa sản phẩm này khỏi giỏ rồi đặt lại.`
    );
  }
};

/** Hai dong gio hang/don hang co cung san pham va cung size khong? */
const isSameLine = (itemProductId, itemSize, productId, size) =>
  String(itemProductId) === String(productId) &&
  normalize(itemSize).toLowerCase() === normalize(size).toLowerCase();

module.exports = {
  requiresSize,
  availableSizes,
  resolveSize,
  isSameLine,
  assertCartLineSize,
  normalize,
};
