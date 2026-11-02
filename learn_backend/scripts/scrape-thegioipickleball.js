/* eslint-disable no-console */
const fs = require("fs");
const path = require("path");
const axios = require("axios");
const cheerio = require("cheerio");

const SOURCE_ORIGIN = "https://thegioipickleball.com";
const TARGET_COUNT = Number(process.env.CATALOG_LIMIT || 300);
const CONCURRENCY = Number(process.env.SCRAPE_CONCURRENCY || 6);
const REQUEST_TIMEOUT_MS = Number(process.env.SCRAPE_TIMEOUT_MS || 30000);
const OUTPUT_DIR = path.resolve(__dirname, "../data");
const OUTPUT_FILE = path.join(OUTPUT_DIR, "catalog-products.json");
const REPORT_FILE = path.join(OUTPUT_DIR, "catalog-validation.json");

const CATEGORY_BY_NAME = new Map([
  ["vot pickleball", "vot-pickleball"],
  ["bong pickleball", "bong-pickleball"],
  ["giay pickleball", "giay-pickleball"],
  ["phu kien pickleball", "phu-kien-pickleball"],
  ["trang phuc pickleball", "trang-phuc-pickleball"],
]);

const CATEGORY_NAMES = {
  "vot-pickleball": "Vợt Pickleball",
  "bong-pickleball": "Bóng Pickleball",
  "giay-pickleball": "Giày Pickleball",
  "phu-kien-pickleball": "Phụ kiện Pickleball",
  "trang-phuc-pickleball": "Trang phục Pickleball",
};

const BRAND_NAMES = [
  "Adidas", "Arronax", "Asics", "Balbon", "Babolat", "Bullpadel",
  "CRBN", "Chrio", "Diadem", "Facolos", "Fila", "Franklin", "Gearbox",
  "Head", "HighPicks", "Joola", "Kamito", "Lacoste", "Leopard", "Li-Ning",
  "Legendtek", "McDavid", "Mizuno", "Nike", "Passion", "Pikletek", "Proton",
  "Prova", "Selkirk", "Six Zero", "Skechers", "Sypik", "Under Armour",
  "Vulcan", "Wilson", "Yonex", "Zocker",
];

const GENERIC_IMAGE_TOKENS = new Set([
  "anh", "image", "img", "san", "pham", "product", "pickleball", "chinh",
  "hang", "vot", "giay", "bong", "phu", "kien", "trang", "phuc", "the",
  "gioi", "scaled", "copy", "mau", "new", "web", "size", "logo",
]);

const http = axios.create({
  timeout: REQUEST_TIMEOUT_MS,
  headers: {
    "User-Agent": "PickleballCatalogImporter/1.0 (+catalog data verification)",
    Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
  },
});

function cleanText(value) {
  return String(value || "")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/gu, " ")
    .trim();
}

