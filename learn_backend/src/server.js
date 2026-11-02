const dotenv = require("dotenv");

dotenv.config();

const app = require("./app");
const connectDB = require("./config/db");
const validateEnv = require("./config/validateEnv");
const { startPaymentExpiryJob } = require("./jobs/paymentExpiryJob");
const logger = require("./config/logger");

const port = process.env.PORT || 3001;

const startServer = async () => {
  validateEnv();
  await connectDB();

  startPaymentExpiryJob();

  app.listen(port, () => {
    logger.info({ port }, "Server is running");
  });
};

startServer().catch((error) => {
  logger.fatal({ err: error }, "Unable to start server");
  process.exit(1);
});

module.exports = startServer;
