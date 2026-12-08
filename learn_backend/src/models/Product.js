const mongoose = require("mongoose");

const productSchema = new mongoose.Schema(
    {
        name: { type: String, required: true },
        slug: { type: String, required: true, unique: true },
        description: { type: String },
        price: { type: Number, required: true },
        salePrice: { type: Number },
        brand: { type: String },
        categories: [{ type: mongoose.Schema.Types.ObjectId, ref: "Category" }],
        image: [{ type: String }],
        stock: { type: Number, default: 0 },
        // Danh sach size ban cho san pham nay (vd ["39","40","41"] hoac ["S","M","L"]).
        // Rong = san pham khong co size (vot, bong, phu kien...) va giu nguyen hanh vi cu.
        // Ton kho dung chung cho moi size, khong tach rieng tung size.
        sizes: { type: [String], default: [] },
        specs: { type: Object },
    },
    { timestamps: true }
);

productSchema.index({ name: "text", brand: "text", description: "text" });
productSchema.index({ price: 1 });
productSchema.index({ categories: 1 });

const Product = mongoose.model("Product", productSchema);
module.exports = Product;