function normalize(value) {
  return cleanText(value)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function tokens(value) {
  return normalize(value)
    .split(" ")
    .filter((token) => token.length > 1 && !GENERIC_IMAGE_TOKENS.has(token));
}

function parseMoney(value) {
  const digits = String(value || "").replace(/[^0-9]/g, "");
  return digits ? Number(digits) : undefined;
}

function categorySlug(value) {
  const normalized = normalize(value);
  if (CATEGORY_BY_NAME.has(normalized)) return CATEGORY_BY_NAME.get(normalized);
  if (normalized.includes("vot pickleball")) return "vot-pickleball";
  if (normalized.includes("bong pickleball")) return "bong-pickleball";
  if (normalized.includes("giay") && normalized.includes("pickleball")) return "giay-pickleball";
  if (normalized.includes("trang phuc")) return "trang-phuc-pickleball";
  if (normalized.includes("phu kien") || normalized.includes("phu-kien")) return "phu-kien-pickleball";
  return null;
}

function inferBrand(name) {
  const normalizedName = normalize(name);
  const found = BRAND_NAMES.find((brand) => normalizedName.includes(normalize(brand)));
  return found || "Khác";
}

function productJsonLd($) {
  for (const element of $('script[type="application/ld+json"]').toArray()) {
    try {
      const value = JSON.parse($(element).html());
      const nodes = Array.isArray(value) ? value : value["@graph"] || [value];
      const product = nodes.find((node) => {
        const types = Array.isArray(node?.["@type"]) ? node["@type"] : [node?.["@type"]];
        return types.includes("Product");
      });
      if (product) return product;
    } catch {
      // Ignore invalid third-party JSON-LD blocks and continue with HTML fields.
    }
  }
  return null;
}

function imageLooksRelevant(name, imageUrl, altText, brandContext = name) {
  const productTokens = new Set(tokens(name));
  const decodedUrl = decodeURIComponent(imageUrl);
  const urlTokens = new Set(tokens(decodedUrl));
  const candidateTokens = new Set(tokens(`${decodedUrl} ${altText}`));
  const matches = [...productTokens].filter((token) => candidateTokens.has(token));
  const brand = inferBrand(brandContext);
  const brandTokens = tokens(brand);
  const hasBrand = brand !== "Khác" && brandTokens.some((token) => candidateTokens.has(token));
  const urlHasConflictingBrand = BRAND_NAMES.some((knownBrand) => {
    if (brand !== "Khác" && normalize(knownBrand) === normalize(brand)) return false;
    return tokens(knownBrand).some((token) => urlTokens.has(token));
  });
  if (urlHasConflictingBrand) return false;
  return hasBrand || matches.length >= 2;
}

function extractImages($, name, jsonLd, brandContext) {
  const candidates = [];
  $(".woocommerce-product-gallery__image a").each((_, element) => {
    const url = $(element).attr("href");
    const alt = $(element).find("img").attr("alt") || "";
    if (url) candidates.push({ url, alt });
  });

  if (candidates.length === 0 && Array.isArray(jsonLd?.image)) {
    jsonLd.image.forEach((image) => {
      const url = typeof image === "string" ? image : image?.url;
      if (url) candidates.push({ url, alt: "" });
    });
  }

  const seen = new Set();
  return candidates
    .filter(({ url }) => /^https:\/\//i.test(url))
    .filter(({ url }) => {
      if (seen.has(url)) return false;
      seen.add(url);
      return true;
    })
    .filter(({ url, alt }) => imageLooksRelevant(name, url, alt, brandContext))
    .slice(0, 5)
    .map(({ url }) => url);
}

function extractSpecs($) {
  const specs = {};
  $("#tab-description table tr, .woocommerce-product-attributes tr").each((_, row) => {
    if (Object.keys(specs).length >= 15) return;
    const cells = $(row).find("th, td");
    if (cells.length < 2) return;
    const key = cleanText($(cells[0]).text()).replace(/:$/, "");
    const value = cleanText($(cells[1]).text());
    if (key && value && key.length <= 80 && value.length <= 300 && !specs[key]) {
      specs[key] = value;
    }
  });
  return specs;
}

function extractDescription($, jsonLd) {
  const paragraphs = $("#tab-description p")
    .map((_, element) => cleanText($(element).text()))
    .get()
    .filter((text) => text.length >= 30);
  const fullText = cleanText(paragraphs.join(" "));
  const sentences = fullText.match(/[^.!?]+[.!?]+/gu) || [];
  let description = "";
  for (const sentence of sentences) {
    if (description && description.length + sentence.length > 600) break;
    description = cleanText(`${description} ${sentence}`);
    if (description.length >= 180) break;
  }
  if (description.length >= 30) return description;

  const metaDescription = cleanText(
    $("meta[name=description]").attr("content") || jsonLd?.description
  );
  return metaDescription.slice(0, 600);
}

function extractPrice($, jsonLd) {
  const priceRoot = $(".product-price-container .price, .product-page-price").first();
  const regular = parseMoney(priceRoot.find("del .woocommerce-Price-amount").first().text());
  const sale = parseMoney(priceRoot.find("ins .woocommerce-Price-amount").first().text());
  const offer = Array.isArray(jsonLd?.offers) ? jsonLd.offers[0] : jsonLd?.offers;
  const offerPrice = Number(offer?.price || offer?.priceSpecification?.price);

  if (regular && (sale || Number.isFinite(offerPrice))) {
    return { price: regular, salePrice: sale || offerPrice };
  }
  if (Number.isFinite(offerPrice) && offerPrice > 0) return { price: offerPrice };

  const visible = parseMoney(priceRoot.find(".woocommerce-Price-amount").first().text());
  return visible ? { price: visible } : {};
}

function sourceSlug(url) {
  return new URL(url).pathname.split("/").filter(Boolean).pop();
}

async function requestWithRetry(url, options = {}, attempts = 3) {
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      return await http.get(url, options);
    } catch (error) {
      lastError = error;
      if (attempt < attempts) await new Promise((resolve) => setTimeout(resolve, 300 * attempt));
    }
  }
  throw lastError;
}

