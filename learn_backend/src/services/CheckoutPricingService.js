const FREE_SHIPPING_THRESHOLD = 2_000_000;
const STANDARD_SHIPPING_FEE = 30_000;

const calculateShippingFee = (subtotal) =>
  Number(subtotal) >= FREE_SHIPPING_THRESHOLD ? 0 : STANDARD_SHIPPING_FEE;

module.exports = {
  FREE_SHIPPING_THRESHOLD,
  STANDARD_SHIPPING_FEE,
  calculateShippingFee,
};
