const mongoose = require("mongoose");

const userSchema = new mongoose.Schema(
    {
        name: { type: String, required: true, trim: true },
        email: {
            type: String,
            required: true,
            unique: true,
            lowercase: true,
            trim: true,
        },
        password: { type: String, required: true },
        phone: { type: String, trim: true },
        avatar: { type: String, default: null },
        role: {
            type: String,
            enum: ["customer", "staff", "admin"],
            default: "customer",
        },
        address: [{ type: String }],
        isActive: { type: Boolean, default: true },
    },
    { timestamps: true }
);

const User = mongoose.model("User", userSchema);
module.exports = User;
