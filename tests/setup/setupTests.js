const mongoose = require("mongoose");
const { MongoMemoryReplSet } = require("mongodb-memory-server");

let replSet;

process.env.NODE_ENV = "test";
process.env.PORT = "3001";
process.env.ACCESS_TOKEN = "test_access_secret";
process.env.REFRESH_TOKEN = "test_refresh_secret";
process.env.CLIENT_URL = "http://localhost:5173";
process.env.VNPAY_TMN_CODE = "TESTCODE";
process.env.VNPAY_HASH_SECRET = "test_hash_secret";
process.env.VNPAY_URL = "https://sandbox.example.com";
process.env.VNPAY_RETURN_URL =
  "http://localhost:3001/api/payments/vnpay/return";
process.env.VNPAY_IPN_URL = "http://localhost:3001/api/payments/vnpay/ipn";
process.env.LOG_LEVEL = "silent";
process.env.DOTENV_CONFIG_QUIET = "true";

beforeAll(async () => {
  replSet = await MongoMemoryReplSet.create({
    replSet: { storageEngine: "wiredTiger" },
  });

  process.env.MONGO_DB = replSet.getUri();

  await mongoose.connect(process.env.MONGO_DB);
});

afterEach(async () => {
  const collections = await mongoose.connection.db.collections();

  await Promise.all(
    collections.map((collection) => collection.deleteMany({}))
  );
});

afterAll(async () => {
  await mongoose.disconnect();

  if (replSet) {
    await replSet.stop();
  }
});
