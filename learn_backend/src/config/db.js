const mongoose = require("mongoose");
const logger = require("./logger");


const connectDB = async () => {
    try {
        await mongoose.connect(process.env.MONGO_DB);
        logger.info("MongoDB connected");
    } catch (error) {
        logger.fatal({ err: error }, "MongoDB connection failed");
        process.exit(1);
    }
}
module.exports = connectDB;