async function loadProductUrls() {
  const urls = [];
  for (const sitemap of ["/product-sitemap1.xml", "/product-sitemap2.xml"]) {
    const response = await requestWithRetry(`${SOURCE_ORIGIN}${sitemap}`);
    const $ = cheerio.load(response.data, { xmlMode: true });
    $("url").each((_, element) => {
      const loc = cleanText($(element).find("loc").text());
      const lastmod = cleanText($(element).find("lastmod").text());
      if (loc && !loc.endsWith("/cua-hang/")) urls.push({ url: loc, lastmod });
    });
  }
  return urls;
}

async function scrapeProduct(source) {
  const response = await requestWithRetry(source.url);
  const $ = cheerio.load(response.data);
  const jsonLd = productJsonLd($);
  const name = cleanText($("h1").first().text())
    || cleanText(jsonLd?.name).replace(/\s+-\s+Thế giới Pickleball$/iu, "");
  const breadcrumbCategory = cleanText($(".woocommerce-breadcrumb").text()).split("/")[1];
  const catSlug = categorySlug(jsonLd?.category || breadcrumbCategory);
  const description = extractDescription($, jsonLd);
  const image = extractImages($, name, jsonLd, `${name} ${description}`);
  const { price, salePrice } = extractPrice($, jsonLd);
  const offer = Array.isArray(jsonLd?.offers) ? jsonLd.offers[0] : jsonLd?.offers;
  const inStock = !/OutOfStock$/i.test(String(offer?.availability || ""));

  const errors = [];
  if (!name) errors.push("missing_name");
  if (!catSlug) errors.push("unknown_category");
  if (!price || price <= 0) errors.push("missing_price");
  if (salePrice && salePrice >= price) errors.push("invalid_sale_price");
  if (!description || description.length < 20) errors.push("missing_description");
  if (image.length === 0) errors.push("missing_or_irrelevant_image");

  if (errors.length) return { source, errors };

  return {
    source,
    product: {
      name,
      slug: sourceSlug(source.url),
      description,
      price,
      ...(salePrice ? { salePrice } : {}),
      brand: inferBrand(`${name} ${description}`),
      catSlug,
      image,
      // The source exposes availability, not an exact quantity. 1 preserves that distinction.
      stock: inStock ? 1 : 0,
      specs: {
        ...extractSpecs($),
        "Nguồn dữ liệu": source.url,
        "Danh mục nguồn": CATEGORY_NAMES[catSlug],
        "Tình trạng nguồn": inStock ? "Còn hàng" : "Hết hàng",
      },
    },
  };
}

async function mapConcurrent(items, concurrency, mapper) {
  const results = new Array(items.length);
  let cursor = 0;

  async function worker() {
    while (true) {
      const index = cursor;
      cursor += 1;
      if (index >= items.length) return;
      try {
        results[index] = await mapper(items[index], index);
      } catch (error) {
        results[index] = { source: items[index], errors: [`request_failed: ${error.message}`] };
      }
      if ((index + 1) % 25 === 0) console.log(`Scraped ${index + 1}/${items.length}`);
    }
  }

  await Promise.all(Array.from({ length: concurrency }, worker));
  return results;
}

async function imageIsReachable(url) {
  try {
    const response = await http.head(url, { timeout: 15000, validateStatus: () => true });
    const type = String(response.headers["content-type"] || "");
    return response.status >= 200 && response.status < 400 && type.startsWith("image/");
  } catch {
    return false;
  }
}

function selectProducts(products, targetCount) {
  const byCategory = new Map(Object.keys(CATEGORY_NAMES).map((slug) => [slug, []]));
  products.forEach((product) => byCategory.get(product.catSlug)?.push(product));

  const selected = [];
  const used = new Set();
  // Guarantee representation for all five user categories before filling by sitemap order.
  for (const group of byCategory.values()) {
    group.slice(0, Math.min(10, group.length)).forEach((product) => {
      selected.push(product);
      used.add(product.slug);
    });
  }
  for (const product of products) {
    if (selected.length >= targetCount) break;
    if (!used.has(product.slug)) {
      selected.push(product);
      used.add(product.slug);
    }
  }
  return selected.slice(0, targetCount);
}

function countByCategory(products) {
  return products.reduce((counts, product) => {
    counts[product.catSlug] = (counts[product.catSlug] || 0) + 1;
    return counts;
  }, {});
}

async function main() {
  if (!Number.isInteger(TARGET_COUNT) || TARGET_COUNT < 1) {
    throw new Error("CATALOG_LIMIT must be a positive integer");
  }

  console.log("Loading public product sitemaps...");
  const sources = await loadProductUrls();
  console.log(`Found ${sources.length} product URLs`);

  const scraped = await mapConcurrent(sources, CONCURRENCY, scrapeProduct);
  const pageFailures = scraped.filter((entry) => !entry.product);
  const valid = scraped.filter((entry) => entry.product).map((entry) => entry.product);
  const selected = selectProducts(valid, TARGET_COUNT);

  const uniqueImageUrls = [...new Set(selected.flatMap((product) => product.image))];
  console.log(`Checking all ${uniqueImageUrls.length} selected image URLs...`);
  const imageChecks = await mapConcurrent(
    uniqueImageUrls,
    Math.min(CONCURRENCY * 2, 12),
    async (url) => ({ url, reachable: await imageIsReachable(url) })
  );
  const reachableByUrl = new Map(imageChecks.map((entry) => [entry.url, entry.reachable]));
  const brokenImages = imageChecks.filter((entry) => !entry.reachable).map((entry) => entry.url);
  const finalProducts = selected
    .map((product) => ({
      ...product,
      image: product.image.filter((url) => reachableByUrl.get(url)),
    }))
    .filter((product) => product.image.length > 0);

  if (finalProducts.length < TARGET_COUNT) {
    const selectedSlugs = new Set(selected.map((product) => product.slug));
    const replacements = valid.filter((product) => !selectedSlugs.has(product.slug));
    for (const product of replacements) {
      if (finalProducts.length >= TARGET_COUNT) break;
      if (await imageIsReachable(product.image[0])) finalProducts.push(product);
    }
  }

  const duplicateSlugs = finalProducts
    .map((product) => product.slug)
    .filter((slug, index, all) => all.indexOf(slug) !== index);
  const report = {
    source: SOURCE_ORIGIN,
    generatedAt: new Date().toISOString(),
    sitemapProductCount: sources.length,
    validPageCount: valid.length,
    selectedProductCount: finalProducts.length,
    categoryCounts: countByCategory(finalProducts),
    duplicateSlugs,
    brokenPrimaryImages: brokenImages,
    excludedPages: pageFailures.map((entry) => ({
      url: entry.source?.url,
      errors: entry.errors,
    })),
  };

  fs.mkdirSync(OUTPUT_DIR, { recursive: true });
  fs.writeFileSync(OUTPUT_FILE, `${JSON.stringify(finalProducts, null, 2)}\n`, "utf8");
  fs.writeFileSync(REPORT_FILE, `${JSON.stringify(report, null, 2)}\n`, "utf8");

  console.log(JSON.stringify(report, null, 2));
  if (finalProducts.length !== TARGET_COUNT || duplicateSlugs.length || brokenImages.length) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
